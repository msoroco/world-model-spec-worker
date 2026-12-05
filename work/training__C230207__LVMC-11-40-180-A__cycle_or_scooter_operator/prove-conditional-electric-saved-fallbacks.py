"""Saved-only CPU diagnostics for twelve unselected electric fallbacks.

The source data and review bytes are synthetic. No Native device identity,
physical sidewalk behavior, sign pixels or legal outcome is established.
"""
import hashlib
import importlib.util
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
MANIFEST = HERE / 'conditional-electric-scaffolds/manifest.json'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fixture_module():
    spec = importlib.util.spec_from_file_location(
        'electric_saved_fixture', HERE / 'prove-electric-finalize.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    module = fixture_module()
    manifest = json.loads(MANIFEST.read_text())
    if manifest.get('selected_for_delivery') is not False or len(manifest['cases']) != 4:
        raise ValueError('Four unselected electric cases required')
    proofs = []
    for case in manifest['cases']:
        case_id = case['case_id']
        kind = 'electric_bicycle' if '__electric_bicycle_' in case_id else 'electric_scooter'
        behavior = 'walk_cycle' if case_id.endswith('_walk_cycle') else 'mounted_sidewalk'
        if [row['id'] for row in case['candidates']] != [
                'fallback1', 'fallback2', 'fallback3']:
            raise ValueError('Three exact fallbacks required')
        for candidate in case['candidates']:
            candidate_id = candidate['id']
            construction_path = MANIFEST.parent / candidate['construction']
            if sha(construction_path) != candidate['construction_sha256']:
                raise ValueError('Fallback construction changed')
            construction = json.loads(construction_path.read_text())
            config = json.loads(next(row['content'] for row in construction['files']
                                     if row['path'] == 'config.json'))
            if (config.get('case_id') != case_id or
                    config.get('candidate_id') != candidate_id or
                    config.get('selected_for_delivery') is not False or
                    config.get('electric_asset_review') is not None):
                raise ValueError('Fallback config lost its unselected source gate')
            if any(config.get(key) != value for key, value in
                   candidate['changed_knobs'].items()):
                raise ValueError('Fallback behavior differs from its candidate plan')
            attempt, _ = module.fixture(kind, behavior)
            fixture_config = json.loads((attempt / 'config.json').read_text())
            config['electric_asset_review'] = fixture_config['electric_asset_review']
            config['electric_asset_source_root'] = fixture_config['electric_asset_source_root']
            (attempt / 'config.json').write_text(json.dumps(config, indent=2) + '\n')
            report = module.finalize(attempt, attempt / 'electric-analysis-report.json')
            result = json.loads((attempt / 'result.json').read_text())
            if (report['case_id'] != case_id or
                    report['physical_acceptance_claimed'] is not False or
                    result.get('diagnostic_fixture') is not True or
                    result['target_checks'][0]['physical_cause_confirmed'] is not False):
                raise ValueError('Synthetic saved receipt changed its claims')
            report_sha = sha(attempt / 'electric-analysis-report.json')
            result_sha = sha(attempt / 'result.json')
            (attempt / 'restriction-context.json').unlink()
            try:
                module.finalize(attempt, attempt / 'electric-analysis-report.json')
            except ValueError as error:
                if 'Missing required source: restriction-context.json' not in str(error):
                    raise
                negative = str(error)
            else:
                raise ValueError('Missing original restriction context accepted')
            proofs.append({'case_id': case_id, 'candidate_id': candidate_id,
                           'construction_sha256': candidate['construction_sha256'],
                           'saved_report_sha256': report_sha,
                           'saved_result_sha256': result_sha,
                           'missing_context_rejected': True,
                           'negative_error': negative,
                           'fixture_kind': 'synthetic_cpu_diagnostic',
                           'selected_for_delivery': False,
                           'physical_acceptance_claimed': False})
    receipt = {'format': 'c230207-conditional-electric-saved-fallback-cpu-v1',
               'case_count': 4, 'candidate_count': len(proofs),
               'fixture_kind': 'synthetic_cpu_diagnostic',
               'selected_for_delivery': False, 'physical_acceptance_claimed': False,
               'proofs': proofs}
    (HERE / 'conditional-electric-saved-fallback-proof.json').write_text(
        json.dumps(receipt, indent=2) + '\n')
    return {'passed': True, 'candidate_count': len(proofs),
            'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
