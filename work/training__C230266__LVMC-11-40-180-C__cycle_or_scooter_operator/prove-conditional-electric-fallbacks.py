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
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    scratch = ROOT / '.runtime-work/c230266-electric-proof-current'
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True)
    assets = []
    for device_class in ('electric_bicycle', 'electric_scooter'):
        source = scratch / (device_class + '.uasset')
        law = scratch / (device_class + '.txt')
        source.write_text('synthetic CPU asset receipt: ' + device_class)
        law.write_text('synthetic CPU class receipt')
        assets.append({'device_class': device_class,
                       'blueprint_id': 'vehicle.custom.' + device_class,
                       'native_asset_source': str(source),
                       'native_asset_sha256': digest(source),
                       'legal_class_source': str(law),
                       'legal_class_sha256': digest(law),
                       **{prefix + '_source': str(law) for prefix in
                          ('device_type', 'motor_power')},
                       **{prefix + '_sha256': digest(law) for prefix in
                          ('device_type', 'motor_power')},
                       'original_class_review_required': True})
    inventory = scratch / 'inventory.json'
    inventory.write_text(json.dumps({'assets': assets}, indent=2) + '\n')
    from electric_case_factory import build, write_inline_bundles
    manifest_path = write_inline_bundles(build(inventory), scratch / 'inline-bundles')
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('delivery_ready') is not False or len(manifest['cases']) != 6:
        raise ValueError('Six unselected conditional electric cases required')
    output = scratch / 'attempts'
    output.mkdir()
    env = dict(os.environ)
    env['SCENARIO_PIPELINE_OUTPUT_ROOT'] = str(output)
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
            destination = output / case_id.rsplit('__', 1)[-1] / candidate_id
            command = [sys.executable, '-B', str(ROOT / 'runtime.py'), 'offline',
                       '--manifest', str(manifest_path), '--case', case_id,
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
            construction = manifest_path.parent / row['construction']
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
               'manifest_sha256': digest(manifest_path), 'case_count': 6,
               'candidate_count': len(proofs), 'log_sha256': digest(log),
               'fixture_kind': 'synthetic_cpu_diagnostic',
               'selected_for_delivery': False, 'physical_acceptance_claimed': False,
               'proofs': proofs}
    (HERE / 'conditional-electric-fallback-proof.json').write_text(
        json.dumps(receipt, indent=2) + '\n')
    return {'passed': True, 'case_count': 6, 'candidate_count': len(proofs),
            'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
