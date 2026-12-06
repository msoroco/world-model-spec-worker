"""Conditional C230266 electric-device capture; source assets required."""
import argparse
import hashlib
import json
import math
import os
import re
import stat
import unicodedata
from datetime import date
from pathlib import Path
import queue
import subprocess
import time
import xml.etree.ElementTree as ET

from audio_source import LiveMicrophone

HERE = Path(__file__).resolve().parent
CAMERAS = ('overview', 'approach', 'reference_corner', 'driver_reference')
CAMERA_SIZES = {'overview': (1920, 1080),
                'approach': (1280, 720),
                'reference_corner': (1280, 720),
                'driver_reference': (1280, 720)}
CANDIDATE_BEHAVIOR = {
    'primary': (1.4, 0.8, -10),
    'fallback1': (1.7, 0.8, -10),
    'fallback2': (1.4, 0.65, -10),
    'fallback3': (1.4, 0.8, -14),
}
PINNED_NON_DEVICE_BLUEPRINTS = frozenset({
    'vehicle.bh.crossbike', 'vehicle.diamondback.century',
    'vehicle.gazelle.omafiets', 'vehicle.vespa.zx125',
    'vehicle.micro.microlino', 'vehicle.tesla.cybertruck',
    'vehicle.tesla.model3', 'vehicle.toyota.prius',
})
ROAD = HERE / ('authored-road.xodr' if (HERE / 'authored-road.xodr').is_file()
               else 'road.xodr')


def valid_review_date(value):
    if not isinstance(value, str) or re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def require_electric_device_blueprint(blueprint_id):
    if blueprint_id in PINNED_NON_DEVICE_BLUEPRINTS:
        raise ValueError('Pinned bicycle, gasoline scooter or electric car cannot be relabeled as an electric cycle')
    return blueprint_id


def normalized_reviewer_name(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()


def camera_specs(config):
    specs = config.get('cameras')
    if (not isinstance(specs, list) or len(specs) != len(CAMERAS) or
            any(not isinstance(item, dict) or
                set(item) != {'name', 'width', 'height', 'fov_deg', 'pose_strategy'}
                for item in specs) or
            tuple(item.get('name') for item in specs) != CAMERAS or
            any((type(item.get('width')) is not int or
                 type(item.get('height')) is not int or
                 (item['width'], item['height']) != CAMERA_SIZES[item['name']] or
                 item['pose_strategy'] != ('fixed_sidewalk_wide' if
                     item['name'] == 'overview' else 'fixed_sidewalk_detail') or
                 type(item.get('fov_deg')) not in (int, float) or
                 item['fov_deg'] != 75) for item in specs)):
        raise ValueError('Four original source camera profiles required')
    return {item['name']: item for item in specs}


def configure_camera_blueprint(blueprint, spec):
    blueprint.set_attribute('image_size_x', str(spec['width']))
    blueprint.set_attribute('image_size_y', str(spec['height']))
    blueprint.set_attribute('fov', str(spec['fov_deg']))
    blueprint.set_attribute('sensor_tick', str(1 / 20))


def verify_camera_image(image, native_frame, spec):
    if (getattr(image, 'frame', None) != native_frame or
            getattr(image, 'width', None) != spec['width'] or
            getattr(image, 'height', None) != spec['height'] or
            len(getattr(image, 'raw_data', b'')) != spec['width'] * spec['height'] * 4):
        raise RuntimeError('Original camera frame dimensions or BGRA payload differ')
    return image.raw_data


def actor_extent_readback(actor):
    extent = actor.bounding_box.extent
    values = [extent.x, extent.y, extent.z]
    if any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0
           for value in values):
        raise RuntimeError('Original electric actor bounding box extent invalid')
    return values


def actor_bbox_center_readback(actor):
    center = actor.bounding_box.location
    values = [center.x, center.y, center.z]
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in values):
        raise RuntimeError('Original electric actor bounding box center invalid')
    return values


def verify_encoded_camera(path, spec, frames=600):
    """Inspect each encoded original camera before confirming the capture."""
    probe = subprocess.run([
        'ffprobe', '-v', 'error', '-select_streams', 'v', '-count_frames',
        '-show_entries',
        'stream=codec_name,width,height,r_frame_rate,nb_read_frames',
        '-of', 'json', str(path)], capture_output=True, text=True,
        timeout=180)
    if probe.returncode:
        raise RuntimeError('Original electric camera probe failed: ' + str(path))
    try:
        streams = json.loads(probe.stdout)['streams']
        if len(streams) != 1:
            raise ValueError('One video stream required')
        stream = streams[0]
        valid = (stream.get('codec_name') == 'ffv1' and
                 type(stream.get('width')) is int and
                 type(stream.get('height')) is int and
                 (stream['width'], stream['height']) ==
                 (spec['width'], spec['height']) and
                 stream.get('r_frame_rate') == '20/1' and
                 stream.get('nb_read_frames') == str(frames))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError('Original electric camera decode receipt invalid') from error
    if not valid:
        raise RuntimeError('Original electric camera encoded profile or frame count differs')
    return stream


