"""Public offline and missing-review proofs for four unselected electric bundles."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / 'conditional-electric-scaffolds/manifest.json'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean(text):
    return '\n'.join(line.rstrip() for line in text.rstrip().splitlines()) + '\n'


def main():
    manifest = json.loads(MANIFEST.read_text())
    if manifest.get('selected_for_delivery') is not False or len(manifest['cases']) != 4:
        raise ValueError('Exactly four unselected electric CPU scaffolds required')
    env = dict(os.environ)
    output_root = ROOT / '.runtime-work/c230207-electric-scaffolds'
    output_root.mkdir(parents=True, exist_ok=True)
    env['SCENARIO_PIPELINE_OUTPUT_ROOT'] = str(output_root)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    cases = []
    with tempfile.TemporaryDirectory(dir=output_root, prefix='proof-') as scratch:
        for index, entry in enumerate(manifest['cases']):
            case_id = entry['case_id']
            if entry['status'] != 'conditional_unselected_missing_reviewed_asset':
                raise ValueError('Electric scaffold was selected without asset source')
            relative = (case_id.removeprefix(HERE.name + '__')
                        .replace('_mounted_sidewalk', '/mounted_sidewalk')
                        .replace('_walk_cycle', '/walk_cycle'))
            variants = [('primary', entry)] + [(item['id'], item)
                                               for item in entry.get('candidates', [])]
            if [name for name, _ in variants] != [
                    'primary', 'fallback1', 'fallback2', 'fallback3']:
                raise ValueError('Three distinct conditional electric fallbacks required')
            for candidate_id, variant in variants:
                destination = Path(scratch) / str(index) / candidate_id
                command = [sys.executable, '-B', str(ROOT / 'runtime.py'), 'offline',
                           '--manifest', str(MANIFEST), '--case', case_id,
                           '--output', str(destination)]
                if candidate_id != 'primary':
                    command += ['--candidate', candidate_id]
                result = subprocess.run(command, cwd=ROOT, env=env,
                                        capture_output=True, text=True, timeout=300)
                if result.returncode:
                    raise ValueError('Electric scaffold offline failed: ' + result.stdout + result.stderr)
                receipt = json.loads(result.stdout)
                if receipt.get('offline_passed') is not True or receipt.get('simulation_started') is not False:
                    raise ValueError('Electric scaffold offline receipt incomplete')
                config = json.loads((destination / 'config.json').read_text())
                if (config['case_id'] != case_id or config['candidate_id'] != candidate_id or
                        config['electric_asset_review'] is not None or
                        config['selected_for_delivery'] is not False):
                    raise ValueError('Electric scaffold acquired unsupported review or selection')
                negative = subprocess.run([sys.executable, '-B', '-c',
                    'import json; from pathlib import Path; from runner import electric_config; '
                    'electric_config(json.loads(Path("config.json").read_text()))'],
                    cwd=destination, env=env, capture_output=True, text=True, timeout=30)
                if negative.returncode == 0 or 'Exact electric asset review required' not in negative.stderr:
                    raise ValueError('Missing reviewed electric asset was not rejected')
                folder = HERE / 'conditional-electric-scaffolds' / relative
                if candidate_id != 'primary':
                    folder /= candidate_id
                folder.mkdir(parents=True, exist_ok=True)
                (folder / 'scaffold-check.log').write_text(clean((destination / 'offline.log').read_text()))
                (folder / 'missing-source-proof.log').write_text(clean(negative.stderr))
                proof = {'case_id': case_id, 'candidate_id': candidate_id,
                         'construction_sha256': variant['construction_sha256'],
                         'offline_passed': True, 'simulation_started': False,
                         'offline_log_sha256': sha(folder / 'scaffold-check.log'),
                         'missing_review_rejected': True,
                         'missing_source_log_sha256': sha(folder / 'missing-source-proof.log'),
                         'selected_for_delivery': False, 'physical_acceptance_claimed': False}
                (folder / 'proof.json').write_text(json.dumps(proof, indent=2) + '\n')
                cases.append({'case_id': case_id, 'candidate_id': candidate_id,
                              'proof_sha256': sha(folder / 'proof.json')})
    return {'passed': True, 'case_count': len(cases), 'cases': cases,
            'selected_for_delivery': False, 'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
