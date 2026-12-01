"""Join the returnable synthetic Native source transports frame by frame.

This is a source-transport diagnostic, not an official public compatibility
receipt. All expanded bytes are written to an ignored .runtime-work directory.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
MAP = HERE / 'current-compact-long-video-frames.jsonl'
ARCHIVES = {
    'actors': HERE / 'current-long-actor-rle.json',
    'capture': HERE / 'current-long-capture-rle.json',
    'index': HERE / 'current-long-native-frame-index.json',
    'graphs': HERE / 'current-long-native-graph-bundle.json',
}


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def expand(output):
    output = output.resolve()
    if '.runtime-work' not in output.parts or output.exists():
        raise ValueError('Use a fresh output under .runtime-work')
    output.mkdir(parents=True)
    commands = [
        ['actor-rle-transport.py', 'unpack', '--map', str(MAP), '--archive',
         str(ARCHIVES['actors']), '--output-dir', str(output)],
        ['capture-rle-transport.py', 'unpack', '--map', str(MAP), '--archive',
         str(ARCHIVES['capture']), '--output', str(output / 'capture/evidence.jsonl')],
        ['native-frame-index-transport.py', 'unpack', '--map', str(MAP), '--archive',
         str(ARCHIVES['index']), '--output', str(output / 'capture/native/frames.jsonl')],
        ['native-graph-bundle-transport.py', 'unpack', '--directory',
         str(output / 'capture/native/graphs/base'), '--archive', str(ARCHIVES['graphs'])],
    ]
    for command in commands:
        subprocess.run([sys.executable, str(HERE / command[0]), *command[1:]],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def inspect(output):
    files = [MAP, output / 'native-raw-actors.jsonl',
             output / 'native-passenger-actors.jsonl',
             output / 'capture/evidence.jsonl', output / 'capture/native/frames.jsonl']
    graph_root = output / 'capture/native/graphs/base'
    count = 0
    first_time = last_time = None
    with files[0].open() as mapping, files[1].open() as raw, files[2].open() as passenger, \
            files[3].open() as capture, files[4].open() as index:
        for count, lines in enumerate(zip(mapping, raw, passenger, capture, index, strict=True), 1):
            frame, ego, other, evidence, native = (json.loads(line) for line in lines)
            i = count - 1
            time = frame['time_s']
            if frame['video_frame'] != i or frame['carla_frame'] != i:
                raise ValueError('Frame map identity differs')
            for actor in (ego, other):
                if (actor['frame'], actor['native_frame'], actor['time_s']) != (i, i, time):
                    raise ValueError('Native actor frame/time differs')
            if (evidence['original_frame'], evidence['replay_frame'],
                    evidence['recording_time_s'], evidence['replay_simulation_time_s']) != (i, i, time, time):
                raise ValueError('Capture frame/time differs')
            obs = evidence['original_observations']
            if (obs['frame'], obs['time_s']) != (i, time):
                raise ValueError('Capture observation differs')
            if len(obs['rgb_sensors']) != 4 or any(s['frame'] != i for s in obs['rgb_sensors'].values()):
                raise ValueError('Four-camera frame join differs')
            if (native['frame'], native['time_s'], native['simulation_time'], native['base']) != (
                    i, time, time, f'graphs/base/{i:08d}.pkl'):
                raise ValueError('Native graph index differs')
            graph = graph_root / f'{i:08d}.pkl'
            if not graph.is_file() or graph.stat().st_size == 0:
                raise ValueError('Indexed Native graph missing')
            if first_time is None:
                first_time = time
            last_time = time
    if count != 36122 or len(list(graph_root.glob('*.pkl'))) != count:
        raise ValueError('Native source cardinality differs')
    return {
        'format': 'c150142-long-native-source-coherence-v1',
        'status': 'passed',
        'source_kind': 'synthetic_native_sample',
        'script_sha256': sha(Path(__file__)),
        'frame_count': count,
        'first_time_s': first_time,
        'last_time_s': last_time,
        'frame_map_sha256': sha(MAP),
        'archive_sha256': {name: sha(path) for name, path in ARCHIVES.items()},
        'expanded_sha256': {path.relative_to(output).as_posix(): sha(path) for path in files[1:]},
        'graph_files': count,
        'official_public_compatibility_passed': False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    if not args.check_only:
        expand(args.output)
    print(json.dumps(inspect(args.output), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
