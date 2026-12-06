"""Reviewed-asset-gated original Native electric device capture."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import subprocess
import xml.etree.ElementTree as ET

from geometry import check as geometry_check, open_drive, SIGN_NAME
from electric_asset import _read_source_identity, _source_identities, bind_asset, spawn_asset, validate_review_sources

FRAMES = 600
RATE = 20
ASSIGNMENT = 'training__C230207__LVMC-11-40-180-A__cycle_or_scooter_operator'
CANDIDATE_PROFILES = {
    'primary': (2.3, -65.0),
    'fallback1': (1.8, -65.0),
    'fallback2': (2.7, -65.0),
    'fallback3': (2.3, -58.0),
}
CAMERAS = (
    ('overview', 1920, 1080, 0, -18, 16, -40),
    ('approach', 1280, 720, -65, -9, 7, -18),
    ('reference_corner', 1280, 720, -55, -8, 5, -10),
    ('driver_reference', 1280, 720, 20, -12, 10, -30),
)


def validate_camera_plan(config):
    """Require the materialized request to match the original Native cameras."""
    supplied = config.get('cameras')
    expected = [{'name': name, 'width': width, 'height': height}
                for name, width, height, *_ in CAMERAS]
    if (not isinstance(supplied, list) or len(supplied) != len(expected) or
            any(not isinstance(row, dict) or row != profile
                for row, profile in zip(supplied, expected))):
        raise ValueError('Original electric camera profile differs from construction')
    return expected


def behavior_plan(behavior, target_speed_mps=2.3, cycle_start_x_m=-65):
    if behavior not in {'mounted_sidewalk', 'walk_cycle'}:
        raise ValueError('unknown controlled behavior')
    if (type(target_speed_mps) not in (int, float) or
            not math.isfinite(target_speed_mps) or
            not 0.5 <= target_speed_mps <= 4.0):
        raise ValueError('Finite bounded electric approach speed required')
    if (type(cycle_start_x_m) not in (int, float) or
            not math.isfinite(cycle_start_x_m) or
            not -80 <= cycle_start_x_m <= -57):
        raise ValueError('Finite bounded electric start position required')
    return {'behavior': behavior, 'cycle_start_xy_m': [cycle_start_x_m, -5],
            'operator_start_xy_m': [cycle_start_x_m, -4.2] if behavior == 'walk_cycle' else None,
            'target_speed_mps': target_speed_mps, 'operator_cycle_max_separation_m':
                1.5 if behavior == 'walk_cycle' else None}


def selected_behavior_plan(config, behavior):
    if config.get('controlled_behavior') != behavior:
        raise ValueError('selected construction behavior differs')
    candidate = config.get('candidate_id')
    expected = CANDIDATE_PROFILES.get(candidate) if isinstance(candidate, str) else None
    actual = (config.get('requested_speed_mps'), config.get('cycle_start_x_m'))
    if (expected is None or actual != expected or
            any(type(value) not in (int, float) for value in actual)):
        raise ValueError('Original electric Native candidate profile differs from authored construction')
    return behavior_plan(behavior, *actual)


def selected_case_identity(config, behavior, machine_class):
    expected = f'{ASSIGNMENT}__{machine_class}_{behavior}'
    if (config.get('case_id') != expected or
            config.get('law_id') != 'LVMC-11-40-180-A' or
            config.get('cell_id') != 'C230207' or
            config.get('actor') != 'cycle_or_scooter_operator'):
        raise ValueError('Original electric Native case identity differs from authored construction')
    return expected


def check():
    g = geometry_check()
    if FRAMES / RATE != 30 or len(CAMERAS) != 4 or len({c[0] for c in CAMERAS}) != 4:
        raise ValueError('four cameras and 30-second capture required')
    return {'passed': True, 'geometry': g, 'frames': FRAMES, 'rate_hz': RATE,
            'cameras': [c[0] for c in CAMERAS], 'native_imported': False,
            'physical_acceptance_claimed': False}


def actor_extent_readback(actor, label):
    extent = actor.bounding_box.extent
    values = [extent.x, extent.y, extent.z]
    if any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0
           for value in values):
        raise ValueError(f'Original electric {label} bounding box extent invalid')
    return values


def operator_extent_readback(operator):
    return actor_extent_readback(operator, 'operator')


def device_bbox_center_readback(device, label='device'):
    center = device.bounding_box.location
    values = [center.x, center.y, center.z]
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in values):
        raise ValueError(f'Original electric {label} bounding box center invalid')
    return values


def electric_config(config):
    machine_class = config.get('machine_class')
    review = config.get('electric_asset_review')
    source_root = config.get('electric_asset_source_root')
    if machine_class not in {'electric_bicycle', 'electric_scooter'}:
        raise ValueError('Exact electric machine class required')
    if not isinstance(review, dict) or review.get('machine_class') != machine_class:
        raise ValueError('Exact electric asset review required')
    if source_root is None:
        source_root = os.environ.get('CARLA_ELECTRIC_ASSET_SOURCE_ROOT')
    if not isinstance(source_root, str) or not Path(source_root).is_absolute():
        raise ValueError('Absolute original electric asset source root or CARLA_ELECTRIC_ASSET_SOURCE_ROOT required')
    return machine_class, review, Path(source_root)


def read_capture_config(path):
    """Read the exact configuration whose file identity the capture will retain."""
    data, identity = _read_source_identity(Path(path))
    return json.loads(data), identity


def verify_capture_config(path, identity):
    """Reject changed or replaced configuration before recording or sealing."""
    try:
        _, current = _read_source_identity(Path(path))
    except (OSError, ValueError) as error:
        raise RuntimeError('Original capture configuration changed') from error
    if current != identity:
        raise RuntimeError('Original capture configuration changed')


def mounted_operator_plan(review, binding, source_root):
    """Bind the proposed rider placement to reviewed device geometry bytes."""
    mount = review.get('rider_mount') if isinstance(review, dict) else None
    if not isinstance(mount, dict) or set(mount) != {
            'source_path', 'source_sha256', 'locator', 'offset_xyz_m', 'yaw_deg'}:
        raise ValueError('Source-backed electric rider mount plan required')
    path = mount['source_path']
    if (not isinstance(path, str) or
            binding.get('review_source_sha256', {}).get(path) != mount['source_sha256'] or
            not isinstance(mount['locator'], str) or not mount['locator'].strip()):
        raise ValueError('Electric rider mount source binding missing')
    source = (Path(source_root).resolve() / path).resolve()
    root = Path(source_root).resolve()
    if (root not in source.parents or not source.is_file() or
            source.suffix.lower() not in {'.txt', '.md', '.json', '.py'}):
        raise ValueError('Electric rider mount review source unavailable')
    try:
        source_bytes = source.read_bytes()
        content = source_bytes.decode('utf-8')
    except UnicodeError as error:
        raise ValueError('Electric rider mount review source unreadable') from error
    if hashlib.sha256(source_bytes).hexdigest() != mount['source_sha256']:
        raise ValueError('Electric rider mount review source changed after asset binding')
    if mount['locator'] not in content:
        raise ValueError('Electric rider mount locator absent from reviewed source')
    offset = mount['offset_xyz_m']
    yaw = mount['yaw_deg']
    if (not isinstance(offset, list) or len(offset) != 3 or
            any(type(v) not in (int, float) or not math.isfinite(v) for v in offset) or
            any(abs(v) > 3 for v in offset) or
            type(yaw) not in (int, float) or not math.isfinite(yaw) or abs(yaw) > 180):
        raise ValueError('Finite bounded electric rider mount geometry required')
    # A locator alone can point to a diagram while the proposed transform is
    # invented. Require one unambiguous, machine-readable transform in those
    # same reviewed bytes. Other prose in the source remains unconstrained.
    declarations = [line.partition(':')[2].strip() for line in content.splitlines()
                    if line.startswith('rider_mount_geometry:')]
    if len(declarations) != 1:
        raise ValueError('One reviewed electric rider mount geometry declaration required')
    def unique_members(pairs):
        members = {}
        for key, value in pairs:
            if key in members:
                raise ValueError('Reviewed electric rider mount geometry declaration invalid: duplicate key')
            members[key] = value
        return members
    try:
        declared = json.loads(declarations[0], object_pairs_hook=unique_members)
    except json.JSONDecodeError as error:
        raise ValueError('Reviewed electric rider mount geometry declaration invalid') from error
    if (not isinstance(declared, dict) or set(declared) !=
            {'locator', 'offset_xyz_m', 'yaw_deg'} or
            declared['locator'] != mount['locator'] or
            type(declared['offset_xyz_m']) is not list or
            len(declared['offset_xyz_m']) != 3 or
            any(type(a) not in (int, float) or a != b
                for a, b in zip(declared['offset_xyz_m'], offset)) or
            type(declared['yaw_deg']) not in (int, float) or
            declared['yaw_deg'] != yaw):
        raise ValueError('Electric rider mount geometry differs from reviewed source')
    return dict(mount)


def spawn_mounted_operator(world, carla, walker_bp, bicycle, mount):
    xyz = mount['offset_xyz_m']
    actor = world.spawn_actor(walker_bp, carla.Transform(
        carla.Location(x=xyz[0], y=xyz[1], z=xyz[2]),
        carla.Rotation(yaw=mount['yaw_deg'])), attach_to=bicycle,
        attachment_type=carla.AttachmentType.Rigid)
    if (actor is None or not actor.type_id.startswith('walker.pedestrian.') or
            getattr(getattr(actor, 'parent', None), 'id', None) != bicycle.id):
        if actor is not None:
            actor.destroy()
        raise RuntimeError('Reviewed electric mounted operator attachment readback failed')
    return actor


def verify_spawned_operator(actor, role_name, behavior, bicycle):
    expected_parent = bicycle.id if behavior == 'mounted_sidewalk' else None
    if (actor is None or actor.type_id != 'walker.pedestrian.0001' or
            getattr(actor, 'attributes', {}).get('role_name') != role_name or
            getattr(getattr(actor, 'parent', None), 'id', None) != expected_parent):
        raise RuntimeError('Original electric operator type, role or attachment readback differs')
    return actor


def operator_posture_from_readback(actor, bicycle):
    """Record structural attachment from Native, leaving visual review separate."""
    if actor is None or type(getattr(bicycle, 'id', None)) is not int or bicycle.id <= 0:
        raise RuntimeError('Original electric operator attachment readback missing')
    parent = getattr(actor, 'parent', None)
    if parent is None:
        return 'dismounted', None
    parent_id = getattr(parent, 'id', None)
    if type(parent_id) is int and parent_id == bicycle.id:
        return 'mounted', parent_id
    raise RuntimeError('Original electric operator attachment readback differs')


def verify_spawned_device(actor, blueprint_id):
    """Require the reviewed electric device to remain the same unattached actor."""
    if (actor is None or actor.type_id != blueprint_id or
            getattr(actor, 'attributes', {}).get('role_name') !=
            'c230207_reviewed_electric_subject' or
            getattr(actor, 'parent', None) is not None):
        raise RuntimeError('Original electric device type, role or attachment readback differs')
    return actor


def verify_capture_start(library, machine_class, review, source_root, spawned_bound,
                         bicycle, operator, role_name, behavior, plan,
                         source_identities=None):
    """Recheck reviewed bytes and live actors after recorder setup, before frame one."""
    current = bind_asset(library, machine_class, review, source_root)
    if (any(spawned_bound.get(key) != value for key, value in current.items()) or
            spawned_bound.get('native_actor_id') != bicycle.id or
            bicycle.type_id != current['blueprint_id'] or
            getattr(bicycle, 'attributes', {}).get('role_name') !=
            'c230207_reviewed_electric_subject' or
            getattr(bicycle, 'parent', None) is not None):
        raise RuntimeError('Original electric asset binding changed before capture')
    if (source_identities is not None and
            _source_identities(current, source_root) != source_identities):
        raise RuntimeError('Original electric source identity changed before capture')
    if behavior == 'mounted_sidewalk' and mounted_operator_plan(
            review, current, source_root) != plan.get('operator_mount_review'):
        raise RuntimeError('Original electric rider mount changed before capture')
    verify_spawned_operator(operator, role_name, behavior, bicycle)
    if (source_identities is not None and
            _source_identities(current, source_root) != source_identities):
        raise RuntimeError('Original electric source identity changed during capture readback')
    return current


def verify_capture_end(library, machine_class, review, source_root, spawned_bound,
                       bicycle, operator, role_name, behavior, plan, frames,
                       source_identities=None):
    """Rebind original bytes and live actors before sealing a complete attempt."""
    if type(frames) is not int or frames != FRAMES:
        raise RuntimeError('Original electric capture ended before all source frames')
    try:
        return verify_capture_start(library, machine_class, review, source_root,
                                    spawned_bound, bicycle, operator, role_name,
                                    behavior, plan, source_identities)
    except (ValueError, RuntimeError) as error:
        raise RuntimeError('Original electric source or actor binding changed at capture end') from error


def verify_camera_image(image, native_frame, width, height):
    """Reject a malformed Native camera sample before feeding the FFV1 encoder."""
    if (getattr(image, 'frame', None) != native_frame or
            getattr(image, 'width', None) != width or
            getattr(image, 'height', None) != height or
            len(getattr(image, 'raw_data', b'')) != width * height * 4):
        raise RuntimeError('Original camera frame dimensions or BGRA payload differ')
    return image.raw_data


def verify_native_tick(frame, elapsed, index, first_frame, first_elapsed):
    """Reject a source clock that cannot represent the selected 20 Hz interval."""
    if (type(frame) is not int or type(index) is not int or index < 0 or
            type(elapsed) not in (int, float) or not math.isfinite(elapsed) or
            elapsed < 0):
        raise RuntimeError('Original electric Native frame clock invalid')
    if index == 0:
        return frame, elapsed, 0.0
    if (type(first_frame) is not int or type(first_elapsed) not in (int, float) or
            not math.isfinite(first_elapsed) or frame != first_frame + index or
            abs((elapsed - first_elapsed) - index / RATE) > 0.001):
        raise RuntimeError('Original electric Native frame clock differs from 20 Hz capture')
    return first_frame, first_elapsed, elapsed - first_elapsed


def verify_encoded_camera(path, width, height, frames=FRAMES):
    """Inspect each encoded original camera before confirming the attempt."""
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
                 (stream['width'], stream['height']) == (width, height) and
                 stream.get('r_frame_rate') == f'{RATE}/1' and
                 stream.get('nb_read_frames') == str(frames))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError('Original electric camera decode receipt invalid') from error
    if not valid:
        raise RuntimeError('Original electric camera encoded profile or frame count differs')
    return stream


def electric_context(machine_class, bound, bicycle, readback, behavior, operator, plan):
    if (bound.get('machine_class') != machine_class or
            bound.get('blueprint_id') != bicycle.type_id or
            bound.get('native_actor_id') != bicycle.id or
            not bound.get('review_source_sha256') or
            not bound.get('review_sha256')):
        raise ValueError('Original electric asset binding does not join spawned actor')
    if operator is None or (behavior == 'mounted_sidewalk' and
                            not plan.get('operator_mount_review')):
        raise ValueError('Original electric operator construction missing')
    return {
        'rider_class': machine_class, 'blueprint_id': bicycle.type_id,
        'electric_asset_binding': bound,
        'wheel_characteristics_reviewed': False,
        'sign_id': '100', 'sign_text': SIGN_NAME, 'sign_x_m': -55,
        'sign_orientation': 'positive_s',
        'native_sign_survey': readback['sign'],
        'native_sidewalk_survey': readback['sidewalk'],
        'sidewalk_xy_m': [[-60, -6.5], [60, -6.5], [60, -3.5], [-60, -3.5]],
        'street_name': 'Fremont Street', 'west_boundary': 'Main Street',
        'east_boundary': 'Seventh Street', 'geographic_identity_verified': False,
        'posture_visual_review_required': True,
        'controlled_behavior': behavior,
        'operator_actor_id': operator.id if operator is not None else None,
        'operator_blueprint_id': operator.type_id if operator is not None else None,
        'operator_role_name': getattr(operator, 'attributes', {}).get('role_name'),
        'operator_mount_review': plan.get('operator_mount_review'),
        'operator_attachment_mode': 'rigid_relative' if behavior == 'mounted_sidewalk' else None,
        'electric_original_operator_required': True,
        'dismounted_association_max_separation_m': plan['operator_cycle_max_separation_m'],
        'physical_sign_pixels_verified': False,
    }


def survey(world, carla):
    mapping = world.get_map()
    root = ET.fromstring(mapping.to_opendrive())
    signals = [s for s in root.findall('.//signal') if s.attrib.get('id') == '100']
    if len(signals) != 1 or signals[0].attrib.get('name') != SIGN_NAME or signals[0].attrib.get('orientation') != '+':
        raise RuntimeError('Native signed bicycle restriction readback failed')
    lane_rows = []
    for x in (-40, 0, 40):
        wp = mapping.get_waypoint(carla.Location(x=x, y=-5, z=1),
                                  project_to_road=True, lane_type=carla.LaneType.Sidewalk)
        if wp is None or wp.road_id != 1 or wp.lane_id != -2:
            raise RuntimeError(f'Native governed roadway readback failed at x={x}')
        position = wp.transform.location
        if abs(position.x-x) > 1 or abs(position.y+5) > 1:
            raise RuntimeError(f'Native governed roadway position readback failed at x={x}')
        lane_rows.append({'requested_x_m': x, 'native_xyz_m': [position.x, position.y, position.z],
                          'road_id': wp.road_id, 'lane_id': wp.lane_id})
    return {'sign': dict(signals[0].attrib), 'sidewalk': lane_rows,
            'sign_pixels_confirmed': False, 'geographic_identity_confirmed': False}


def cleanup_native_attempt(capture, encoders, owned, changed, client, saved,
                           completed, encoder_exits, output, case_id, behavior,
                           restore_world, seal_output):
    """Reap owned resources and restore the world even if capture close fails."""
    cleanup_error = None
    if capture is not None:
        try:
            capture.close(confirmed=False)
        except Exception as error:
            cleanup_error = error
    for process in encoders.values():
        try:
            if process.poll() is None:
                process.kill()
                process.wait()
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
        if (completed and capture is None and cleanup_error is None and
                len(encoder_exits) == len(CAMERAS)):
            seal_output(output, frames=FRAMES, restoration=restored, errors=[],
                        encoder_exit_codes=encoder_exits,
                        context={'case_id': case_id, 'controlled_behavior': behavior})
    if cleanup_error is not None:
        raise RuntimeError('Original Native attempt cleanup failed') from cleanup_error


def execute(output_dir, host, port, behavior):
    check()
    output = Path(output_dir).resolve()
    if not output.is_dir() or (output / 'bicycle-poses.jsonl').exists():
        raise ValueError('new materialized original Native attempt required')
    config_path = output / 'config.json'
    config, config_identity = read_capture_config(config_path)
    validate_camera_plan(config)
    plan = selected_behavior_plan(config, behavior)
    machine_class, review, source_root = electric_config(config)
    selected_case_identity(config, behavior, machine_class)
    source_binding = validate_review_sources(machine_class, review, source_root)
    if behavior == 'mounted_sidewalk':
        plan['operator_mount_review'] = mounted_operator_plan(review, source_binding, source_root)
    import carla
    from pipeline_capture import PipelineCapture
    from worker_exchange.native_output import FrameMap, seal_capture
    from worker_exchange.world_restore import snapshot, restore
    client = carla.Client(host, port)
    client.set_timeout(180)
    saved = snapshot(client)
    old = client.get_world()
    if saved['settings'].synchronous_mode or any(a.type_id.startswith(
            ('vehicle.', 'walker.', 'sensor.', 'controller.')) for a in old.get_actors()):
        raise RuntimeError('requires an exclusive idle asynchronous Native world')
    bind_asset(old.get_blueprint_library(), machine_class, review, source_root)
    owned, encoders, queues = [], {}, {}
    encoder_exits = {}
    capture = None
    changed = False
    completed = False
    try:
        world = client.generate_opendrive_world(open_drive(), carla.OpendriveGenerationParameters(
            vertex_distance=.5, max_road_length=25, wall_height=0, additional_width=0,
            smooth_junctions=False, enable_mesh_visibility=True,
            enable_pedestrian_navigation=False))
        changed = True
        settings = world.get_settings()
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = 1 / RATE
        settings.substepping = True
        settings.max_substep_delta_time = .01
        settings.max_substeps = 10
        world.apply_settings(settings)
        readback = survey(world, carla)
        (output / 'road.xodr').write_text(world.get_map().to_opendrive())
        blueprints = world.get_blueprint_library()
        asset_bound = bind_asset(blueprints, machine_class, review, source_root)
        if behavior == 'mounted_sidewalk':
            plan['operator_mount_review'] = mounted_operator_plan(review, asset_bound, source_root)
        capture_source_identities = {}
        bicycle, spawned_bound = spawn_asset(world, machine_class, review, source_root,
            carla.Transform(carla.Location(x=plan['cycle_start_xy_m'][0],
                                           y=plan['cycle_start_xy_m'][1], z=1),
                            carla.Rotation(yaw=0)),
            role_name='c230207_reviewed_electric_subject',
            source_identity_out=capture_source_identities)
        if spawned_bound['blueprint_id'] != asset_bound['blueprint_id']:
            raise RuntimeError('Spawned electric asset binding changed')
        verify_spawned_device(bicycle, spawned_bound['blueprint_id'])
        owned.append(bicycle)
        operator = None
        if behavior in {'walk_cycle', 'mounted_sidewalk'}:
            walker_bp = blueprints.find('walker.pedestrian.0001')
            role_name = ('c230207_' +
                         ('mounted' if behavior == 'mounted_sidewalk' else 'dismounted') +
                         '_operator')
            walker_bp.set_attribute('role_name', role_name)
            if behavior == 'mounted_sidewalk':
                mount = plan['operator_mount_review']
                operator = spawn_mounted_operator(world, carla, walker_bp, bicycle, mount)
            else:
                operator = world.spawn_actor(walker_bp, carla.Transform(
                    carla.Location(x=plan['operator_start_xy_m'][0], y=plan['operator_start_xy_m'][1], z=1),
                    carla.Rotation(yaw=0)))
            if operator is None:
                raise RuntimeError('Original electric operator spawn failed')
            owned.append(operator)
            verify_spawned_operator(operator, role_name, behavior, bicycle)
        context = electric_context(machine_class, spawned_bound, bicycle,
                                   readback, behavior, operator, plan)
        (output / 'restriction-context.json').write_text(json.dumps(context, indent=2) + '\n')
        for name, width, height, x, y, z, pitch in CAMERAS:
            bp = blueprints.find('sensor.camera.rgb')
            bp.set_attribute('image_size_x', str(width))
            bp.set_attribute('image_size_y', str(height))
            bp.set_attribute('fov', '85')
            bp.set_attribute('sensor_tick', str(1 / RATE))
            camera = world.spawn_actor(bp, carla.Transform(
                carla.Location(x=x, y=y, z=z), carla.Rotation(pitch=pitch)))
            owned.append(camera)
            q = queue.Queue()
            camera.listen(q.put)
            queues[name] = q
            encoders[name] = subprocess.Popen([
                'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{width}x{height}',
                '-r', str(RATE), '-i', '-', '-frames:v', str(FRAMES),
                '-c:v', 'ffv1', '-level', '1', str(output / (name + '.mkv'))],
                stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        verify_capture_start(blueprints, machine_class, review, source_root,
                             spawned_bound, bicycle, operator, role_name, behavior,
                             plan, capture_source_identities)
        verify_capture_config(config_path, config_identity)
        capture = PipelineCapture(client, bicycle, output, config['case_id'],
                                  required_observations=[])
        with FrameMap(output / 'video_frames.jsonl') as frame_map, \
                (output / 'bicycle-poses.jsonl').open('x') as poses:
            first_frame = None
            first_elapsed = None
            for index in range(FRAMES):
                bicycle.set_target_velocity(carla.Vector3D(x=plan['target_speed_mps'], y=0, z=0))
                if behavior == 'walk_cycle':
                    operator.apply_control(carla.WalkerControl(direction=carla.Vector3D(x=1, y=0, z=0),
                                                              speed=plan['target_speed_mps'], jump=False))
                native_frame = world.tick()
                verify_spawned_device(bicycle, spawned_bound['blueprint_id'])
                verify_spawned_operator(operator, role_name, behavior, bicycle)
                posture, operator_parent_id = operator_posture_from_readback(operator, bicycle)
                native_snapshot = world.get_snapshot()
                if native_snapshot.frame != native_frame:
                    raise RuntimeError('Native frame/snapshot identity differs')
                absolute_time = native_snapshot.timestamp.elapsed_seconds
                first_frame, first_elapsed, relative_time = verify_native_tick(
                    native_frame, absolute_time, index, first_frame, first_elapsed)
                transform = bicycle.get_transform()
                velocity = bicycle.get_velocity()
                operator_transform = operator.get_transform() if operator is not None else None
                operator_velocity = operator.get_velocity() if operator is not None else None
                operator_extent = operator_extent_readback(operator)
                operator_bbox_center = device_bbox_center_readback(operator, 'operator')
                device_extent = actor_extent_readback(bicycle, 'device')
                device_bbox_center = device_bbox_center_readback(bicycle)
                mapped = {}
                camera_hashes = {}
                for name, width, height, *_ in CAMERAS:
                    image = queues[name].get(timeout=30)
                    while image.frame < native_frame:
                        image = queues[name].get(timeout=30)
                    pixels = verify_camera_image(image, native_frame, width, height)
                    encoders[name].stdin.write(pixels)
                    mapped[name] = image.frame
                    camera_hashes[name] = hashlib.sha256(pixels).hexdigest()
                frame_map.append(native_frame, relative_time, camera_native_frames=mapped,
                                 camera_bgra_sha256=camera_hashes)
                poses.write(json.dumps({'video_frame': index, 'native_frame': native_frame,
                    'time_s': relative_time, 'native_elapsed_seconds': absolute_time,
                    'rider_xy_m': [transform.location.x, transform.location.y],
                    'rider_z_m': transform.location.z,
                    'rider_velocity_z_mps': velocity.z,
                    'rider_yaw_deg': transform.rotation.yaw,
                    'device_bbox_extent_xyz_m': device_extent,
                    'device_bbox_center_xyz_m': device_bbox_center,
                    'velocity_xy_mps': [velocity.x, velocity.y],
                    'device_requested_speed_mps': plan['target_speed_mps'],
                    'operator_requested_speed_mps': plan['target_speed_mps']
                    if behavior == 'walk_cycle' else None,
                    'rider_actor_id': bicycle.id, 'rider_blueprint_id': bicycle.type_id,
                    'rider_role_name': getattr(bicycle, 'attributes', {}).get('role_name'),
                    'rider_parent_actor_id': getattr(getattr(bicycle, 'parent', None), 'id', None),
                    'mounted_posture': posture, 'machine_class': machine_class,
                    'electric_asset_blueprint_id': spawned_bound['blueprint_id'],
                    'controlled_behavior': behavior,
                    'operator_actor_id': operator.id if operator is not None else None,
                    'operator_blueprint_id': operator.type_id if operator is not None else None,
                    'operator_role_name': getattr(operator, 'attributes', {}).get('role_name'),
                    'operator_parent_actor_id': operator_parent_id,
                    'operator_attachment_verified': posture == 'mounted',
                    'operator_xy_m': [operator_transform.location.x, operator_transform.location.y]
                    if operator_transform is not None else None,
                    'operator_z_m': operator_transform.location.z
                    if operator_transform is not None else None,
                    'operator_velocity_z_mps': operator_velocity.z
                    if operator_velocity is not None else None,
                    'operator_velocity_xy_mps': [operator_velocity.x, operator_velocity.y]
                    if operator_velocity is not None else None,
                    'operator_bbox_extent_xyz_m': operator_extent,
                    'operator_bbox_center_xyz_m': operator_bbox_center,
                    'operator_yaw_deg': operator_transform.rotation.yaw}) + '\n')
                capture.capture(native_frame, relative_time, extra={
                    'c230207_sidewalk': {'cycle_actor_id': bicycle.id,
                                         'operator_actor_id': operator.id if operator else None,
                                         'camera_native_frames': mapped}})
        for name, process in encoders.items():
            process.stdin.close()
            stderr = process.stderr.read()
            encoder_exits[name] = process.wait(timeout=180)
            if encoder_exits[name] or not (output / (name + '.mkv')).is_file():
                raise RuntimeError(f'Original camera encoding failed: {name}: {stderr.decode()[-400:]}')
            profile = next(spec for spec in CAMERAS if spec[0] == name)
            verify_encoded_camera(output / (name + '.mkv'), profile[1], profile[2])
        verify_capture_end(blueprints, machine_class, review, source_root,
                           spawned_bound, bicycle, operator, role_name, behavior,
                           plan, index + 1, capture_source_identities)
        verify_capture_config(config_path, config_identity)
        capture.close(confirmed=True)
        capture = None
        (output / 'acquisition-provenance.json').write_text(json.dumps({
            'provenance_kind': 'native', 'diagnostic_fixture': False,
            'case_id': config['case_id'], 'controlled_behavior': behavior,
            'machine_class': machine_class, 'electric_asset_binding': spawned_bound,
            'physical_acceptance_claimed': False}, indent=2) + '\n')
        completed = True
        return {'frames': FRAMES, 'camera_names': list(queues),
                'native_survey': readback, 'electric_asset_binding': spawned_bound,
                'physical_acceptance_claimed': False}
    finally:
        cleanup_native_attempt(capture, encoders, owned, changed, client, saved,
                               completed, encoder_exits, output, config['case_id'], behavior,
                               restore, seal_capture)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--check', action='store_true')
    p.add_argument('--execute', action='store_true')
    p.add_argument('--output-dir')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=2000)
    p.add_argument('--behavior', choices=('mounted_sidewalk', 'walk_cycle'), default='mounted_sidewalk')
    a = p.parse_args()
    if a.check:
        print(json.dumps(check()))
    else:
        if not a.output_dir:
            raise SystemExit('--output-dir required for Native execution')
        config = json.loads((Path(a.output_dir) / 'config.json').read_text())
        behavior = config['controlled_behavior']
        if a.execute and a.behavior != 'mounted_sidewalk' and a.behavior != behavior:
            raise SystemExit('explicit behavior differs from selected construction')
        print(json.dumps(execute(a.output_dir, a.host, a.port, behavior)))
