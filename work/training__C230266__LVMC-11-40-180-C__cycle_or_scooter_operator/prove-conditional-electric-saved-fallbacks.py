"""Saved-source CPU checks for eighteen unselected electric fallbacks.

All device bytes and captures in this proof are synthetic diagnostics. A pass
does not establish original device class, Native spawnability or physical law.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRATCH = Path(os.environ.get('C230266_ELECTRIC_SAVED_SCRATCH',
                            ROOT / '.runtime-work/c230266-electric-saved-fallbacks')).resolve()
if ROOT / '.runtime-work' not in SCRATCH.parents:
    raise ValueError('Electric saved fallback scratch must be under .runtime-work')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stage_fixture(case, destination):
    suffix = case['case_id'].rsplit('__', 1)[-1]
    recipe = HERE / ('diagnostic-recipe-' + suffix + '.json')
    command = [sys.executable, '-B', str(ROOT / 'runtime.py'), 'fixture',
               '--recipe', str(recipe), '--output', str(destination)]
    run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                         timeout=300, env=os.environ.copy())
    if run.returncode:
        raise ValueError('Synthetic fixture failed for ' + suffix + ': ' + run.stderr)
    receipt = json.loads(run.stdout)
    if receipt.get('recipe_sha256') != sha(recipe):
        raise ValueError('Synthetic recipe changed for ' + suffix)
    return suffix, destination, receipt['fixture_sha256']


def main():
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    SCRATCH.mkdir(parents=True)
    os.environ['SCENARIO_PIPELINE_OUTPUT_ROOT'] = str(SCRATCH / 'runtime-output')
    os.environ['TMPDIR'] = str(ROOT / '.runtime-work/tmp')
    os.environ['MPLCONFIGDIR'] = str(ROOT / '.runtime-work/matplotlib')
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    assets = []
    for device_class in ('electric_bicycle', 'electric_scooter'):
        source = SCRATCH / (device_class + '.uasset')
        law = SCRATCH / (device_class + '.txt')
        source.write_text('synthetic CPU asset receipt: ' + device_class)
        law.write_text('synthetic CPU class receipt')
        assets.append({'device_class': device_class,
                       'blueprint_id': 'vehicle.custom.' + device_class,
                       'native_asset_source': str(source),
                       'native_asset_sha256': sha(source),
                       'legal_class_source': str(law),
                       'legal_class_sha256': sha(law),
                       **{prefix + '_source': str(law) for prefix in
                          ('device_type', 'motor_power')},
                       **{prefix + '_sha256': sha(law) for prefix in
                          ('device_type', 'motor_power')},
                       'original_class_review_required': True})
    inventory = SCRATCH / 'inventory.json'
    inventory.write_text(json.dumps({'assets': assets}, indent=2) + '\n')
    from electric_case_factory import build, write_inline_bundles
    manifest_path = write_inline_bundles(build(inventory), SCRATCH / 'inline-bundles')
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('delivery_ready') is not False or len(manifest['cases']) != 6:
        raise ValueError('Six unselected electric cases required')
    bases = SCRATCH / 'base-fixtures'
    bases.mkdir()
    with ThreadPoolExecutor(max_workers=3) as pool:
        staged = dict((suffix, (destination, digest)) for suffix, destination, digest in
                      pool.map(lambda case: stage_fixture(
                          case, bases / case['case_id'].rsplit('__', 1)[-1]),
                          manifest['cases']))
    sys.path.insert(0, str(ROOT / 'runtime/scenario_pipeline'))
    sys.path.insert(0, str(HERE / 'native'))
    from finalize import finalize, SOURCES
    proofs = []
    for case in manifest['cases']:
        suffix = case['case_id'].rsplit('__', 1)[-1]
        base, fixture_sha = staged[suffix]
        if [row['id'] for row in case['candidates']] != [
                'fallback1', 'fallback2', 'fallback3']:
            raise ValueError('Three exact fallbacks required')
        for candidate in case['candidates']:
            construction_path = manifest_path.parent / candidate['construction']
            if sha(construction_path) != candidate['construction_sha256']:
                raise ValueError('Conditional construction changed')
            construction = json.loads(construction_path.read_text())
            files = {row['path']: row['content'] for row in construction['files']}
            config = json.loads(files['config.json'])
            if (config['case_id'] != case['case_id'] or
                    config['candidate_id'] != candidate['id'] or
                    any(config.get(key) != value for key, value in
                        candidate['changed_knobs'].items())):
                raise ValueError('Conditional fallback behavior differs')
            attempt = SCRATCH / 'attempts' / suffix / candidate['id']
            attempt.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(base, attempt, copy_function=os.link)
            evidence_path = attempt / 'electric-device-evidence.json'
            evidence = json.loads(evidence_path.read_text())
            evidence['blueprint_id'] = config['source_bound_blueprint_id']
            evidence['source_hashes'] = {key: config[key + '_sha256'] for key in
                                         ('native_asset', 'legal_class', 'device_type',
                                          'motor_power')}
            evidence_path.unlink()
            evidence_path.write_text(json.dumps(evidence, indent=2) + '\n')
            actors_path = attempt / 'sidewalk-actors.jsonl'
            actors = [json.loads(line) for line in actors_path.read_text().splitlines()]
            for actor in actors:
                actor['rider_device_blueprint'] = evidence['blueprint_id']
                actor['rider_role_name'] = 'c230266_rider'
                actor['rider_parent_actor_id'] = None
                actor['pedestrian_blueprint_id'] = 'walker.pedestrian.0001'
                actor['pedestrian_role_name'] = 'c230266_pedestrian_reference'
                actor['pedestrian_parent_actor_id'] = None
                actor['mounted_operator_id'] = 23
                actor['mounted_operator_blueprint'] = 'walker.pedestrian.0001'
                actor['mounted_operator_parent_actor_id'] = actor['rider_id']
                actor['mounted_operator_attachment_verified'] = True
                actor['mounted_operator_xyz_m'] = actor['rider_xyz_m']
            actors_path.unlink()
            actors_path.write_text(''.join(json.dumps(actor, separators=(',', ':')) + '\n'
                                           for actor in actors))
            for name in ('config.json', 'measurement-contract.json'):
                (attempt / name).write_text(files[name])
            source_names = list(SOURCES) + ['electric-device-evidence.json',
                                            'acquisition-provenance.json',
                                            'pedestrian-microphone.hex']
            before = {name: sha(attempt / name) for name in source_names}
            report_path = attempt / 'analysis-report.json'
            report = finalize(attempt, report_path)
            result = json.loads((attempt / 'result.json').read_text())
            if (report['case_id'] != case['case_id'] or
                    result.get('diagnostic_fixture') is not True or
                    result['target_checks'][0]['physical_cause_confirmed'] is not False or
                    report.get('physical_acceptance_claimed') is not False):
                raise ValueError('Saved synthetic receipt changed its claims')
            if {name: sha(attempt / name) for name in source_names} != before:
                raise ValueError('Original synthetic source bytes changed')
            report_sha, result_sha = sha(report_path), sha(attempt / 'result.json')
            report_path.unlink()
            (attempt / 'result.json').unlink()
            evidence_path.unlink()
            try:
                finalize(attempt, report_path)
            except ValueError as error:
                if 'Missing required source: electric-device-evidence.json' not in str(error):
                    raise
            else:
                raise ValueError('Missing electric source accepted')
            proofs.append({'case_id': case['case_id'], 'candidate_id': candidate['id'],
                           'construction_sha256': candidate['construction_sha256'],
                           'fixture_sha256': fixture_sha,
                           'saved_report_sha256': report_sha,
                           'saved_result_sha256': result_sha,
                           'sources_unchanged': True,
                           'missing_electric_source_rejected': True,
                           'selected_for_delivery': False,
                           'physical_acceptance_claimed': False})
    receipt = {'format': 'c230266-conditional-electric-saved-fallback-cpu-v1',
               'case_count': 6, 'candidate_count': len(proofs),
               'fixture_kind': 'synthetic_cpu_diagnostic',
               'selected_for_delivery': False, 'physical_acceptance_claimed': False,
               'proofs': proofs}
    (HERE / 'conditional-electric-saved-fallback-proof.json').write_text(
        json.dumps(receipt, indent=2) + '\n')
    return {'passed': True, 'case_count': 6, 'candidate_count': len(proofs),
            'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
