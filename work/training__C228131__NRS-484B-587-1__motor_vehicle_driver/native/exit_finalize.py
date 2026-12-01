"""Unselected exit candidate: source-bound saved facts, without a legal verdict.

This is a portable candidate for an eligible exit-road assignment. It does not
change the frozen C228131 enter-road selection or certify original authority.
"""
import hashlib
import json
import math
from pathlib import Path
import subprocess

from exit_candidate import CAMERAS, measure

AUTHORITY = ('access-authority.txt', 'device-authority.txt', 'device-content.txt',
             'device-erection.txt', 'exit-extent.txt')
SOURCES = ('road.xodr', 'access-review.json', 'device-review.json',
           'access-inventory.json', 'actor-poses.jsonl', 'video_frames.jsonl', *AUTHORITY,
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


def _review_frame_rgb_sha256(video_path, index, dimensions):
    """Hash the decoded RGB pixels at the exact reviewed overview frame."""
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
    return _sha(process.stdout)


def _reviewed_device_frame(device, frame_map_raw, exit_event):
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
    return {'video_frame': index, 'native_frame': row['native_frame'],
            'time_s': row['time_s'], 'overview_sha256': device['overview_sha256'],
            'device_visible': True, 'exit_indication_visible': True}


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
    }
    facts = measure(raw['actor-poses.jsonl'], raw['video_frames.jsonl'],
                    json.dumps(context, sort_keys=True).encode(), raw['road.xodr'])
    facts['device_visual_review'] = _reviewed_device_frame(
        device, raw['video_frames.jsonl'], facts['exit_events'][0])
    facts['source_sha256'] = source_sha256
    facts['subject_actor_id'] = inventory['subject_id']
    facts['device_actor_id'] = inventory['device_actor_id']
    facts['access_review_status'] = access['review_status']
    facts['device_review_status'] = device['review_status']
    if diagnostic:
        facts['video_decode_verified'] = False
    else:
        facts['source_decode_receipts'] = _decode_original_sources(
            paths, source_sha256['video_frames.jsonl'])
        facts['video_decode_verified'] = True
        frame_sha = _review_frame_rgb_sha256(
            paths['overview.mkv'], facts['device_visual_review']['video_frame'],
            facts['source_decode_receipts']['overview']['dimensions'])
        if device['visual_observation'].get('frame_rgb_sha256') != frame_sha:
            raise ValueError('Exit device reviewed pixel hash differs')
        facts['device_visual_review']['frame_rgb_sha256'] = frame_sha
    facts['original_device_pixels_verified'] = not diagnostic
    return facts
