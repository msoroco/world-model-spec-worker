"""Boundary checks for the staged long synthetic public source."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
MODULE = HERE / 'stage-current-long-public-source.py'


def load():
    spec = importlib.util.spec_from_file_location('long_stage', MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--fixture', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    module = load()
    proof = json.loads(args.proof.read_text())
    if proof['status'] != 'passed' or proof['native_join']['frame_count'] != 36122:
        raise ValueError('Positive staged source proof differs')
    if proof['script_sha256'] != module.sha(MODULE):
        raise ValueError('Stage implementation changed')
    if module.sha(args.fixture / 'video_frames.jsonl') != proof['materialized_map_sha256']:
        raise ValueError('Staged map changed')
    if module.sha(args.fixture / 'trace.jsonl') != proof['materialized_trace_sha256']:
        raise ValueError('Staged trace changed')
    if module.sha(args.fixture / 'native-raw-actors.jsonl') != proof['native_join']['expanded_sha256']['native-raw-actors.jsonl']:
        raise ValueError('Staged actor source changed')
    try:
        module.stage(args.fixture)
    except ValueError as error:
        if 'fresh destination' not in str(error):
            raise
    else:
        raise AssertionError('Existing fixture destination was accepted')
    bad_map = args.fixture.parent / 'corrupted-long-map.jsonl'
    with (args.fixture / 'video_frames.jsonl').open('rb') as src, bad_map.open('wb') as dst:
        first = src.readline()
        row = json.loads(first)
        row['time_s'] = 999.0
        dst.write((json.dumps(row, separators=(',', ':')) + '\n').encode())
        for block in iter(lambda: src.read(1024 * 1024), b''):
            dst.write(block)
    command = [sys.executable, str(HERE / 'actor-rle-transport.py'), 'unpack',
               '--map', str(bad_map), '--archive', str(HERE / 'current-long-actor-rle.json'),
               '--output-dir', str(args.fixture.parent / 'bad-long-source')]
    run = subprocess.run(command, capture_output=True, text=True)
    if run.returncode == 0 or 'binding differs' not in run.stderr:
        raise AssertionError('Changed frame map was accepted')
    print(json.dumps({'format': 'c150142-long-stage-boundary-v1', 'passed': True,
                      'positive_fixture_sha256': hashlib.sha256(args.proof.read_bytes()).hexdigest(),
                      'negative_existing_output': 'rejected',
                      'negative_changed_frame_map': 'rejected'}, sort_keys=True))


if __name__ == '__main__':
    main()
