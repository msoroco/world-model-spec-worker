"""Run main-manifest recorded-only processing for selected stop variants."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VARIANTS = {
    'stop_no_reference': 'compat-stop_no_reference-primary',
    'stop_sign_only': 'compat-stop_sign_only-primary',
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(variant):
    if variant not in VARIANTS:
        raise ValueError('Unknown stop-reference variant')
    case = HERE.name + '__' + variant
    source = ROOT / '.runtime-work/c111071-dec04' / VARIANTS[variant]
    scratch = ROOT / '.runtime-work/c111071-dec04' / ('saved-main-' + variant)
    manifest = HERE / 'execution-manifest.json'
    validator = ROOT / '.runtime-work/c111071-dec02/decoder/.lake/build/bin/adapterCheck'
    compatibility = json.loads((source / 'compatibility.json').read_text())
    if compatibility.get('passed') is not True or compatibility['case_id'] != case:
        raise ValueError('Public compatibility receipt absent or wrong case')
    if scratch.exists():
        raise ValueError('Saved-processing scratch must be fresh')
    attempt = scratch / 'attempt'
    output = scratch / 'processed'
    scratch.mkdir(parents=True)
    subprocess.run([sys.executable, str(ROOT / 'runtime.py'), 'materialize',
                    '--manifest', str(manifest), '--case', case,
                    '--output', str(attempt)], check=True, stdout=subprocess.DEVNULL)
    for relative, digest in compatibility['fixture_manifest'].items():
        target = attempt / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / relative, target)
        if target.suffix != '.mkv' and sha(target) != digest:
            raise ValueError('Original source copied incorrectly: ' + relative)
    before = {relative: sha(attempt / relative)
              for relative in compatibility['fixture_manifest']}
    command = [sys.executable, str(ROOT / 'runtime.py'), 'process-saved',
               '--manifest', str(manifest), '--case', case,
               '--attempt', str(attempt), '--output', str(output),
               '--library', str(ROOT / 'runtime/library'), '--validator', str(validator)]
    process = subprocess.run(command, text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=1800)
    log = HERE / 'conditional-stop' / variant / 'main-saved-command.log'
    log.write_text(process.stdout.rstrip() + '\n')
    if process.returncode:
        raise RuntimeError('process-saved failed: ' + str(log))
    receipt = json.loads(process.stdout)
    preserved = all(sha(attempt / relative) == digest for relative, digest in before.items())
    if not receipt.get('passed') or receipt.get('missing_evidence') or not receipt.get('originals_preserved') or not preserved:
        raise ValueError('Recorded-only source preservation failed')
    proof = {'format': 'c111071-conditional-selected-saved-proof-v1',
             'passed': True, 'case_id': case,
             'manifest_sha256': sha(manifest),
             'compatibility_sha256': sha(source / 'compatibility.json'),
             'command_log_sha256': sha(log),
             'source_files': len(before), 'source_hashes_preserved': preserved,
             'processing_receipt': receipt,
             'original_native_observed': False,
             'physical_acceptance_claimed': False,
             'legal_verdict_claimed': False}
    target = HERE / 'conditional-stop' / variant / 'main-saved-proof.json'
    target.write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps({'passed': True, 'case_id': case,
                      'source_files': len(before), 'proof_sha256': sha(target)}))


if __name__ == '__main__':
    os.environ.setdefault('SCENARIO_PIPELINE_OUTPUT_ROOT',
                          str(ROOT / '.runtime-work/c111071-dec04'))
    run(sys.argv[1])
