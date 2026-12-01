"""Build an isolated, unselected four-case synthetic compatibility repository.

Only .runtime-work is materialized. The returned assignment proposals and
delivery manifests stay unchanged until reviewed electric assets exist.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MINI = ROOT / '.runtime-work/c230207-electric-public-compat-mini'
PACKAGE = MINI / 'work' / HERE.name
KINDS = ('electric_bicycle', 'electric_scooter')
BEHAVIORS = ('walk_cycle', 'mounted_sidewalk')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + '\n')


def require_scratch_environment():
    output = Path(os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve()
    if ROOT / '.runtime-work' not in output.parents:
        raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work first')


def source_fixture(kind, behavior):
    spec = importlib.util.spec_from_file_location(
        'c230207_synthetic_saved_fixture', HERE / 'prove-electric-finalize.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.fixture(kind, behavior)


def build():
    require_scratch_environment()
    if MINI.exists():
        shutil.rmtree(MINI)
    PACKAGE.mkdir(parents=True)
    plan = json.loads((HERE / 'case-plan.json').read_text())
    ids = [f'{HERE.name}__{kind}_{behavior}'
           for kind in KINDS for behavior in BEHAVIORS]
    for row in plan['requirement_dispositions']:
        if row['status'] == 'selected_required':
            row['case_ids'] = ids
    write(PACKAGE / 'case-plan.json', plan)
    source_proposals = json.loads((HERE / 'proposals/cases.json').read_text())
    templates = {row['case_id'].rsplit('__', 1)[-1]: row
                 for row in source_proposals['cases'] if row['target_type'] != 'baseline'}
    proposals = {**source_proposals, 'status': 'synthetic_diagnostic_unselected',
                 'cases': []}
    entries = []
    for kind in KINDS:
        for behavior in BEHAVIORS:
            case_id = f'{HERE.name}__{kind}_{behavior}'
            suffix = f'{kind}/{behavior}'
            source_attempt, source_asset = source_fixture(kind, behavior)
            config = json.loads((source_attempt / 'config.json').read_text())
            config['electric_asset_source_root'] = None
            config['selected_for_delivery'] = False
            review = config['electric_asset_review']
            assert review['source_kind'] == 'synthetic_test_only'
            template = templates['controlled_1' if behavior == 'walk_cycle'
                                 else 'controlled_2']
            proposal = json.loads(json.dumps(template))
            proposal.update(case_id=case_id,
                            rationale='Synthetic electric software compatibility only; not selected for delivery')
            proposal['variable_assignments']['requested_sidewalk_behavior']['value'] = behavior
            proposals['cases'].append(proposal)
            construction = json.loads((HERE / 'conditional-electric-scaffolds' /
                                       suffix / 'construction.json').read_text())
            config['case']['recording_description'] = construction['recording_description']
            construction['files'] = [row if row['path'] != 'config.json' else
                                     {**row, 'content': json.dumps(config, indent=2) + '\n'}
                                     for row in construction['files']]
            contract = json.loads((HERE / 'draft-mounted-sidewalk' / behavior /
                                   'measurement-contract.json').read_text())
            contract['case_id'] = case_id
            construction['files'] = [row if row['path'] != 'measurement-contract.json' else
                                     {**row, 'content': json.dumps(contract, indent=2) + '\n'}
                                     for row in construction['files']]
            construction_path = PACKAGE / 'synthetic' / suffix / 'construction.json'
            contract_path = PACKAGE / 'synthetic' / suffix / 'measurement-contract.json'
            write(construction_path, construction)
            write(contract_path, contract)
            source_folder = PACKAGE / 'synthetic-fixtures' / suffix
            source_folder.mkdir(parents=True)
            sources = []
            for path in source_attempt.rglob('*'):
                if not path.is_file() or path.name in ('config.json', 'measurement-contract.json'):
                    continue
                relative = path.relative_to(source_attempt)
                target = source_folder / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
                sources.append({'path': relative.as_posix(),
                                'source': target.relative_to(MINI).as_posix(),
                                'sha256': sha(target)})
            generator = HERE / ('diagnostic-generator-' + behavior + '.json')
            target_generator = PACKAGE / 'synthetic-generators' / (behavior + '.json')
            target_generator.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(generator, target_generator)
            recipe_path = PACKAGE / 'synthetic' / suffix / 'fixture-recipe.json'
            write(recipe_path, {'format': 'worker-fixture-recipe',
                                'sources': sorted(sources, key=lambda row: row['path']),
                                'generator': {'source': target_generator.relative_to(MINI).as_posix(),
                                              'sha256': sha(target_generator)}})
            entries.append({'case_id': case_id, 'kind': 'delivery',
                            'construction': construction_path.relative_to(PACKAGE).as_posix(),
                            'construction_sha256': sha(construction_path),
                            'measurement_contract': contract_path.relative_to(PACKAGE).as_posix(),
                            'fixture_recipe': recipe_path.relative_to(MINI).as_posix(),
                            'measurement_procedure': {'entrypoint': 'electric_finalize.py'},
                            'selected_for_delivery': False,
                            'diagnostic_fixture': True,
                            'source_kind': 'synthetic_test_only',
                            'synthetic_asset_source_sha256': sha(source_asset)})
    write(PACKAGE / 'proposals/cases.json', proposals)
    manifest = {'format': 'worker-execution-manifest',
                'assignment_id': HERE.name,
                'runtime_manifest_sha256': json.loads((ROOT / 'batch.json').read_text())
                                           ['runtime']['source_manifest_sha256'],
                'status': 'synthetic_diagnostic_unselected',
                'selected_for_delivery': False, 'physical_acceptance_claimed': False,
                'cases': entries}
    write(PACKAGE / 'manifest.json', manifest)
    return {'manifest': str(PACKAGE / 'manifest.json'),
            'manifest_sha256': sha(PACKAGE / 'manifest.json'),
            'case_count': len(entries), 'selected_for_delivery': False,
            'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(build(), sort_keys=True))
