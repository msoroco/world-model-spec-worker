"""Decode returned compact Native samples outside an already sealed capture tree.

This deliberately tests the pinned converter's source path contract. The
expanded files remain diagnostic derivations, never original acquisition.
"""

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
ARCHIVES = {
    'actors': ('current-long-actor-rle.json', 'actor-rle-transport.py'),
    'capture': ('current-long-capture-rle.json', 'capture-rle-transport.py'),
    'index': ('current-long-native-frame-index.json', 'native-frame-index-transport.py'),
    'graphs': ('current-long-native-graph-bundle.json', 'native-graph-bundle-transport.py'),
}


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def command(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def run(root):
    root = root.resolve()
    if REPO / '.runtime-work' not in root.parents or root.exists():
        raise ValueError('Use a fresh scratch directory under .runtime-work')
    (root / 'capture').mkdir(parents=True)
    (root / 'compact').mkdir()
    shutil.copyfile(HERE / 'current-compact-long-video-frames.jsonl',
                    root / 'video_frames.jsonl')
    archive_hashes = {}
    for key, (name, _) in ARCHIVES.items():
        source = HERE / name
        if source.stat().st_size > 2 * 1024 * 1024:
            raise ValueError('Returned compact source exceeds file cap')
        target = root / 'compact' / name
        shutil.copyfile(source, target)
        archive_hashes[key] = sha(target)
        if archive_hashes[key] != sha(source):
            raise ValueError('Compact source changed during acquisition copy')
    before = sha(root / 'video_frames.jsonl')
    derived = root / 'derived-native'
    derived.mkdir()
    mapping = root / 'video_frames.jsonl'
    command(HERE / ARCHIVES['actors'][1], 'unpack', '--map', mapping,
            '--archive', root / 'compact' / ARCHIVES['actors'][0],
            '--output-dir', derived)
    command(HERE / ARCHIVES['capture'][1], 'unpack', '--map', mapping,
            '--archive', root / 'compact' / ARCHIVES['capture'][0],
            '--output', derived / 'evidence.jsonl')
    command(HERE / ARCHIVES['index'][1], 'unpack', '--map', mapping,
            '--archive', root / 'compact' / ARCHIVES['index'][0],
            '--output', derived / 'frames.jsonl')
    command(HERE / ARCHIVES['graphs'][1], 'unpack',
            '--archive', root / 'compact' / ARCHIVES['graphs'][0],
            '--directory', derived / 'graphs/base')
    if sha(mapping) != before or any(sha(root / 'compact' / name) != archive_hashes[key]
                                     for key, (name, _) in ARCHIVES.items()):
        raise ValueError('Acquired compact source changed during expansion')
    if any((root / 'capture').iterdir()):
        raise ValueError('Postseal expansion changed capture tree')
    if sum(1 for _ in (derived / 'evidence.jsonl').open()) != 36122:
        raise ValueError('Derived evidence frame count differs')
    from scenario_pipeline.traffic_spec_adapter.adapter import rows
    expected = root / 'capture/evidence.jsonl'
    failure = None
    try:
        rows(expected)
    except FileNotFoundError:
        failure = 'Pinned converter requires capture/evidence.jsonl'
    if failure is None:
        raise ValueError('Pinned converter unexpectedly found original evidence')
    return {'format': 'c150142-postseal-derived-native-v1',
            'status': 'passed', 'frames': 36122,
            'source_kind': 'synthetic_native_sample',
            'compact_sha256': archive_hashes,
            'derived_sha256': {name: sha(derived / name) for name in
                               ('native-raw-actors.jsonl', 'native-passenger-actors.jsonl',
                                'evidence.jsonl', 'frames.jsonl')},
            'capture_tree_unchanged': True,
            'pinned_converter_source_path': 'capture/evidence.jsonl',
            'converter_path_test': failure,
            'official_public_compatibility_passed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    if not os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '').startswith(str(REPO / '.runtime-work')):
        raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work first')
    if args.proof.parent.resolve() != HERE:
        raise ValueError('Proof must be under this assignment folder')
    proof = run(args.scratch)
    args.proof.write_text(json.dumps(proof, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'status': 'passed', 'proof': str(args.proof)}))


if __name__ == '__main__':
    main()
