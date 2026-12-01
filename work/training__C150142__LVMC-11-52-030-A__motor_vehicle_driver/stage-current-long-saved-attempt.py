"""Stage a selected long synthetic saved attempt, including camera segments."""

import argparse
import hashlib
import json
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


def stage(staged, full_map, attempt):
    staged, full_map, attempt = map(lambda p: Path(p).resolve(),
                                    (staged, full_map, attempt))
    private = REPO / '.runtime-work'
    if private not in attempt.parents or attempt.exists():
        raise ValueError('Use a fresh attempt under .runtime-work')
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
    for name in ('statutory-context.json', 'native-map-readback.json'):
        shutil.copyfile(HERE / 'current-staged-long-static-source' / name,
                        attempt / name)
    shutil.copyfile(full_map, attempt / 'video_frames.jsonl')
    shutil.copytree(staged / 'segments', attempt / 'segments')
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
