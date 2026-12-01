"""Stage the complete long synthetic source after the pinned fixture copy step.

This is a CPU source-preparation probe. The public compatibility command does
not invoke this stage, so its receipt must never be presented as compatibility.
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RECIPE = HERE / 'current-full-concat-trace-recipe-smoke.json'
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


def command(*parts):
    subprocess.run(parts, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def stage(output):
    output = output.resolve()
    if '.runtime-work' not in output.parts or output.exists():
        raise ValueError('Use a fresh destination under .runtime-work')
    command(sys.executable, str(REPO / 'runtime.py'), 'fixture', '--recipe',
            str(RECIPE), '--output', str(output))
    mapping = output / 'video_frames.jsonl'
    if sha(mapping) != sha(HERE / 'current-compact-long-video-frames.jsonl'):
        raise ValueError('Materialized map differs from returned source')
    commands = [
        ('actor-rle-transport.py', 'unpack', '--map', str(mapping), '--archive',
         str(ARCHIVES['actors']), '--output-dir', str(output)),
        ('capture-rle-transport.py', 'unpack', '--map', str(mapping), '--archive',
         str(ARCHIVES['capture']), '--output', str(output / 'capture/evidence.jsonl')),
        ('native-frame-index-transport.py', 'unpack', '--map', str(mapping), '--archive',
         str(ARCHIVES['index']), '--output', str(output / 'capture/native/frames.jsonl')),
        ('native-graph-bundle-transport.py', 'unpack', '--directory',
         str(output / 'capture/native/graphs/base'), '--archive', str(ARCHIVES['graphs'])),
    ]
    for parts in commands:
        command(sys.executable, str(HERE / parts[0]), *parts[1:])
    spec = importlib.util.spec_from_file_location('source_coherence', HERE / 'prove-current-long-native-source-coherence.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    checked = module.inspect(output)
    if checked['status'] != 'passed' or checked['frame_count'] != 36122:
        raise ValueError('Expanded Native source join differs')
    result = {
        'format': 'c150142-staged-long-synthetic-source-v1',
        'status': 'passed',
        'source_kind': 'synthetic_native_sample',
        'script_sha256': sha(Path(__file__)),
        'recipe_sha256': sha(RECIPE),
        'archive_sha256': {key: sha(path) for key, path in ARCHIVES.items()},
        'materialized_map_sha256': sha(mapping),
        'materialized_trace_sha256': sha(output / 'trace.jsonl'),
        'native_join': checked,
        'official_public_compatibility_passed': False,
    }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.output), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
