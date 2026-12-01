"""Positive byte identity and damaged-source checks for the long map."""

import argparse
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def module():
    path = HERE / 'expand-current-long-frame-map.py'
    spec = importlib.util.spec_from_file_location('long_map', path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def rejected(fn, phrase):
    try:
        fn()
    except ValueError as error:
        if phrase not in str(error):
            raise
    else:
        raise AssertionError('Damaged long frame source was accepted')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--expanded', type=Path, required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    args = parser.parse_args()
    impl = module()
    if impl.sha(args.expanded) != impl.EXPECTED_SHA256:
        raise ValueError('Positive full map bytes differ')
    if '.runtime-work' not in args.scratch.resolve().parts:
        raise ValueError('Use scratch under .runtime-work')
    args.scratch.mkdir(parents=True, exist_ok=True)
    rejected(lambda: impl.expand(args.source, args.expanded), 'fresh output')
    lines = args.source.read_text().splitlines()
    for name, field, value, message in (
            ('identity', 'carla_frame', 7, 'identity differs'),
            ('time', 'time_s', -1.0, 'time differs')):
        changed = 1 if name == 'time' else 0
        row = json.loads(lines[changed])
        row[field] = value
        bad = args.scratch / (name + '-map.jsonl')
        altered = lines.copy()
        altered[changed] = json.dumps(row, separators=(',', ':'))
        bad.write_text('\n'.join(altered) + '\n')
        rejected(lambda bad=bad, name=name: impl.expand(bad, args.scratch / (name + '-full.jsonl')),
                 message)
    print(json.dumps({'format': 'c150142-long-map-expansion-boundary-v1',
                      'passed': True, 'expanded_sha256': impl.sha(args.expanded),
                      'negative_existing_output': 'rejected',
                      'negative_frame_identity': 'rejected',
                      'negative_frame_time': 'rejected'}, sort_keys=True))


if __name__ == '__main__':
    main()