def check(config):
    if (config['cell_id'], config['law_id'], config['actor']) != (
            'C230266', 'LVMC-11-40-180-C', 'cycle_or_scooter_operator'):
        raise ValueError('Frozen assignment identity differs')
    if config['duration_s'] != 30 or config['rate_hz'] != 20:
        raise ValueError('30 second 20 Hz capture contract differs')
    for name, lower, upper in (('rider_target_speed_mps', 0.5, 3.0),
                                ('pedestrian_target_speed_mps', 0.3, 1.5),
                                ('rider_start_x_m', -20, -8)):
        value = config.get(name, {'rider_target_speed_mps': 1.4,
                                  'pedestrian_target_speed_mps': 0.8,
                                  'rider_start_x_m': -10}[name])
        if type(value) not in (int, float) or not math.isfinite(value) or not lower <= value <= upper:
            raise ValueError('Finite bounded ' + name + ' required')
    candidate = config.get('candidate_id', 'primary')
    actual = tuple(config.get(name, default) for name, default in (
        ('rider_target_speed_mps', 1.4),
        ('pedestrian_target_speed_mps', 0.8),
        ('rider_start_x_m', -10)))
    if (not isinstance(candidate, str) or candidate not in CANDIDATE_BEHAVIOR or
            actual != CANDIDATE_BEHAVIOR[candidate]):
        raise ValueError('Electric Native candidate behavior differs from authored fallback')
    camera_specs(config)
    if config.get('pedestrian_blueprint_filter') != 'walker.pedestrian.*':
        raise ValueError('Original pedestrian blueprint filter differs')
    if config.get('device_class') not in ('electric_bicycle', 'electric_scooter'):
        raise ValueError('Exact electric device class required')
    plan_path = HERE / 'electric-alternative-plan.json'
    if not plan_path.is_file():
        plan_path = HERE.parent / 'electric-alternative-plan.json'
    plan = json.loads(plan_path.read_text())
    planned = [item for item in plan['cases'] if item['case_id'] == config.get('case_id')]
    if len(planned) != 1 or planned[0]['device_class'] != config['device_class']:
        raise ValueError('Electric case/device differs from exact pending plan')
    if (config.get('target_request') != {
            'pause_requested': planned[0]['requested_yield_pause'],
            'signal_requested': planned[0]['requested_signal']} or
            config.get('signal_frame') != (80 if planned[0]['requested_signal'] else None) or
            tuple(config.get('pause_window_frames', ())) !=
            ((80, 110) if planned[0]['requested_yield_pause'] else (0, 0))):
        raise ValueError('Electric signal/yield request differs from exact pending plan')
    if config.get('device_blueprint_filter') != config.get('source_bound_blueprint_id'):
        raise ValueError('Electric blueprint differs from source inventory')
    require_electric_device_blueprint(config.get('source_bound_blueprint_id'))
    review_keys = ('electric_source_review', 'electric_source_inventory')
    reviewed = any(config.get(key + '_sha256') or config.get(key + '_path')
                   for key in review_keys)
    if reviewed:
        for key in review_keys:
            path = Path(config.get(key + '_path', ''))
            if (not path.is_file() or
                    hashlib.sha256(path.read_bytes()).hexdigest() != config.get(key + '_sha256')):
                raise ValueError('Reviewed electric source inventory/review changed: ' + key)
    for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
        source = Path(config.get(prefix + '_source', ''))
        if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != config.get(prefix + '_sha256'):
            raise ValueError('Electric ' + prefix + ' source/hash unavailable')
    if reviewed:
        inventory = json.loads(Path(config['electric_source_inventory_path']).read_text())
        review = json.loads(Path(config['electric_source_review_path']).read_text())
        assets = [row for row in inventory.get('assets', [])
                  if row.get('device_class') == config['device_class']]
        rows = [row for row in review.get('classes', [])
                if row.get('device_class') == config['device_class']]
        if len(assets) != 1 or len(rows) != 1:
            raise ValueError('Reviewed electric class row missing or ambiguous')
        asset, row = assets[0], rows[0]
        if (asset.get('blueprint_id') != config['device_blueprint_filter'] or
                row.get('blueprint_id') != config['device_blueprint_filter'] or
                review.get('inventory_sha256') != config['electric_source_inventory_sha256']):
            raise ValueError('Reviewed electric blueprint/inventory binding differs')
        for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
            if (asset.get(prefix + '_source') != config.get(prefix + '_source') or
                    asset.get(prefix + '_sha256') != config.get(prefix + '_sha256') or
                    (row.get('source_sha256') or {}).get(prefix) != config.get(prefix + '_sha256')):
                raise ValueError('Reviewed electric case source differs: ' + prefix)
        registration = row.get('native_blueprint_registration') or {}
        registration_source = Path(registration.get('source', ''))
        if (not registration_source.is_file() or
                hashlib.sha256(registration_source.read_bytes()).hexdigest() !=
                registration.get('sha256')):
            raise ValueError('Reviewed electric Native registration changed')
        declaration = json.loads(registration_source.read_text())
        if (declaration.get('blueprint_id') != config['device_blueprint_filter'] or
                declaration.get('device_class') != config['device_class'] or
                declaration.get('native_asset_sha256') != config['native_asset_sha256'] or
                declaration.get('source_kind') != 'original_native_registry_export' or
                declaration.get('fixture_only') is not False):
            raise ValueError('Reviewed electric Native registration binding differs')
    if config['pedestrian_microphone']['location'] != 'pedestrian_actor':
        raise ValueError('Audio must be measured at pedestrian location')
    if config['signal_frame'] is not None and not 0 <= config['signal_frame'] < 600:
        raise ValueError('Signal frame outside original capture')
    road = ET.parse(ROAD).getroot()
    sidewalk = road.find('.//lane[@id="-2"]')
    if sidewalk is None or sidewalk.attrib.get('type') != 'sidewalk':
        raise ValueError('Authored sidewalk lane absent')
    return {'case_id': config['case_id'], 'frames': 600,
            'cameras': list(CAMERAS), 'sidewalk_lane_id': -2,
            'rider_device_blueprint_filter': config['device_blueprint_filter'],
            'microphone_required': True, 'native_imported': False,
            'physical_and_legal_observation': False}


