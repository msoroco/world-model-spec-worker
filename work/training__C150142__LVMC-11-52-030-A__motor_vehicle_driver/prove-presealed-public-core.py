"""Exercise the pinned compatibility core with a preassembled long CPU fixture.

This is a source-bound diagnostic preassembly, not a public compatibility
receipt: runtime.py compatibility does not call the preassembly step.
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
CASE = HERE.name + '__tour_bus_above'
MANIFEST = HERE / 'current-long-public-fallback3-draft-manifest.json'
CONSTRUCTION = 'fallback3'
SKIP = {'candidate-selection.json', 'construction.json', 'config.json'}


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def run(args):
    scratch = args.scratch.resolve()
    if REPO / '.runtime-work' not in scratch.parents or scratch.exists():
        raise ValueError('Use a fresh scratch directory under .runtime-work')
    scratch.mkdir(parents=True)
    source = args.source.resolve()
    attempt = args.attempt.resolve()
    expected = json.loads((HERE / 'current-staged-long-saved-attempt-proof.json').read_text())
    if expected['candidate_id'] != CONSTRUCTION or expected['frames'] != 36122:
        raise ValueError('Selected long source proof differs')
    for name, checksum in expected['staged_source_sha256'].items():
        if sha(source / name) != checksum:
            raise ValueError('Compact archive expansion differs: ' + name)
    for name in ('trace.jsonl', 'video_frames.jsonl', 'capture/evidence.jsonl',
                 'capture/native/frames.jsonl', 'native-raw-actors.jsonl',
                 'native-passenger-actors.jsonl'):
        if not (attempt / name).is_file():
            raise ValueError('Selected preassembled source missing: ' + name)
    if sha(attempt / 'video_frames.jsonl') != expected['full_frame_map_sha256']:
        raise ValueError('Preassembled full frame map differs')
    if sha(attempt / 'trace.jsonl') != expected['full_trace_sha256']:
        raise ValueError('Preassembled full trace differs')
    if sha(attempt / 'capture/native/frames.jsonl') != expected['native_frame_index_sha256']:
        raise ValueError('Preassembled Native frame index differs')

    proposal = scratch / 'proposal'
    subprocess.run([sys.executable, str(REPO / 'runtime.py'), 'materialize',
                    '--manifest', str(MANIFEST), '--case', CASE,
                    '--candidate', CONSTRUCTION, '--output', str(proposal)],
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    fixture = scratch / 'fixture'
    fixture.mkdir()
    for path in attempt.iterdir():
        if path.name in SKIP or (proposal / path.name).exists():
            continue
        target = fixture / path.name
        if path.is_dir():
            shutil.copytree(path, target, copy_function=os.link)
        else:
            os.link(path, target)
    from scenario_pipeline.worker_exchange.common import digest
    from scenario_pipeline.worker_exchange.fixture_recipe import fixture_fingerprint
    from scenario_pipeline.worker_exchange.package_compatibility import _process_fixture
    inventory = fixture_fingerprint(fixture)
    fingerprint = digest(inventory)
    receipt = _process_fixture(MANIFEST, CASE, fixture, scratch / 'compatibility',
                               REPO / 'runtime/library', args.validator.resolve(),
                               CONSTRUCTION, {'fixture_sha256': fingerprint,
                                              'fixture_manifest': inventory})
    result = {'format': 'c150142-presealed-public-core-probe-v1',
              'status': 'passed', 'case_id': CASE, 'candidate_id': CONSTRUCTION,
              'source_kind': 'synthetic_native_sample',
              'fixture_sha256': fingerprint,
              'source_proof_sha256': sha(HERE / 'current-staged-long-saved-attempt-proof.json'),
              'preassembly_script_sha256': sha(Path(__file__)),
              'pinned_core_receipt': {key: value for key, value in receipt.items()
                                      if key != 'fixture_manifest'},
              'pinned_core_fixture_manifest_sha256': digest(receipt['fixture_manifest']),
              'official_public_compatibility_passed': False}
    args.proof.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'status': 'passed', 'fixture_sha256': fingerprint,
                      'proof': str(args.proof)}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--attempt', type=Path, required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--validator', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    if not os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '').startswith(str(REPO / '.runtime-work')):
        raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work first')
    if args.proof.parent.resolve() != HERE:
        raise ValueError('Proof must be under this assignment folder')
    run(args)


if __name__ == '__main__':
    main()
