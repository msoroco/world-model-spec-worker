"""Reconstruct the selected synthetic full frame map from its returned source.

The expansion is a pre-analysis scratch step. It is not part of the pinned
public fixture recipe or an official compatibility receipt.
"""

import argparse
import hashlib
import json
from pathlib import Path

EXPECTED_SHA256 = '4a30f76ba6ef37325ad92b7bc0fd3038303092f687642042552bef2a30f81e2b'
VIEWS = ['overview', 'approach', 'reference_corner', 'driver_reference']
COUNT = 36122


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def expand(source, target):
    target = target.resolve()
    if '.runtime-work' not in target.parts or target.exists():
        raise ValueError('Use a fresh output under .runtime-work')
    count = 0
    previous_time = None
    with source.open(encoding='utf-8') as incoming, target.open('w', encoding='utf-8') as outgoing:
        for count, line in enumerate(incoming, 1):
            row = json.loads(line)
            frame = count - 1
            if set(row) != {'video_frame', 'carla_frame', 'time_s'}:
                raise ValueError('Compact frame fields differ')
            if row['video_frame'] != frame or row['carla_frame'] != frame:
                raise ValueError('Compact frame identity differs')
            time = row['time_s']
            if type(time) not in (int, float) or previous_time is not None and time <= previous_time:
                raise ValueError('Compact frame time differs')
            previous_time = time
            expanded = {'video_frame': frame, 'native_frame': frame,
                        'carla_frame': frame, 'time_s': time, 'views': VIEWS}
            outgoing.write(json.dumps(expanded) + '\n')
    if count != COUNT or sha(target) != EXPECTED_SHA256:
        target.unlink()
        raise ValueError('Expanded full frame-map source differs')
    return {'format': 'c150142-long-frame-map-expansion-v1', 'passed': True,
            'source_kind': 'synthetic_native_sample', 'frames': count,
            'source_sha256': sha(source), 'expanded_sha256': sha(target),
            'script_sha256': sha(Path(__file__)),
            'official_public_compatibility_passed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(expand(args.source, args.output), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