def capture_review_required(config):
    """Require both reviewed source receipts for an original Native attempt."""
    source_bytes = {}
    checked_sources = []
    for key in ('electric_source_inventory', 'electric_source_review'):
        if not config.get(key + '_path') or not config.get(key + '_sha256'):
            raise ValueError('Original electric source inventory and review required for Native capture')
    for key in ('electric_source_inventory', 'electric_source_review'):
        path = Path(config[key + '_path'])
        if not path.is_file():
            raise ValueError('Original electric source inventory/review changed: ' + key)
        resolved = path.resolve()
        source_bytes[key] = path.read_bytes()
        if hashlib.sha256(source_bytes[key]).hexdigest() != config[key + '_sha256']:
            raise ValueError('Original electric source inventory/review changed: ' + key)
        checked_sources.append((path, resolved, config[key + '_sha256']))
    inventory = json.loads(source_bytes['electric_source_inventory'])
    review = json.loads(source_bytes['electric_source_review'])
    if not isinstance(inventory, dict) or not isinstance(review, dict):
        raise ValueError('Independent two-class original electric review required for Native capture')
    if review.get('inventory_sha256') != config['electric_source_inventory_sha256']:
        raise ValueError('Original electric review/inventory binding differs')
    assets = inventory.get('assets')
    rows = review.get('classes')
    classes = {'electric_bicycle', 'electric_scooter'}
    if (review.get('format') != 'c230266-original-electric-source-review-v1' or
            review.get('assignment_id') !=
            'training__C230266__LVMC-11-40-180-C__cycle_or_scooter_operator' or
            not isinstance(review.get('reviewer'), str) or
            not review['reviewer'].strip() or
            not isinstance(review.get('asset_author'), str) or
            not review['asset_author'].strip() or
            normalized_reviewer_name(review['reviewer']) ==
            normalized_reviewer_name(review['asset_author']) or
            not isinstance(review.get('method'), str) or not review['method'].strip() or
            not valid_review_date(review.get('review_date')) or
            not isinstance(assets, list) or len(assets) != 2 or
            not isinstance(rows, list) or len(rows) != 2 or
            not all(isinstance(item, dict) for item in assets + rows) or
            {item.get('device_class') for item in assets} != classes or
            {item.get('device_class') for item in rows} != classes or
            not all(isinstance(item.get('native_asset_sha256'), str)
                    for item in assets) or
            len({item.get('native_asset_sha256') for item in assets}) != 2):
        raise ValueError('Independent two-class original electric review required for Native capture')
    asset_by_class = {item['device_class']: item for item in assets}
    selected_mount = None
    for row in rows:
        kind = row['device_class']
        asset = asset_by_class[kind]
        require_electric_device_blueprint(asset.get('blueprint_id'))
        if (row.get('blueprint_id') != asset.get('blueprint_id') or
                row.get('original_source') is not True or
                row.get('synthetic_or_placeholder') is not False or
                row.get('class_conclusion') != kind or
                row.get('device_type_reviewed') is not True or
                row.get('motor_power_reviewed') is not True or
                not isinstance(row.get('limitations'), str) or
                not row['limitations'].strip()):
            raise ValueError('Original electric class, type and power review incomplete')
        findings = row.get('source_findings')
        refs = row.get('source_sha256')
        if not isinstance(findings, dict) or not isinstance(refs, dict):
            raise ValueError('Original electric source findings required')
        class_bytes = {}
        for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
            source = asset.get(prefix + '_source')
            expected = asset.get(prefix + '_sha256')
            if (not isinstance(source, str) or not Path(source).is_file() or
                    not isinstance(expected, str) or refs.get(prefix) != expected):
                raise ValueError('Original electric review source changed: ' + prefix)
            source_path = Path(source)
            resolved = source_path.resolve()
            class_bytes[prefix] = source_path.read_bytes()
            if hashlib.sha256(class_bytes[prefix]).hexdigest() != expected:
                raise ValueError('Original electric review source changed: ' + prefix)
            checked_sources.append((source_path, resolved, expected))
        for prefix in ('legal_class', 'device_type', 'motor_power'):
            finding = findings.get(prefix)
            if (not isinstance(finding, dict) or
                    not isinstance(finding.get('excerpt'), str) or
                    len(finding['excerpt']) < 8 or
                    not isinstance(finding.get('finding'), str) or
                    not finding['finding'].strip() or
                    finding['excerpt'].encode('utf-8') not in class_bytes[prefix]):
                raise ValueError('Original electric source finding not bound: ' + prefix)
        registration = row.get('native_blueprint_registration')
        if (not isinstance(registration, dict) or
                not isinstance(registration.get('source'), str) or
                not Path(registration['source']).is_file() or
                not isinstance(registration.get('sha256'), str)):
            raise ValueError('Original electric Native registration source missing')
        registration_path = Path(registration['source'])
        registration_resolved = registration_path.resolve()
        registration_bytes = registration_path.read_bytes()
        if hashlib.sha256(registration_bytes).hexdigest() != registration['sha256']:
            raise ValueError('Original electric Native registration source missing')
        checked_sources.append((registration_path, registration_resolved,
                                registration['sha256']))
        declaration = json.loads(registration_bytes)
        if (not isinstance(declaration, dict) or
                declaration.get('format') != 'c230266-native-blueprint-registration-v1' or
                declaration.get('source_kind') != 'original_native_registry_export' or
                declaration.get('fixture_only') is not False or
                declaration.get('device_class') != kind or
                declaration.get('blueprint_id') != asset['blueprint_id'] or
                declaration.get('native_asset_sha256') != asset['native_asset_sha256']):
            raise ValueError('Original electric Native registration declaration differs')
        mount_source = Path(asset.get('rider_mount_source', ''))
        mount_resolved = mount_source.resolve()
        mount = operator_mount_plan(asset, row)
        checked_sources.append((Path(mount['source_path']), mount_resolved,
                                mount['source_sha256']))
        if kind == config['device_class']:
            selected_mount = mount
    for path, resolved, expected in checked_sources:
        if (not path.is_file() or path.resolve() != resolved or
                hashlib.sha256(path.read_bytes()).hexdigest() != expected):
            raise ValueError('Original electric source changed during capture preflight')
    return selected_mount


