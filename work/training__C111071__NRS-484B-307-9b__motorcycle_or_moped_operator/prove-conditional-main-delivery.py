"""Run source-bound diagnostic delivery checks for selected stop variants."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRATCH = ROOT / '.runtime-work/c111071-dec04'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(variant):
    if variant not in ('stop_no_reference', 'stop_sign_only', 'probe_1', 'probe_2',
                       'yield_wait_for_clearance', 'yield_enter_during_occupancy'):
        raise ValueError('Unknown selected case')
    case = HERE.name + '__' + variant
    is_conditional = variant.startswith('stop_')
    source = SCRATCH / (('saved-main-' if is_conditional else 'old-saved-main-') + variant)
    attempt = source / 'attempt'
    processing = source / 'processed/v0001/processing.json'
    target = HERE / ('conditional-stop' if is_conditional else 'selected-native') / variant
    if not processing.is_file():
        raise ValueError('Saved receipt absent')
    negative_attempt = SCRATCH / ('missing-road-main-' + variant)
    negative_attempt.mkdir(exist_ok=True)
    for item in attempt.iterdir():
        if item.name != 'road_geometry.json':
            link = negative_attempt / item.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(item.resolve())
    base = [sys.executable, str(HERE / 'delivery_audit.py'), '--case', case,
            '--candidate', 'primary', '--processing', str(processing), '--diagnostic']
    positive_command = base + ['--attempt', str(attempt), '--output',
                               str(SCRATCH / (variant + '-delivery-positive.json'))]
    negative_command = base + ['--attempt', str(negative_attempt), '--output',
                               str(SCRATCH / (variant + '-delivery-negative.json'))]
    positive = subprocess.run(positive_command, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
    positive_log = target / 'main-delivery-positive.log'
    positive_log.write_text(positive.stdout.rstrip() + '\n')
    negative = subprocess.run(negative_command, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
    negative_log = target / 'main-delivery-negative.log'
    negative_log.write_text(negative.stdout.rstrip() + '\n')
    if positive.returncode or negative.returncode == 0 or 'Missing original source: road_geometry.json' not in negative.stdout:
        raise ValueError('Diagnostic delivery source chain failed: ' + variant)
    proof = {'case_id': case, 'positive_command': ' '.join(positive_command),
             'positive_exit_code': positive.returncode, 'positive_log': str(positive_log.relative_to(HERE)),
             'positive_log_sha256': sha(positive_log),
             'negative_command': ' '.join(negative_command),
             'negative_exit_code': negative.returncode,
             'negative_log': str(negative_log.relative_to(HERE)),
             'negative_log_sha256': sha(negative_log),
             'diagnostic_only': True, 'physical_acceptance_claimed': False}
    path = target / 'main-delivery-proof.json'
    path.write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps({'passed': True, 'case_id': case, 'proof_sha256': sha(path)}))


if __name__ == '__main__':
    os.environ.setdefault('SCENARIO_PIPELINE_OUTPUT_ROOT', str(SCRATCH))
    run(sys.argv[1])
