"""Prove source-gated electric fallback CPU closure with synthetic asset bytes.

The six cases remain unselected. This script does not establish device class,
Native spawnability, a physical recording or legal acceptance.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = ROOT / '.runtime-work/c230266-electric-fallback-bundles-v2/conditional-manifest.json'
OUTPUT = ROOT / '.runtime-work/c230266-electric-fallback-cpu-v2'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    manifest = json.loads(MANIFEST.read_text())
    if manifest.get('delivery_ready') is not False or len(manifest['cases']) != 6:
        raise ValueError('Six unselected conditional electric cases required')
    if OUTPUT.exists():
        raise ValueError('Fresh proof output under .runtime-work required')
    OUTPUT.mkdir(parents=True)
    env = dict(os.environ)
    env['SCENARIO_PIPELINE_OUTPUT_ROOT'] = str(OUTPUT)
    env['TMPDIR'] = str(ROOT / '.runtime-work/tmp')
    env['MPLCONFIGDIR'] = str(ROOT / '.runtime-work/matplotlib')
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    proofs = []
    lines = []
    for case in manifest['cases']:
        case_id = case['case_id']
        candidates = [('primary', case)] + [(row['id'], row) for row in case['candidates']]
        if [name for name, _ in candidates] != ['primary', 'fallback1', 'fallback2', 'fallback3']:
            raise ValueError('Three exact electric fallbacks required')
        for candidate_id, row in candidates:
            destination = OUTPUT / case_id.rsplit('__', 1)[-1] / candidate_id
            command = [sys.executable, '-B', str(ROOT / 'runtime.py'), 'offline',
                       '--manifest', str(MANIFEST), '--case', case_id,
                       '--output', str(destination)]
            if candidate_id != 'primary':
                command.extend(('--candidate', candidate_id))
            offline = subprocess.run(command, cwd=ROOT, env=env,
                                     capture_output=True, text=True, timeout=300)
            if offline.returncode:
                raise ValueError('Offline failure: ' + case_id + '/' + candidate_id +
                                 '\n' + offline.stdout + offline.stderr)
            receipt = json.loads(offline.stdout)
            if (receipt.get('offline_passed') is not True or
                    receipt.get('simulation_started') is not False or
                    receipt.get('candidate_id') != candidate_id):
                raise ValueError('Incomplete offline receipt')
            config = json.loads((destination / 'config.json').read_text())
            if config.get('candidate_id') != candidate_id:
                raise ValueError('Materialized electric candidate differs')
            negative = subprocess.run([sys.executable, '-B', '-c',
                'import json; from pathlib import Path; from runner import check; '
                'c=json.loads(Path("config.json").read_text()); '
                'c["native_asset_sha256"]="0"*64; check(c)'],
                cwd=destination, env=env, capture_output=True, text=True, timeout=30)
            if (negative.returncode == 0 or
                    'Electric native_asset source/hash unavailable' not in negative.stderr):
                raise ValueError('Missing-source negative failed: ' + case_id + '/' + candidate_id)
            construction = MANIFEST.parent / row['construction']
            if digest(construction) != row['construction_sha256']:
                raise ValueError('Conditional construction hash changed')
            proof = {'case_id': case_id, 'candidate_id': candidate_id,
                     'construction_sha256': row['construction_sha256'],
                     'offline_log_sha256': digest(destination / 'offline.log'),
                     'offline_passed': True, 'missing_source_rejected': True,
                     'negative_stderr_sha256': hashlib.sha256(negative.stderr.encode()).hexdigest(),
                     'selected_for_delivery': False, 'physical_acceptance_claimed': False}
            proofs.append(proof)
            lines.append(case_id + ' ' + candidate_id +
                         ' offline_passed=1 missing_source_rejected=1')
    log = HERE / 'conditional-electric-fallback-offline.log'
    log.write_text('\n'.join(lines) + '\n')
    receipt = {'format': 'c230266-conditional-electric-fallback-cpu-v1',
               'manifest_sha256': digest(MANIFEST), 'case_count': 6,
               'candidate_count': len(proofs), 'log_sha256': digest(log),
               'selected_for_delivery': False, 'physical_acceptance_claimed': False,
               'proofs': proofs}
    (HERE / 'conditional-electric-fallback-proof.json').write_text(
        json.dumps(receipt, indent=2) + '\n')
    return {'passed': True, 'case_count': 6, 'candidate_count': len(proofs),
            'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