def capture_source_identity(path):
    """Pin file and link identity as well as bytes across a Native capture."""
    path = Path(path)
    before_link, before = path.lstat(), path.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('Original electric reviewed capture source is not a regular file')
    data = path.read_bytes()
    after_link, after = path.lstat(), path.stat()
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    link_before = tuple(getattr(before_link, field) for field in fields)
    link_after = tuple(getattr(after_link, field) for field in fields)
    file_before = tuple(getattr(before, field) for field in fields)
    file_after = tuple(getattr(after, field) for field in fields)
    if link_before != link_after or file_before != file_after:
        raise ValueError('Original electric reviewed source changed during snapshot read')
    return data, {'resolved': str(path.resolve()),
                  'sha256': hashlib.sha256(data).hexdigest(),
                  'link_identity': link_after, 'file_identity': file_after}


def read_capture_config(path):
    data, identity = capture_source_identity(path)
    return json.loads(data), identity


def verify_capture_config(path, identity):
    if path is None or identity is None:
        raise ValueError('Original electric capture configuration identity required')
    try:
        current = capture_source_identity(path)[1]
    except (OSError, ValueError) as error:
        raise ValueError('Original electric capture configuration changed') from error
    if current != identity:
        raise ValueError('Original electric capture configuration changed')


def snapshot_capture_review_sources(config):
    """Pin identities and bytes of every reviewed source for the whole capture."""
    inventory_path = Path(config['electric_source_inventory_path'])
    review_path = Path(config['electric_source_review_path'])
    inventory_bytes, inventory_identity = capture_source_identity(inventory_path)
    review_bytes, review_identity = capture_source_identity(review_path)
    inventory = json.loads(inventory_bytes)
    review = json.loads(review_bytes)
    paths = [inventory_path, review_path, ROAD]
    for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
        paths.append(Path(config[prefix + '_source']))
    for asset in inventory['assets']:
        for prefix in ('native_asset', 'legal_class', 'device_type',
                       'motor_power', 'rider_mount'):
            paths.append(Path(asset[prefix + '_source']))
    for row in review['classes']:
        paths.append(Path(row['native_blueprint_registration']['source']))
        paths.append(Path(row['rider_mount']['source_path']))
    if not all(path.is_file() for path in paths):
        raise ValueError('Original electric reviewed capture source missing')
    snapshot = {str(path): capture_source_identity(path)[1] for path in paths}
    if (snapshot[str(inventory_path)] != inventory_identity or
            snapshot[str(review_path)] != review_identity):
        raise ValueError('Original electric reviewed source changed during capture snapshot')
    return snapshot


def verify_capture_review_sources(snapshot):
    for name, expected in snapshot.items():
        path = Path(name)
        if not path.is_file() or capture_source_identity(path)[1] != expected:
            raise ValueError('Original electric reviewed source changed during capture: ' + name)


def read_reviewed_road(snapshot):
    """Use the exact authored road file pinned by capture source preflight."""
    path = ROAD
    expected = snapshot.get(str(path))
    if expected is None:
        raise ValueError('Original authored road missing from capture source snapshot')
    data, identity = capture_source_identity(path)
    if identity != expected:
        raise ValueError('Original authored road changed before Native world creation')
    try:
        return data.decode('utf-8')
    except UnicodeError as error:
        raise ValueError('Original authored road is not UTF-8') from error


def operator_mount_plan(asset, row):
    """Bind rider geometry to original source bytes reviewed for this class."""
    mount = row.get('rider_mount')
    if (not isinstance(mount, dict) or set(mount) !=
            {'source_path', 'source_sha256', 'locator', 'offset_xyz_m', 'yaw_deg'} or
            mount.get('source_path') != asset.get('rider_mount_source') or
            mount.get('source_sha256') != asset.get('rider_mount_sha256') or
            (row.get('source_sha256') or {}).get('rider_mount') !=
            mount.get('source_sha256') or
            not isinstance(mount.get('locator'), str) or
            not mount['locator'].strip()):
        raise ValueError('Original electric rider mount source binding required')
    path = Path(mount['source_path'])
    if not path.is_file() or path.suffix.lower() not in {'.txt', '.md', '.json', '.py'}:
        raise ValueError('Original electric rider mount source unavailable')
    source_bytes = path.read_bytes()
    if hashlib.sha256(source_bytes).hexdigest() != mount['source_sha256']:
        raise ValueError('Original electric rider mount source changed')
    try:
        content = source_bytes.decode('utf-8')
    except UnicodeError as error:
        raise ValueError('Original electric rider mount source unreadable') from error
    if mount['locator'] not in content:
        raise ValueError('Original electric rider mount locator absent')
    offset, yaw = mount['offset_xyz_m'], mount['yaw_deg']
    if (not isinstance(offset, list) or len(offset) != 3 or
            any(type(value) not in (int, float) or not math.isfinite(value) or
                abs(value) > 3 for value in offset) or
            type(yaw) not in (int, float) or not math.isfinite(yaw) or
            abs(yaw) > 180):
        raise ValueError('Finite bounded electric rider mount geometry required')
    return dict(mount)


