"""Stage a selected long synthetic saved attempt, including camera segments."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CASE = HERE.name + '__tour_bus_above'
CANDIDATE = 'fallback3'
VIEWS = ('overview', 'approach', 'reference_corner', 'driver_reference')
SOURCES = ('native-raw-actors.jsonl', 'native-passenger-actors.jsonl',
           'trace.jsonl', 'capture/evidence.jsonl')


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def expand_trace(staged, output):
    """Restore the exact full Native trace from compact rows and actor motion."""
    count = 0
    with (staged / 'native-raw-actors.jsonl').open() as actors, \
         (staged / 'trace.jsonl').open() as compact, output.open('w') as full:
        for actor_line, compact_line in zip(actors, compact, strict=True):
            actor, row = json.loads(actor_line), json.loads(compact_line)
            x, y = actor['ego_center_native_xy_m']
            speed = abs(actor['velocity_native_xyz_mps'][0])
            if (row['frame'] != actor['frame'] or
                    row['time_s'] != actor['time_s'] or
                    row['position_m'] != [x, y]):
                raise ValueError('Compact trace and Native actor differ')
            restored = {'frame': actor['frame'], 'time_s': actor['time_s'],
                        'position': {'x': x, 'y': y, 'z': 0},
                        'position_m': [x, y, 0], 'heading_deg': actor['yaw_deg'],
                        'speed_mps': speed, 'speed_mph': speed / 0.44704,
                        'velocity_mps': actor['velocity_native_xyz_mps'],
                        'control': {}}
            full.write(json.dumps(restored) + '\n')
            count += 1
    expected = json.loads((HERE / 'current-compact-long-trace-motion-proof.json').read_text())
    if count != expected['frames'] or sha(output) != expected['full_trace_sha256']:
        raise ValueError('Restored full Native trace differs from retained source')
    return count


def stage(staged, full_map, attempt):
    staged, full_map, attempt = map(lambda p: Path(p).resolve(),
                                    (staged, full_map, attempt))
    private = REPO / '.runtime-work'
    if private not in attempt.parents or attempt.exists():
        raise ValueError('Use a fresh attempt under .runtime-work')
    source_proof = json.loads((HERE / 'current-staged-long-public-source-proof.json').read_text())
    expected = source_proof['native_join']['expanded_sha256']
    expected['trace.jsonl'] = source_proof['materialized_trace_sha256']
    expected['video_frames.jsonl'] = source_proof['materialized_map_sha256']
    for name, digest in expected.items():
        if name.startswith('capture/native/'):
            continue
        if sha(staged / name) != digest:
            raise ValueError('Staged source differs: ' + name)
    frame_proof = json.loads((HERE / 'current-staged-long-full-frame-map-proof.json').read_text())
    if sha(full_map) != frame_proof['expanded_sha256']:
        raise ValueError('Full frame map differs from reconstructed source')
    manifest = HERE / 'execution-manifest.json'
    command = [sys.executable, str(REPO / 'runtime.py'), 'materialize',
               '--manifest', str(manifest), '--case', CASE,
               '--candidate', CANDIDATE, '--output', str(attempt)]
    subprocess.run(command, check=True, capture_output=True, text=True)
    for name in SOURCES + tuple(view + '.mkv' for view in VIEWS):
        source = staged / name
        target = attempt / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    native = staged / 'capture/native'
    if sha(native / 'frames.jsonl') != expected['capture/native/frames.jsonl']:
        raise ValueError('Native frame index differs from retained source')
    if sum(1 for _ in (native / 'frames.jsonl').open()) != 36122:
        raise ValueError('Native frame index length differs')
    shutil.copytree(native, attempt / 'capture/native', copy_function=os.link)
    compact_trace_sha = sha(attempt / 'trace.jsonl')
    expand_trace(staged, attempt / 'full-trace.jsonl')
    (attempt / 'full-trace.jsonl').replace(attempt / 'trace.jsonl')
    for name in ('statutory-context.json', 'native-map-readback.json'):
        shutil.copyfile(HERE / 'current-staged-long-static-source' / name,
                        attempt / name)
    shutil.copyfile(attempt / 'red-curb-road.xodr', attempt / 'road.xodr')
    shutil.copyfile(full_map, attempt / 'video_frames.jsonl')
    shutil.copytree(staged / 'segments', attempt / 'segments')
    capture = attempt / 'capture'
    (capture / 'recorder_info.txt').write_text(
        'Synthetic CPU diagnostic; CARLA recorder did not run.\n'
        'Create 1: vehicle.mitsubishi.fusorosa\n'
        'Create 2: walker.pedestrian.0001\n')
    capture_manifest = {
        'extraction_confirmed': True,
        'frames': 36122,
        'acquisition': 'synthetic_cpu_fixture',
        'observation_contract_version': 2,
        'required_observations': [],
        'sources': {'road.xodr': sha(attempt / 'road.xodr'),
                    'trace.jsonl': sha(attempt / 'trace.jsonl')},
    }
    (capture / 'manifest.json').write_text(json.dumps(capture_manifest, indent=2) + '\n')
    probes = {}
    for view in VIEWS:
        source = attempt / (view + '.mkv')
        command = ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                   '-show_entries', 'stream=width,height,r_frame_rate',
                   '-of', 'json', str(source)]
        observed = json.loads(subprocess.check_output(command, text=True))
        streams = observed.get('streams', [])
        if len(streams) != 1 or streams[0].get('r_frame_rate') != '20/1':
            raise ValueError('Staged camera stream differs: ' + view)
        probes[view] = streams[0]
    rows = sum(1 for _ in (attempt / 'video_frames.jsonl').open())
    if rows != 36122:
        raise ValueError('Full saved frame map length differs')
    return {'format': 'c150142-staged-long-saved-attempt-v1',
            'passed': True, 'case_id': CASE, 'candidate_id': CANDIDATE,
            'source_kind': 'synthetic_native_sample', 'frames': rows,
            'manifest_sha256': sha(manifest),
            'full_frame_map_sha256': sha(full_map),
            'compact_trace_sha256': compact_trace_sha,
            'full_trace_sha256': sha(attempt / 'trace.jsonl'),
            'native_frame_index_sha256': sha(capture / 'native/frames.jsonl'),
            'capture_manifest_sha256': sha(capture / 'manifest.json'),
            'staged_source_sha256': {name: sha(staged / name) for name in SOURCES},
            'camera_playlist_sha256': {view: sha(staged / (view + '.mkv'))
                                       for view in VIEWS},
            'camera_segment_sha256': {p.name: sha(p) for p in sorted((staged / 'segments').iterdir())},
            'camera_probe': probes, 'script_sha256': sha(Path(__file__)),
            'official_public_compatibility_passed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--staged', type=Path, required=True)
    parser.add_argument('--full-map', type=Path, required=True)
    parser.add_argument('--attempt', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.staged, args.full_map, args.attempt),
                     sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
