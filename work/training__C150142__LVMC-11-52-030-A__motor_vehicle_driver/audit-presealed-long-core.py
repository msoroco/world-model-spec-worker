"""Audit the already completed long synthetic core without claiming public compatibility."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CASE = HERE.name + '__tour_bus_above'
ROOT = REPO / '.runtime-work'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(scratch):
    scratch = scratch.resolve()
    require(ROOT in scratch.parents, 'Scratch must be under .runtime-work')
    output = scratch / 'compatibility'
    fixture = scratch / 'fixture'
    boundary = read(HERE / 'current-presealed-public-core-converter-boundary.json')
    render = read(HERE / 'current-presealed-public-render-continuation.json')
    require(boundary['case_id'] == CASE and render['case_id'] == CASE, 'Case binding differs')
    require(boundary['candidate_id'] == render['candidate_id'] == 'fallback3', 'Candidate binding differs')
    require(boundary['frames'] == render['frames'] == 36122, 'Frame count differs')
    require(boundary['source_audits_passed'] == 4 and boundary['pinned_full_core_decoder']['exit_code'] == 0,
            'Pinned Core boundary incomplete')
    report = read(output / 'analysis-report.json')
    require(sha(output / 'analysis-report.json') == render['analysis_report_sha256'],
            'Selected analysis report changed')
    contract = read(HERE / 'selected-measurement-contracts/tour_bus_above.json')
    require(contract['case_id'] == CASE, 'Measurement contract case differs')
    sys.path.insert(0, str(REPO / 'runtime'))
    from scenario_pipeline.worker_exchange.measurement_contract import verify_report
    measurements = verify_report(contract, report, fixture)
    require(measurements, 'No selected measurements')
    converter = {}
    for name, expected in boundary['converter_outputs'].items():
        path = output / 'converted' / name
        require(path.stat().st_size == expected['bytes'] and sha(path) == expected['sha256'],
                'Pinned converter output changed: ' + name)
        converter[name] = expected['sha256']
    result = read(output / 'result.json')
    require(result['case_id'] == CASE and result['video_frame_map_reference'] == 'video_frames.jsonl',
            'Selected Native result differs')
    map_hash = sha(output / 'video_frames.jsonl')
    camera_audits = []
    for i, name in enumerate(result['video_references']):
        receipt = read(output / f'source-{i}.json')
        require(receipt['passed'] is True and receipt['frames'] == 36122 and
                receipt['mapping_sha256'] == map_hash and
                receipt['video_sha256'] == sha(output / name),
                'Original camera decode differs: ' + name)
        camera_audits.append({'source': name, 'video_sha256': receipt['video_sha256'],
                              'receipt_sha256': sha(output / f'source-{i}.json')})
    final = read(output / 'final-decode-continuation.json')
    require(final['passed'] is True and final['frames'] == 36122 and
            final['video_sha256'] == render['render_sha256'] == sha(output / 'event_review.webm'),
            'Full rendered video decode differs')
    # Exercise the selected negative on a fresh, small package. The finalizer
    # rejects absent required sources before it reads the long rows or media.
    negative = ROOT / 'c150142-presealed-negative'
    negative.mkdir(exist_ok=True)
    for name in ('finalize_selected.py', 'measure_red_curb.py', 'measure_exceptions.py',
                 'exception_road.py', 'exception_duration.py', 'passenger_activity.py'):
        path = negative / name
        if path.exists():
            require(sha(path) == sha(output / name), 'Negative code changed: ' + name)
        else:
            os.link(output / name, path)
    attempt = negative / 'attempt'
    attempt.mkdir(exist_ok=True)
    for name in ('construction.json', 'config.json', 'assignment-source.json',
                 'statutory-context.json', 'red-curb-road.xodr',
                 'native-map-readback.json', 'native-raw-actors.jsonl'):
        source = output / name
        target = attempt / name
        if target.exists():
            require(sha(target) == sha(source), 'Negative source changed: ' + name)
        else:
            os.link(source, target)
    failed = subprocess.run([sys.executable, str(negative / 'finalize_selected.py'),
                             '--attempt', str(attempt), '--output', str(negative / 'analysis.json')],
                            cwd=negative, capture_output=True, text=True, timeout=30)
    expected_error = contract['negative']['error_contains']
    require(failed.returncode != 0 and expected_error in failed.stderr,
            'Selected missing-source negative failed to reject')
    return {
        'format': 'c150142-presealed-long-core-independent-audit-v1',
        'status': 'passed', 'case_id': CASE, 'candidate_id': 'fallback3',
        'source_kind': 'synthetic_native_sample', 'frames': 36122,
        'measurement_contract_sha256': sha(HERE / 'selected-measurement-contracts/tour_bus_above.json'),
        'selected_measurement_keys': sorted(measurements),
        'selected_measurement_source_hashes': {key: measurements[key]['sources'] for key in measurements},
        'camera_audits': camera_audits, 'converter_sha256': converter,
        'final_decode_receipt_sha256': sha(output / 'final-decode-continuation.json'),
        'render_sha256': final['video_sha256'],
        'negative_exit_code': failed.returncode,
        'negative_expected_error': expected_error,
        'negative_rejected': True,
        'script_sha256': sha(Path(__file__)),
        'official_public_compatibility_passed': False,
        'original_native_observed': False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    require(Path(os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve() in ROOT.glob('*'),
            'Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work first')
    require(args.proof.parent.resolve() == HERE, 'Proof belongs in assignment')
    proof = audit(args.scratch)
    args.proof.write_text(json.dumps(proof, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'status': 'passed', 'proof_sha256': sha(args.proof)}, sort_keys=True))


if __name__ == '__main__':
    main()