def spawn_mounted_operator(world, carla, blueprint, bicycle, mount):
    xyz = mount['offset_xyz_m']
    actor = world.spawn_actor(blueprint, carla.Transform(
        carla.Location(x=xyz[0], y=xyz[1], z=xyz[2]),
        carla.Rotation(yaw=mount['yaw_deg'])), attach_to=bicycle,
        attachment_type=carla.AttachmentType.Rigid)
    if actor is None or actor.type_id != blueprint.id or getattr(
            getattr(actor, 'parent', None), 'id', None) != bicycle.id:
        if actor is not None:
            actor.destroy()
        raise RuntimeError('Original electric mounted operator attachment readback failed')
    return actor


def verify_mounted_operator(actor, blueprint_id, bicycle):
    if (actor is None or actor.type_id != blueprint_id or
            actor.attributes.get('role_name') != 'c230266_mounted_operator' or
            getattr(getattr(actor, 'parent', None), 'id', None) != bicycle.id):
        raise RuntimeError('Original electric mounted operator identity or attachment differs')
    return actor


def source_bound_blueprint(library, config):
    matches = library.filter(config['device_blueprint_filter'])
    if len(matches) != 1 or matches[0].id != config['source_bound_blueprint_id']:
        raise RuntimeError('Source-bound electric blueprint unavailable or ambiguous')
    return matches[0]


def pre_spawn_source_bound_blueprint(library, config, source_snapshot=None):
    """Recheck both reviewed classes after world creation, just before spawn."""
    check(config)
    capture_review_required(config)
    if source_snapshot is not None:
        verify_capture_review_sources(source_snapshot)
    blueprint = source_bound_blueprint(library, config)
    if source_snapshot is not None:
        verify_capture_review_sources(source_snapshot)
    return blueprint


def post_spawn_source_bound_actor(actor, config):
    """Reject a changed source or actor binding after the Native spawn call."""
    if (actor is None or actor.type_id != config['source_bound_blueprint_id'] or
            actor.attributes.get('role_name') != 'c230266_rider' or
            getattr(actor, 'parent', None) is not None):
        raise RuntimeError('Original electric actor type or role readback differs, including attachment')
    check(config)
    capture_review_required(config)


def pedestrian_blueprint(library, pattern):
    if pattern != 'walker.pedestrian.*':
        raise ValueError('Original pedestrian blueprint filter differs')
    matches = sorted((bp for bp in library.filter(pattern)
                      if bp.id.startswith('walker.pedestrian.')), key=lambda bp: bp.id)
    if not matches:
        raise RuntimeError('Original pedestrian blueprint unavailable')
    return matches[0]


def post_spawn_pedestrian_actor(actor, blueprint):
    if (actor is None or actor.type_id != blueprint.id or
            actor.attributes.get('role_name') != 'c230266_pedestrian_reference' or
            getattr(actor, 'parent', None) is not None):
        raise RuntimeError('Original pedestrian type, role or attachment readback differs')
    return actor


def pre_capture_source_bound_actors(library, config, bicycle, operator, pedestrian,
                                    source_snapshot=None):
    """Recheck reviewed bytes and all live actors after recorder startup."""
    check(config)
    capture_review_required(config)
    if source_snapshot is not None:
        verify_capture_review_sources(source_snapshot)
    source_bound_blueprint(library, config)
    post_spawn_source_bound_actor(bicycle, config)
    pedestrian_bp = pedestrian_blueprint(library, config['pedestrian_blueprint_filter'])
    verify_mounted_operator(operator, pedestrian_bp.id, bicycle)
    post_spawn_pedestrian_actor(pedestrian, pedestrian_bp)
    if source_snapshot is not None:
        verify_capture_review_sources(source_snapshot)
    return bicycle, operator, pedestrian


def verify_capture_end(library, config, mount, bicycle, operator, pedestrian,
                       frames, source_snapshot=None):
    """Rebind reviewed bytes and live actors before sealing all source frames."""
    if type(frames) is not int or frames != 600:
        raise RuntimeError('Original electric capture ended before all source frames')
    try:
        current_mount = capture_review_required(config)
        if current_mount != mount:
            raise ValueError('Original electric rider mount changed at capture end')
        return pre_capture_source_bound_actors(
            library, config, bicycle, operator, pedestrian, source_snapshot)
    except (ValueError, RuntimeError) as error:
        raise RuntimeError(
            'Original electric source or actor binding changed at capture end') from error


class RiderPolicy:
    def __init__(self, config):
        self.signal_frame = config['signal_frame']
        self.pause_window = tuple(config['pause_window_frames'])
        self.target_speed_mps = config.get('rider_target_speed_mps', 1.4)

    def request(self, frame):
        return {'forward_speed_mps': 0.0 if self.pause_window[0] <= frame < self.pause_window[1] else self.target_speed_mps,
                'audible_signal_request': self.signal_frame is not None and frame == self.signal_frame}


