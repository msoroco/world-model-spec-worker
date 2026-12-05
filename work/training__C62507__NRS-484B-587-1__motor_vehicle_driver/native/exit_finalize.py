"""Unselected exit candidate: source-bound saved facts, without a legal verdict.

This is a portable candidate for an eligible exit-road assignment. It does not
change the frozen C228131 enter-road selection or certify original authority.
"""
import hashlib
import json
import math
from pathlib import Path
from exit_geometry import open_drive
import subprocess

from exit_candidate import CAMERAS, measure

AUTHORITY = ('access-authority.txt', 'device-authority.txt', 'device-content.txt',
             'device-erection.txt', 'exit-extent.txt')
SOURCES = ('road.xodr', 'access-review.json', 'device-review.json',
           'access-inventory.json', 'actor-poses.jsonl', 'video_frames.jsonl', *AUTHORITY,
           *(name + '.mkv' for name in CAMERAS))
CAPTURED = ('road.xodr', 'access-inventory.json', 'actor-poses.jsonl',
            'video_frames.jsonl', 'trace.jsonl', 'device-poses.jsonl',
            *(name + '.mkv' for name in CAMERAS))


def _required(root, name):
    path = root / name
    if not path.is_file():
        raise ValueError('Missing original exit source: ' + name)
    return path


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _file_sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_original_capture(root, source_sha256, exit_mode):
    """Join original exit inputs to a completed Native capture, before review."""
    if exit_mode not in ('indicated_exit', 'outside_exit'):
        raise ValueError('Original exit Native mode missing')
    config_path = Path(__file__).resolve().parents[1] / 'exit-candidate' / (exit_mode + '.json')
    config = json.loads(config_path.read_text())
    config_hash = _sha(json.dumps(config, sort_keys=True, separators=(',', ':')).encode())
    expected = {'case_id': config['case_id'], 'candidate_id': config['candidate_id'],
                'exit_mode': exit_mode, 'config_sha256': config_hash,
                'authored_road_sha256': _sha(open_drive().encode())}
    provenance_path = _required(root, 'acquisition-provenance.json')
    context_path = _required(root, 'acquisition-context.json')
    seal_path = _required(root, 'capture-seal.json')
    provenance = json.loads(provenance_path.read_text())
    acquisition_context = json.loads(context_path.read_text())
    seal = json.loads(seal_path.read_text())
    if (provenance.get('provenance_kind') != 'native'
            or provenance.get('diagnostic_fixture') is not False
            or seal.get('provenance_kind') != 'native'
            or seal.get('diagnostic_fixture') is not False
            or seal.get('format') != 'worker-sealed-capture'
            or seal.get('frames') != 600
            or seal.get('restoration', {}).get('restored') is not True
            or any(code != 0 for code in seal.get('encoder_exit_codes', {}).values())
            or not set(CAMERAS).issubset(seal.get('encoder_exit_codes', {}))):
        raise ValueError('Original exit Native capture seal incomplete')
    if (any(provenance.get(key) != value for key, value in expected.items()) or
            any(acquisition_context.get(key) != value for key, value in expected.items())):
        raise ValueError('Original exit Native capture/config binding differs')
    recorded = seal.get('sources')
    if not isinstance(recorded, dict):
        raise ValueError('Original exit Native capture sources missing')
    for name in CAPTURED:
        if recorded.get(name) != source_sha256[name]:
            raise ValueError('Original exit Native capture source differs: ' + name)
    if recorded.get('acquisition-provenance.json') != _file_sha(provenance_path):
        raise ValueError('Original exit Native provenance differs')
    if recorded.get('acquisition-context.json') != _file_sha(context_path):
        raise ValueError('Original exit Native acquisition context differs')
    return {'capture_seal_sha256': _file_sha(seal_path),
            'acquisition_provenance_sha256': _file_sha(provenance_path),
            'acquisition_context_sha256': _file_sha(context_path),
            'candidate_config_sha256': config_hash,
            'authored_road_sha256': expected['authored_road_sha256']}


