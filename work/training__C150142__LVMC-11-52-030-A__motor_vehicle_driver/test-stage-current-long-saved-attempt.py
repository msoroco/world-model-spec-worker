"""Reject altered full maps, missing camera segments and nonfresh attempts."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRIPT = HERE / 'stage-current-long-saved-attempt.py'
spec = importlib.util.spec_from_file_location('saved_stage', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rejected(call, label):
    try:
        call()
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as error:
        return {'name': label, 'rejected': True,
                'error_type': type(error).__name__}
    raise ValueError('Damaged saved stage was accepted: ' + label)


def test(staged, full_map):
    staged, full_map = Path(staged).resolve(), Path(full_map).resolve()
    scratch = REPO / '.runtime-work'
    with tempfile.TemporaryDirectory(prefix='c150142-saved-stage-neg-', dir=scratch) as tmp:
        root = Path(tmp)
        changed = root / 'changed-video-frames.jsonl'
        shutil.copyfile(full_map, changed)
        with changed.open('a') as stream:
            stream.write('x')
        tests = [rejected(lambda: module.stage(staged, changed, root / 'changed-attempt'),
                          'changed-full-frame-map')]
        damaged = root / 'missing-segment-source'
        shutil.copytree(staged, damaged, copy_function=os.link)
        (damaged / 'segments/overview-base.mkv').unlink()
        tests.append(rejected(lambda: module.stage(damaged, full_map, root / 'missing-segment-attempt'),
                              'missing-camera-segment'))
        occupied = root / 'occupied-attempt'
        occupied.mkdir()
        tests.append(rejected(lambda: module.stage(staged, full_map, occupied),
                              'nonfresh-attempt'))
    return {'format': 'c150142-staged-long-saved-attempt-boundary-v1',
            'passed': all(t['rejected'] for t in tests), 'tests': tests,
            'script_sha256': sha(SCRIPT), 'test_script_sha256': sha(Path(__file__)),
            'official_public_compatibility_passed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--staged', type=Path, required=True)
    parser.add_argument('--full-map', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(test(args.staged, args.full_map), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
