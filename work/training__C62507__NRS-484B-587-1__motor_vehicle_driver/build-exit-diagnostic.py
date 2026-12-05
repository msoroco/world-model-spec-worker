"""Create source-shaped exit diagnostics without claiming a physical capture."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BASE = REPO / 'work/training__C228131__NRS-484B-587-1__motor_vehicle_driver/diagnostic-witness_1.json'
SCRATCH = REPO / '.runtime-work/c62507-dec04'
sys.path.insert(0, str(HERE / 'native'))
from exit_candidate import CAMERAS, target
from exit_geometry import open_drive


def sha(value):
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def rows(value):
    return [json.loads(line) for line in value.splitlines()]


def lines(value):
    return ''.join(json.dumps(item, separators=(',', ':'), allow_nan=False) + '\n'
                   for item in value)


def overview_hash():
    output = SCRATCH / 'exit-diagnostic-overview.mkv'
    if not output.exists():
        output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                        '-n', '-f', 'lavfi', '-i',
                        'color=c=black:s=1920x1080:r=20', '-frames:v', '600',
                        '-an', '-c:v', 'ffv1', '-threads', '1', '-fflags',
                        '+bitexact', '-flags:v', '+bitexact', str(output)], check=True)
    return sha(output.read_bytes())


def build(mode, video_sha):
    spec = json.loads(BASE.read_text())
    keep = {'trace.jsonl', 'video_frames.jsonl', 'capture/recorder_info.txt',
            'capture/evidence.jsonl', 'capture/native/frames.jsonl',
            'capture/manifest.json'}
    spec['files'] = {key: value for key, value in spec['files'].items() if key in keep}
    spec['files']['road.xodr'] = open_drive()
    trace = rows(spec['files']['trace.jsonl'])
    mapping = rows(spec['files']['video_frames.jsonl'])
    evidence = rows(spec['files']['capture/evidence.jsonl'])
    frames = rows(spec['files']['capture/native/frames.jsonl'])
    poses = []
    for index in range(600):
        native = mapping[index]['native_frame']
        time_s = index / 20
        request = target(mode, index)
        x, y = round(request['x_m'], 4), round(request['y_m'], 4)
        body = [[x + dx, y + dy, z]
                for dx, dy in ((-2, -1), (-2, 1), (2, -1), (2, 1))
                for z in (0, 2)]
        camera_frames = {name: native for name in CAMERAS}
        mapping[index].update(time_s=time_s, camera_native_frames=camera_frames)
        trace[index].update(frame=native, time_s=time_s,
                            position={'x': x, 'y': y, 'z': 0},
                            position_m=[x, y, 0], speed_mps=2,
                            speed_mph=4.4738725842, velocity_mps=[2, 0, 0])
        evidence[index].update(original_frame=native, replay_frame=native,
                               recording_time_s=time_s, replay_simulation_time_s=time_s)
        evidence[index]['ego'].update(position_m=[x, y, 0], speed_mps=2,
                                      body_vertices_m=body)
        frames[index]['simulation_time'] = time_s
        original = evidence[index]['original_observations']
        original.update(frame=native, time_s=time_s)
        subject = next(item for item in original['participants']
                       if item['actor_id'] == evidence[index]['actor_id'])
        subject.update(position_m=[x, y, 0], velocity_mps=[2, 0, 0],
                       speed_mps=2, body_vertices_m=body)
        graph = spec['graphs'][index]
        graph['attributes']['observed_evidence'] = original
        graph['nodes'][0]['attributes']['vertex'] = [x, y, 0]
        graph['nodes'][0]['attributes']['threedbbox'] = body
        poses.append({'native_frame': native, 'video_frame': index,
                      'time_s': time_s, 'vehicle_id': 1,
                      'center_xy_m': [x, y], 'footprint_half_width_m': 1,
                      'footprint_half_length_m': 2,
                      'footprint_m': {'min_x': x - 2, 'max_x': x + 2,
                                      'min_y': y - 1, 'max_y': y + 1},
                      'camera_native_frames': camera_frames})
    for name, value in (('trace.jsonl', trace), ('video_frames.jsonl', mapping),
                        ('capture/evidence.jsonl', evidence),
                        ('capture/native/frames.jsonl', frames),
                        ('actor-poses.jsonl', poses)):
        spec['files'][name] = lines(value)
    inventory = {'source_kind': 'native_saved_sample', 'cell_id': 'C62507',
                 'exit_mode': mode, 'subject_id': 1, 'device_actor_id': 2,
                 'subject_blueprint_id': 'vehicle.tesla.model3',
                 'device_blueprint_id': 'synthetic_sign_shape',
                 'highway_road_id_candidate': 1 if mode == 'indicated_exit' else 6,
                 'paved_exit_road_id_candidate': 4 if mode == 'indicated_exit' else 5,
                 'frontage_road_id_candidate': 2 if mode == 'indicated_exit' else 9,
                 'official_status_reviewed': False,
                 'native_lane_connectivity_verified': False}
    spec['files']['access-inventory.json'] = json.dumps(inventory) + '\n'
    authority = {
        'access-authority.txt': 'Synthetic controlled-access designation shape; original authority unresolved.\n',
        'device-authority.txt': 'Synthetic official-device authority shape; original authority unresolved.\n',
        'device-content.txt': 'Synthetic indicated exit notice shape; original content unresolved.\n',
        'device-erection.txt': 'Synthetic erected-device shape; original erection unresolved.\n',
        'exit-extent.txt': 'Synthetic indicated exit interval -1 m to +1 m; original extent unresolved.\n'}
    spec['files'].update(authority)
    inventory_sha = sha(spec['files']['access-inventory.json'])
    road_sha = sha(spec['files']['road.xodr'])
    access = {'review_status': 'synthetic_diagnostic', 'reviewer': 'diagnostic-access',
              'source': 'synthetic access authority', 'road_sha256': road_sha,
              'pose_sha256': sha(spec['files']['actor-poses.jsonl']),
              'inventory_sha256': inventory_sha, 'subject_id': 1,
              'source_sha256': {'access-authority.txt': sha(authority['access-authority.txt'])},
              'controlled_access_highway': True, 'highway_edge_y_m': -3.5}
    device = {'review_status': 'synthetic_diagnostic', 'reviewer': 'diagnostic-device',
              'source': 'synthetic exit device', 'road_sha256': road_sha,
              'frame_map_sha256': sha(spec['files']['video_frames.jsonl']),
              'overview_sha256': video_sha, 'inventory_sha256': inventory_sha,
              'device_actor_id': 2,
              'source_sha256': {name: sha(authority[name]) for name in authority
                                if name != 'access-authority.txt'},
              'device_official': True, 'device_erected': True,
              'device_indicates_exit': True, 'indicated_exit_x_interval_m': [-1, 1],
              'visual_observation': {'video_frame': 100,
                                     'native_frame': mapping[100]['native_frame'],
                                     'time_s': 5, 'device_visible': True,
                                     'exit_indication_visible': True}}
    spec['files']['access-review.json'] = json.dumps(access) + '\n'
    spec['files']['device-review.json'] = json.dumps(device) + '\n'
    spec['files']['fixture-provenance.json'] = json.dumps({
        'diagnostic_fixture': True, 'source': 'synthetic controlled-exit source shape',
        'physical_acceptance_claimed': False}) + '\n'
    manifest = json.loads(spec['files']['capture/manifest.json'])
    manifest.update(case_id=HERE.name + '__' + mode, frames=600,
                    sources={'road.xodr': road_sha,
                             'trace.jsonl': sha(spec['files']['trace.jsonl'])})
    spec['files']['capture/manifest.json'] = json.dumps(manifest, separators=(',', ':')) + '\n'
    for video, name in zip(spec['videos'], CAMERAS):
        video['path'] = name + '.mkv'
        if name == 'overview':
            video['width'], video['height'] = 1920, 1080
    target_path = HERE / ('diagnostic-' + mode + '.json')
    target_path.write_text(json.dumps(spec, separators=(',', ':'), allow_nan=False) + '\n')
    if target_path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError('Returned diagnostic input exceeds 2 MiB')
    source = str(target_path.relative_to(REPO))
    recipe = {'format': 'worker-fixture-recipe',
              'sources': [{'path': 'diagnostic-input.json', 'source': source,
                           'sha256': sha(target_path.read_bytes())}],
              'generator': {'source': source,
                            'sha256': sha(target_path.read_bytes())}}
    (HERE / ('diagnostic-' + mode + '-recipe.json')).write_text(
        json.dumps(recipe, indent=2) + '\n')
    print(mode, 'diagnostic bytes', target_path.stat().st_size)


def main():
    video_sha = overview_hash()
    for mode in ('indicated_exit', 'outside_exit'):
        build(mode, video_sha)


if __name__ == '__main__':
    main()