def _verify_motion_trace(trace_raw, poses_raw, frames_raw):
    """Join each original motion sample to the captured pose and frame map."""
    traces = [json.loads(line) for line in trace_raw.splitlines() if line.strip()]
    poses = [json.loads(line) for line in poses_raw.splitlines() if line.strip()]
    frames = [json.loads(line) for line in frames_raw.splitlines() if line.strip()]
    if len(traces) != len(poses) or len(traces) != len(frames) or len(traces) != 600:
        raise ValueError('Original exit motion trace coverage missing')
    previous = None
    for trace, pose, frame in zip(traces, poses, frames):
        position = trace.get('position_m')
        xy = pose.get('center_xy_m')
        speed = trace.get('speed_mps')
        trace_time = trace.get('time_s')
        pose_time = pose.get('time_s')
        frame_time = frame.get('time_s')
        if (trace.get('frame') != pose.get('native_frame')
                or trace.get('frame') != frame.get('native_frame')
                or not isinstance(position, list) or len(position) != 3
                or not isinstance(xy, list) or len(xy) != 2
                or any(type(value) not in (int, float) or not math.isfinite(value)
                       for value in (*position, *xy, speed, trace_time, pose_time, frame_time))
                or abs(trace_time - pose_time) > 1e-6
                or abs(trace_time - frame_time) > 1e-6
                or math.hypot(position[0] - xy[0], position[1] - xy[1]) > 1e-5):
            raise ValueError('Original exit motion trace/pose join differs')
        if previous is not None:
            dt = trace['time_s'] - previous['time_s']
            displacement = math.hypot(position[0] - previous['position_m'][0],
                                      position[1] - previous['position_m'][1])
            if (not .04 <= dt <= .06 or
                    abs(displacement / dt - (speed + previous['speed_mps']) / 2) > 1.0):
                raise ValueError('Original exit motion trace speed differs')
        previous = trace
    return {'trace_sha256': _sha(trace_raw), 'joined_frames': 600,
            'speed_displacement_tolerance_mps': 1.0}


def _original_device_profile(inventory, indicated_interval):
    """Bind the captured sign prop and placement to the reviewed exit extent."""
    blueprint = inventory.get('device_blueprint_id')
    location = inventory.get('device_location_m')
    yaw = inventory.get('device_yaw_deg')
    pitch = inventory.get('device_pitch_deg')
    roll = inventory.get('device_roll_deg')
    if (not isinstance(blueprint, str) or not blueprint.startswith('static.prop.')
            or not isinstance(location, list) or len(location) != 3
            or any(type(value) not in (int, float) or not math.isfinite(value)
                   for value in location)
            or any(type(angle) not in (int, float) or not math.isfinite(angle)
                   for angle in (yaw, pitch, roll))
            or not isinstance(indicated_interval, list)
            or len(indicated_interval) != 2
            or any(type(value) not in (int, float) or not math.isfinite(value)
                   for value in indicated_interval)
            or not indicated_interval[0] <= location[0] <= indicated_interval[1]):
        raise ValueError('Original exit device prop/placement differs from reviewed extent')
    return {'blueprint_id': blueprint, 'location_m': location,
            'yaw_deg': yaw, 'pitch_deg': pitch, 'roll_deg': roll}


def _verify_original_device_trace(raw, frame_raw, inventory):
    """Require the captured sign actor at its inventoried pose on every frame."""
    records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    frames = [json.loads(line) for line in frame_raw.splitlines() if line.strip()]
    if len(records) != len(frames) or len(records) != 600:
        raise ValueError('Original exit device pose trace coverage missing')
    expected = inventory.get('device_location_m')
    expected_yaw = inventory.get('device_yaw_deg')
    expected_pitch = inventory.get('device_pitch_deg')
    expected_roll = inventory.get('device_roll_deg')
    for index, (record, frame) in enumerate(zip(records, frames)):
        location = record.get('location_m')
        yaw = record.get('yaw_deg')
        pitch = record.get('pitch_deg')
        roll = record.get('roll_deg')
        time_s = record.get('time_s')
        frame_time = frame.get('time_s')
        if (record.get('video_frame') != index
                or record.get('native_frame') != frame.get('native_frame')
                or record.get('device_actor_id') != inventory.get('device_actor_id')
                or record.get('device_blueprint_id') != inventory.get('device_blueprint_id')
                or not isinstance(location, list) or len(location) != 3
                or not isinstance(expected, list) or len(expected) != 3
                or any(type(value) not in (int, float) or not math.isfinite(value)
                       for value in (*location, *expected, time_s, frame_time, yaw,
                                     expected_yaw, pitch, expected_pitch, roll, expected_roll))
                or any(abs(a - b) > 1e-5 for a, b in zip(location, expected))
                or abs((yaw - expected_yaw + 180) % 360 - 180) > 1e-4
                or abs((pitch - expected_pitch + 180) % 360 - 180) > 1e-4
                or abs((roll - expected_roll + 180) % 360 - 180) > 1e-4
                or abs(time_s - frame_time) > 1e-8):
            raise ValueError('Original exit device pose/frame join differs')
    return {'device_pose_sha256': _sha(raw), 'joined_frames': 600,
            'device_actor_id': inventory['device_actor_id']}