def cleanup_native_attempt(microphone, capture, encoders, owned, changed,
                           client, saved, encoder_exits, output, case_id,
                           restore_world, seal_output, record_exit):
    """Release each owned resource before reporting a cleanup failure."""
    cleanup_error = None
    for resource, action in ((microphone, 'abort'), (capture, 'close')):
        if resource is None:
            continue
        try:
            if action == 'close':
                resource.close(confirmed=False)
            else:
                resource.abort()
        except Exception as error:
            if cleanup_error is None:
                cleanup_error = error
    for encoder in encoders.values():
        try:
            if encoder.poll() is None:
                encoder.kill()
                encoder.wait()
        except Exception as error:
            if cleanup_error is None:
                cleanup_error = error
    for actor in reversed(owned):
        try:
            if hasattr(actor, 'stop'):
                actor.stop()
            actor.destroy()
        except Exception:
            pass
    if changed:
        restored = restore_world(client, saved)
        if (capture is None and microphone is None and cleanup_error is None and
                len(encoder_exits) == len(CAMERAS)):
            seal_output(output, frames=600, restoration=restored, errors=[],
                        encoder_exit_codes=encoder_exits, context={'case_id': case_id})
            record_exit(output)
    if cleanup_error is not None:
        raise RuntimeError('Original electric attempt cleanup failed') from cleanup_error


def mark_tick_microphone(microphone, snapshot, native_frame, video_frame):
    """Join the live microphone clock at the tick, before camera I/O can delay it."""
    if snapshot.frame != native_frame:
        raise RuntimeError('Native snapshot/frame mismatch')
    microphone.mark_frame(video_frame, native_frame)
    return snapshot.timestamp.elapsed_seconds


def verify_native_capture_clock(native_frame, elapsed_seconds, video_frame,
                                first_frame, first_elapsed):
    """Reject a discontinuous or off-rate source before marking live audio."""
    if (type(native_frame) is not int or type(video_frame) is not int or
            type(first_frame) is not int or video_frame < 0 or
            type(elapsed_seconds) not in (int, float) or
            type(first_elapsed) not in (int, float) or
            not math.isfinite(elapsed_seconds) or
            not math.isfinite(first_elapsed) or first_elapsed < 0 or
            elapsed_seconds < 0 or native_frame != first_frame + video_frame):
        raise RuntimeError('Original electric native capture clock or frame invalid')
    time_s = elapsed_seconds - first_elapsed
    if abs(time_s - video_frame / 20) > 0.001:
        raise RuntimeError('Original electric native capture clock drifted from 20 Hz')
    return time_s