def _decode_original_sources(paths, frame_map_sha256):
    """Require exact-profile full decodes before reporting original video facts."""
    from worker_exchange.media import audit, check_four_view_sources

    sources = {name: paths[name + '.mkv'] for name in CAMERAS}
    check_four_view_sources(sources)
    decoded = {}
    for name, path in sources.items():
        receipt = audit(path, 600, mapping_sha256=frame_map_sha256)
        if receipt['video_sha256'] != _file_sha(path) or receipt['frames'] != 600:
            raise ValueError('Original exit camera decode differs: ' + name)
        decoded[name] = {'video_sha256': receipt['video_sha256'],
                         'rgb_sequence_sha256': receipt['rgb_sequence_sha256'],
                         'frames': receipt['frames'], 'dimensions': receipt['dimensions'],
                         'auditor_sha256': receipt['auditor_sha256']}
    return decoded


def _review_frame_rgb_evidence(video_path, index, dimensions, bbox=None):
    """Hash the reviewed frame and, when supplied, its bounded sign region."""
    width, height = dimensions
    if (type(index) is not int or index < 0 or type(width) is not int
            or type(height) is not int or width <= 0 or height <= 0):
        raise ValueError('Exit device reviewed pixel frame invalid')
    command = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
               '-i', str(video_path), '-vf', f'select=eq(n\\,{index})',
               '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    process = subprocess.run(command, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, check=False)
    if process.returncode or len(process.stdout) != width * height * 3:
        raise ValueError('Exit device reviewed pixel frame missing')
    frame_sha = _sha(process.stdout)
    if bbox is None:
        return {'frame_rgb_sha256': frame_sha}
    if (not isinstance(bbox, list) or len(bbox) != 4
            or any(type(value) is not int for value in bbox)):
        raise ValueError('Exit device reviewed pixel region invalid')
    left, top, right, bottom = bbox
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError('Exit device reviewed pixel region invalid')
    row_bytes = width * 3
    crop = b''.join(process.stdout[y * row_bytes + left * 3:
                                   y * row_bytes + right * 3]
                    for y in range(top, bottom))
    return {'frame_rgb_sha256': frame_sha,
            'bbox_xyxy_px': bbox, 'region_rgb_sha256': _sha(crop)}


def _review_frame_rgb_sha256(video_path, index, dimensions):
    """Compatibility helper for the original four-camera diagnostic proof."""
    return _review_frame_rgb_evidence(video_path, index, dimensions)['frame_rgb_sha256']


def _reviewed_device_frame(device, frame_map_raw, exit_event,
                           inventory=None, device_pose_raw=None):
    """Bind the reviewed sign observation to source video before the exit."""
    review = device.get('visual_observation')
    if not isinstance(review, dict) or review.get('device_visible') is not True or \
            review.get('exit_indication_visible') is not True:
        raise ValueError('Exit device visual review missing')
    index = review.get('video_frame')
    if type(index) is not int or not 0 <= index < exit_event['video_frame']:
        raise ValueError('Exit device visual review must precede exit')
    frame_rows = [json.loads(line) for line in frame_map_raw.splitlines() if line.strip()]
    if len(frame_rows) != 600:
        raise ValueError('Exit device visual review frame map incomplete')
    row = frame_rows[index]
    review_time, source_time = review.get('time_s'), row.get('time_s')
    if (type(review_time) not in (int, float) or type(source_time) not in (int, float)
            or not math.isfinite(review_time) or not math.isfinite(source_time)):
        raise ValueError('Exit device visual review source time differs')
    if row.get('video_frame') != index or review.get('native_frame') != row.get('native_frame') or \
            abs(review_time - source_time) > 1e-8 or \
            row.get('camera_native_frames', {}).get('overview') != row.get('native_frame'):
        raise ValueError('Exit device visual review source frame differs')
    actor_id = None
    if inventory is not None or device_pose_raw is not None:
        if inventory is None or device_pose_raw is None:
            raise ValueError('Exit device visual review actor source missing')
        actor_id = inventory.get('device_actor_id')
        pose_rows = [json.loads(line) for line in device_pose_raw.splitlines() if line.strip()]
        if (type(actor_id) is not int or actor_id <= 0
                or review.get('device_actor_id') != actor_id
                or len(pose_rows) != 600
                or pose_rows[index].get('device_actor_id') != actor_id
                or pose_rows[index].get('video_frame') != index
                or pose_rows[index].get('native_frame') != row['native_frame']
                or pose_rows[index].get('time_s') != source_time):
            raise ValueError('Exit device visual review actor/frame source differs')
    result = {'video_frame': index, 'native_frame': row['native_frame'],
            'time_s': row['time_s'], 'overview_sha256': device['overview_sha256'],
            'device_visible': True, 'exit_indication_visible': True}
    if actor_id is not None:
        result['device_actor_id'] = actor_id
        result['device_pose_sha256'] = _sha(device_pose_raw)
    return result