def execute(config, output_dir, host, port, config_path=None, config_identity=None):
    check(config)
    mount = capture_review_required(config)
    reviewed_sources = snapshot_capture_review_sources(config)
    verify_capture_review_sources(reviewed_sources)
    verify_capture_config(config_path, config_identity)
    import carla
    from pipeline_capture import PipelineCapture
    from worker_exchange.native_output import FrameMap, seal_capture
    from worker_exchange.saved_processing import record_native_exit
    from worker_exchange.world_restore import snapshot, restore

    output = Path(output_dir).resolve()
    if not output.is_dir() or (output/'sidewalk-actors.jsonl').exists():
        raise ValueError('New materialized original attempt required')
    microphone_device = os.environ.get(config.get('pedestrian_microphone', {}).get(
        'alsa_device_env',''), '')
    if not microphone_device:
        raise ValueError('Explicit live pedestrian microphone device required')
    speaker_device=os.environ.get(config.get('rider_speaker_alsa_device_env',''), '')
    if config['signal_frame'] is not None and not speaker_device:
        raise ValueError('Explicit live rider signal output required')
    client = carla.Client(host, port)
    client.set_timeout(180)
    saved = snapshot(client)
    previous = client.get_world()
    if saved['settings'].synchronous_mode or any(a.type_id.startswith(
            ('vehicle.', 'walker.', 'sensor.', 'controller.')) for a in previous.get_actors()):
        raise RuntimeError('Exclusive idle Native world required')
    source_bound_blueprint(previous.get_blueprint_library(), config)
    owned, encoders, camera_queues = [], {}, {}
    capture = None
    microphone = None
    encoder_exits = {}
    changed = False
    try:
        world = client.generate_opendrive_world(read_reviewed_road(reviewed_sources),
            carla.OpendriveGenerationParameters(vertex_distance=.5,
                max_road_length=25, wall_height=0, additional_width=0,
                smooth_junctions=False, enable_mesh_visibility=True,
                enable_pedestrian_navigation=False))
        changed = True
        settings = world.get_settings()
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = 1/20
        settings.substepping = True
        settings.max_substep_delta_time = .01
        settings.max_substeps = 10
        world.apply_settings(settings)
        road_map = world.get_map()
        sidewalk = road_map.get_waypoint(carla.Location(x=0, y=-5, z=.5),
            project_to_road=True, lane_type=carla.LaneType.Sidewalk)
        if sidewalk is None or sidewalk.road_id != 1 or sidewalk.lane_id != -2:
            raise RuntimeError('Original Native sidewalk lane readback failed')
        (output/'road.xodr').write_text(road_map.to_opendrive())
        (output/'sidewalk-map-readback.json').write_text(json.dumps({
            'source_kind':'original_native_map_readback', 'road_id':sidewalk.road_id,
            'lane_id':sidewalk.lane_id, 'lane_type':str(sidewalk.lane_type),
            'waypoint_xyz_m':[sidewalk.transform.location.x,
                              sidewalk.transform.location.y,
                              sidewalk.transform.location.z],
            'rider_device_class_verified':False,
            'municipal_applicability_verified':False}, indent=2)+'\n')
        library = world.get_blueprint_library()
        bicycle_bp = pre_spawn_source_bound_blueprint(library, config,
                                                      reviewed_sources)
        bicycle_bp.set_attribute('role_name','c230266_rider')
        bicycle = world.spawn_actor(bicycle_bp, carla.Transform(
            carla.Location(x=config.get('rider_start_x_m', -10),y=-4.5,z=1.0),carla.Rotation(yaw=0)))
        owned.append(bicycle)
        post_spawn_source_bound_actor(bicycle, config)
        verify_capture_review_sources(reviewed_sources)
        operator_bp = pedestrian_blueprint(library, config['pedestrian_blueprint_filter'])
        operator_bp.set_attribute('role_name', 'c230266_mounted_operator')
        operator = spawn_mounted_operator(world, carla, operator_bp, bicycle, mount)
        owned.append(operator)
        verify_mounted_operator(operator, operator_bp.id, bicycle)
        (output/'electric-device-evidence.json').write_text(json.dumps({
            'source_kind':'original_native_electric_device_binding',
            'device_class_requested':config['device_class'],
            'blueprint_id':bicycle.type_id,
            'actor_id':bicycle.id,
            'operator_actor_id':operator.id,
            'operator_blueprint_id':operator.type_id,
            'operator_parent_actor_id':bicycle.id,
            'rider_mount_source_sha256':mount['source_sha256'],
            'source_hashes':{prefix:config[prefix+'_sha256'] for prefix in
                ('native_asset','legal_class','device_type','motor_power')},
            'independent_class_review_complete':False,
            'original_motor_power_measured':False}, indent=2)+'\n')
        pedestrian_bp = pedestrian_blueprint(library, config['pedestrian_blueprint_filter'])
        pedestrian_bp.set_attribute('role_name', 'c230266_pedestrian_reference')
        pedestrian = world.spawn_actor(pedestrian_bp, carla.Transform(
            carla.Location(x=0,y=-5.7,z=1.0),carla.Rotation(yaw=0)))
        owned.append(pedestrian)
        post_spawn_pedestrian_actor(pedestrian, pedestrian_bp)
        camera_mounts = {'overview':(-8,-18,28,-40),
                         'approach':(-10,-11,15,-25),
                         'reference_corner':(0,-12,12,-30),
                         'driver_reference':(8,-10,13,-25)}
        configured_cameras = camera_specs(config)
        for name in CAMERAS:
            spec=configured_cameras[name]
            x,y,z,pitch=camera_mounts[name]
            bp=library.find('sensor.camera.rgb')
            configure_camera_blueprint(bp, spec)
            camera=world.spawn_actor(bp,carla.Transform(carla.Location(x=x,y=y,z=z),
                carla.Rotation(pitch=pitch)))
            owned.append(camera)
            q=queue.Queue();camera.listen(q.put);camera_queues[name]=q
            encoders[name]=subprocess.Popen(['ffmpeg','-nostdin','-hide_banner',
                '-loglevel','error','-y','-f','rawvideo','-pix_fmt','bgra','-s',
                f"{spec['width']}x{spec['height']}",'-r','20','-i','-',
                '-frames:v','600','-c:v','ffv1','-level','1',
                str(output/(name+'.mkv'))],stdin=subprocess.PIPE,
                stderr=subprocess.PIPE)
        microphone=LiveMicrophone(output,microphone_device,pedestrian.id).start()
        pre_capture_source_bound_actors(library, config, bicycle, operator,
                                        pedestrian, reviewed_sources)
        verify_capture_config(config_path, config_identity)
        policy=RiderPolicy(config)
        capture=PipelineCapture(client,bicycle,output,config['case_id'],
                                required_observations=[])
        with FrameMap(output/'video_frames.jsonl') as frame_map, \
                (output/'sidewalk-actors.jsonl').open('x') as actors, \
                (output/'camera-frames.jsonl').open('x') as camera_rows, \
                (output/'rider-signal-playback.jsonl').open('x') as signal_rows:
            initial_time=None
            initial_frame=None
            for index in range(600):
                request=policy.request(index)
                pedestrian_request_speed=config.get('pedestrian_target_speed_mps', 0.8)
                bicycle.set_target_velocity(carla.Vector3D(
                    x=request['forward_speed_mps'],y=0,z=0))
                pedestrian.apply_control(carla.WalkerControl(
                    direction=carla.Vector3D(1,0,0),
                    speed=pedestrian_request_speed))
                if request['audible_signal_request']:
                    # This emits through a live rider-positioned output device.
                    # Independent review must verify placement and actual sound.
                    playback_started_ns=time.monotonic_ns()
                    subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel',
                        'error','-f','lavfi','-i','sine=frequency=1000:duration=0.25',
                        '-f','alsa',speaker_device],
                        check=True,timeout=10)
                    playback_finished_ns=time.monotonic_ns()
                native_frame=world.tick()
                if (bicycle.type_id != config['source_bound_blueprint_id'] or
                        bicycle.attributes.get('role_name') != 'c230266_rider' or
                        getattr(bicycle, 'parent', None) is not None):
                    raise RuntimeError('Original electric rider type, role or attachment changed during capture')
                verify_mounted_operator(operator, operator_bp.id, bicycle)
                post_spawn_pedestrian_actor(pedestrian, pedestrian_bp)
                snap=world.get_snapshot()
                if initial_time is None:
                    initial_time=snap.timestamp.elapsed_seconds
                    initial_frame=native_frame
                time_s=verify_native_capture_clock(
                    native_frame, snap.timestamp.elapsed_seconds, index,
                    initial_frame, initial_time)
                mark_tick_microphone(microphone, snap, native_frame, index)
                if request['audible_signal_request']:
                    signal_rows.write(json.dumps({
                        'source_kind':'live_alsa_rider_signal_playback',
                        'video_frame':index,'native_frame':native_frame,
                        'rider_id':bicycle.id,'blueprint_id':bicycle.type_id,
                        'speaker_device_sha256':hashlib.sha256(
                            speaker_device.encode('utf-8')).hexdigest(),
                        'waveform':'sine_1000_hz_0.25_s',
                        'ffmpeg_exit_code':0,
                        'playback_started_monotonic_ns':playback_started_ns,
                        'playback_finished_monotonic_ns':playback_finished_ns})+'\n')
                image_frames={}
                for name,q in camera_queues.items():
                    image=q.get(timeout=30)
                    while image.frame<native_frame:image=q.get(timeout=30)
                    pixels=verify_camera_image(image,native_frame,configured_cameras[name])
                    encoders[name].stdin.write(pixels)
                    image_frames[name]=image.frame
                    camera_rows.write(json.dumps({'video_frame':index,'camera':name,
                        'native_frame':native_frame,
                        'rgb_sha256':hashlib.sha256(pixels).hexdigest()})+'\n')
                frame_map.append(native_frame,time_s,camera_native_frames=image_frames)
                bt,ot,pt=bicycle.get_transform(),operator.get_transform(),pedestrian.get_transform()
                bv,ov,pv=bicycle.get_velocity(),operator.get_velocity(),pedestrian.get_velocity()
                be,oe,pe=(actor_extent_readback(actor) for actor in
                          (bicycle,operator,pedestrian))
                bc,oc,pc=(actor_bbox_center_readback(actor) for actor in
                          (bicycle,operator,pedestrian))
                actors.write(json.dumps({'video_frame':index,'native_frame':native_frame,
                    'time_s':time_s,'rider_id':bicycle.id,'pedestrian_id':pedestrian.id,
                    'operator_actor_id':operator.id,
                    'operator_blueprint_id':operator.type_id,
                    'operator_role_name':operator.attributes.get('role_name'),
                    'operator_parent_actor_id':getattr(getattr(operator,'parent',None),'id',None),
                    'operator_xyz_m':[ot.location.x,ot.location.y,ot.location.z],
                    'operator_bbox_extent_xyz_m':oe,
                    'operator_bbox_center_xyz_m':oc,
                    'operator_yaw_deg':ot.rotation.yaw,
                    'operator_velocity_xyz_mps':[ov.x,ov.y,ov.z],
                    'operator_mount_source_sha256':mount['source_sha256'],
                    'rider_device_blueprint':bicycle.type_id,
                    'rider_role_name':bicycle.attributes.get('role_name'),
                    'rider_parent_actor_id':getattr(getattr(bicycle,'parent',None),'id',None),
                    'pedestrian_blueprint_id':pedestrian.type_id,
                    'pedestrian_role_name':pedestrian.attributes.get('role_name'),
                    'pedestrian_parent_actor_id':getattr(getattr(pedestrian,'parent',None),'id',None),
                    'rider_xyz_m':[bt.location.x,bt.location.y,bt.location.z],
                    'pedestrian_xyz_m':[pt.location.x,pt.location.y,pt.location.z],
                    'rider_bbox_extent_xyz_m':be,
                    'rider_bbox_center_xyz_m':bc,
                    'pedestrian_bbox_extent_xyz_m':pe,
                    'pedestrian_bbox_center_xyz_m':pc,
                    'rider_yaw_deg':bt.rotation.yaw,'pedestrian_yaw_deg':pt.rotation.yaw,
                    'rider_velocity_xyz_mps':[bv.x,bv.y,bv.z],
                    'pedestrian_velocity_xyz_mps':[pv.x,pv.y,pv.z],
                    'signal_request':request['audible_signal_request'],
                    'requested_speed_mps':request['forward_speed_mps'],
                    'pedestrian_requested_speed_mps':pedestrian_request_speed,
                    'device_class_independently_verified':False,
                    'audio_placement_independently_verified':False})+'\n')
                capture.capture(native_frame,time_s,extra={'c230266_sidewalk':{
                    'rider_id':bicycle.id,'operator_actor_id':operator.id,
                    'pedestrian_id':pedestrian.id,
                    'camera_native_frames':image_frames}})
        microphone.finish()
        microphone=None
        for name,encoder in encoders.items():
            encoder.stdin.close()
            err=encoder.stderr.read()
            encoder_exits[name]=encoder.wait(timeout=180)
            if encoder_exits[name] or not (output/(name+'.mkv')).is_file():
                raise RuntimeError('Original source video encoding failed: '+name+': '+err.decode()[-300:])
            verify_encoded_camera(output/(name+'.mkv'), configured_cameras[name])
        verify_capture_end(library, config, mount, bicycle, operator,
                           pedestrian, index + 1, reviewed_sources)
        verify_capture_review_sources(reviewed_sources)
        verify_capture_config(config_path, config_identity)
        capture.close(confirmed=True);capture=None
        return {'frames':600,'source_cameras':list(CAMERAS),
                'original_audio_recorded':True,
                'physical_and_legal_observation':False}
    finally:
        cleanup_native_attempt(microphone, capture, encoders, owned, changed,
                               client, saved, encoder_exits, output, config['case_id'],
                               restore, seal_capture, record_native_exit)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--config', type=Path, default=HERE / 'config.json')
    parser.add_argument('--output-dir')
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=2000)
    args = parser.parse_args()
    config, config_identity = read_capture_config(args.config)
    summary = check(config)
    policy = RiderPolicy(config)
    assert len([policy.request(i) for i in range(600)]) == 600
    if args.check:
        print(json.dumps(summary, sort_keys=True))
    else:
        if not args.output_dir:raise SystemExit('--output-dir required')
        print(json.dumps(execute(config,args.output_dir,args.host,args.port,
                                 args.config,config_identity)))


if __name__ == '__main__':
    main()