def observation(root):
    """Measure an exit only after separate access/device source hash joins."""
    root = Path(root)
    paths = {name: _required(root, name) for name in SOURCES}
    raw = {name: path.read_bytes() for name, path in paths.items()
           if not name.endswith('.mkv')}
    source_sha256 = {name: (_file_sha(path) if name.endswith('.mkv') else _sha(raw[name]))
                     for name, path in paths.items()}
    access = json.loads(raw['access-review.json'])
    device = json.loads(raw['device-review.json'])
    inventory = json.loads(raw['access-inventory.json'])
    diagnostic = (root / 'fixture-provenance.json').is_file()
    if not diagnostic:
        trace_raw = _required(root, 'trace.jsonl').read_bytes()
        source_sha256['trace.jsonl'] = _sha(trace_raw)
        device_pose_raw = _required(root, 'device-poses.jsonl').read_bytes()
        source_sha256['device-poses.jsonl'] = _sha(device_pose_raw)
    capture_binding = None if diagnostic else _verify_original_capture(
        root, source_sha256, inventory.get('exit_mode'))
    required_status = 'synthetic_diagnostic' if diagnostic else 'independently_reviewed'
    if access.get('review_status') != required_status or device.get('review_status') != required_status:
        raise ValueError('Independent exit access/device reviews required')
    if not access.get('reviewer') or not device.get('reviewer') or access.get('source') == device.get('source'):
        raise ValueError('Distinct exit review sources required')
    road_sha = _sha(raw['road.xodr'])
    if access.get('road_sha256') != road_sha or device.get('road_sha256') != road_sha:
        raise ValueError('Exit road/review source differs')
    if access.get('pose_sha256') != _sha(raw['actor-poses.jsonl']):
        raise ValueError('Exit pose/access review source differs')
    inventory_sha = _sha(raw['access-inventory.json'])
    if (access.get('inventory_sha256') != inventory_sha or
            device.get('inventory_sha256') != inventory_sha or
            inventory.get('cell_id') != 'C62507' or
            inventory.get('exit_mode') not in ('indicated_exit', 'outside_exit') or
            type(inventory.get('subject_id')) is not int or inventory['subject_id'] <= 0 or
            type(inventory.get('device_actor_id')) is not int or
            inventory['device_actor_id'] <= 0 or
            inventory['device_actor_id'] == inventory['subject_id'] or
            access.get('subject_id') != inventory['subject_id'] or
            device.get('device_actor_id') != inventory['device_actor_id']):
        raise ValueError('Exit access/device acquisition inventory differs')
    pose_lines = raw['actor-poses.jsonl'].splitlines()
    if not pose_lines:
        raise ValueError('Exit subject/acquisition inventory differs')
    first_pose = json.loads(pose_lines[0])
    if first_pose.get('vehicle_id') != inventory['subject_id']:
        raise ValueError('Exit subject/acquisition inventory differs')
    if device.get('frame_map_sha256') != _sha(raw['video_frames.jsonl']):
        raise ValueError('Exit frame/device review source differs')
    if device.get('overview_sha256') != source_sha256['overview.mkv']:
        raise ValueError('Exit device review pixel source differs')
    for name in AUTHORITY:
        owner = access if name == 'access-authority.txt' else device
        if owner.get('source_sha256', {}).get(name) != _sha(raw[name]):
            raise ValueError('Exit authority source differs: ' + name)
    context = {
        'source_kind': 'synthetic_cpu' if diagnostic else 'original_native',
        'road_source_sha256': road_sha,
        'controlled_access_designation_sha256': _sha(raw['access-authority.txt']),
        'official_device_authority_sha256': _sha(raw['device-authority.txt']),
        'device_content_sha256': _sha(raw['device-content.txt']),
        'device_erection_sha256': _sha(raw['device-erection.txt']),
        'exit_extent_source_sha256': _sha(raw['exit-extent.txt']),
        'controlled_access_highway': access.get('controlled_access_highway'),
        'device_official': device.get('device_official'),
        'device_erected': device.get('device_erected'),
        'device_indicates_exit': device.get('device_indicates_exit'),
        'highway_edge_y_m': access.get('highway_edge_y_m'),
        'indicated_exit_x_interval_m': device.get('indicated_exit_x_interval_m'),
        'exit_mode': inventory['exit_mode'],
    }
    facts = measure(raw['actor-poses.jsonl'], raw['video_frames.jsonl'],
                    json.dumps(context, sort_keys=True).encode(), raw['road.xodr'])
    facts['device_visual_review'] = _reviewed_device_frame(
        device, raw['video_frames.jsonl'], facts['exit_events'][0],
        None if diagnostic else inventory, None if diagnostic else device_pose_raw)
    facts['source_sha256'] = source_sha256
    facts['subject_actor_id'] = inventory['subject_id']
    facts['device_actor_id'] = inventory['device_actor_id']
    facts['access_review_status'] = access['review_status']
    facts['device_review_status'] = device['review_status']
    if diagnostic:
        facts['video_decode_verified'] = False
    else:
        facts['original_device_profile'] = _original_device_profile(
            inventory, device.get('indicated_exit_x_interval_m'))
        facts['original_device_pose_join'] = _verify_original_device_trace(
            device_pose_raw, raw['video_frames.jsonl'], inventory)
        facts['original_capture_binding'] = capture_binding
        facts['motion_trace_join'] = _verify_motion_trace(
            trace_raw, raw['actor-poses.jsonl'], raw['video_frames.jsonl'])
        facts['source_decode_receipts'] = _decode_original_sources(
            paths, source_sha256['video_frames.jsonl'])
        facts['video_decode_verified'] = True
        pixel_evidence = _review_frame_rgb_evidence(
            paths['overview.mkv'], facts['device_visual_review']['video_frame'],
            facts['source_decode_receipts']['overview']['dimensions'],
            device['visual_observation'].get('bbox_xyxy_px'))
        if (device['visual_observation'].get('frame_rgb_sha256') !=
                pixel_evidence['frame_rgb_sha256'] or
                device['visual_observation'].get('region_rgb_sha256') !=
                pixel_evidence.get('region_rgb_sha256')):
            raise ValueError('Exit device reviewed pixel hash differs')
        if 'region_rgb_sha256' not in pixel_evidence:
            raise ValueError('Exit device reviewed pixel region missing')
        facts['device_visual_review'].update(pixel_evidence)
    facts['original_device_pixels_verified'] = not diagnostic
    return facts
