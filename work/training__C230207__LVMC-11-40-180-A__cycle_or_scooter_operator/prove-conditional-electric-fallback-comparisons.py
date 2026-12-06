"""Synthetic walking/riding comparison checks for electric fallbacks.

These are source and policy audits. They do not establish original electric
identity, observed Native movement, sign pixels or physical law compliance.
"""
import hashlib
import importlib.util
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
MANIFEST = HERE / 'conditional-electric-scaffolds/manifest.json'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def configured_attempt(fixture, case, candidate):
    case_id = case['case_id']
    kind = 'electric_bicycle' if '__electric_bicycle_' in case_id else 'electric_scooter'
    behavior = 'walk_cycle' if case_id.endswith('_walk_cycle') else 'mounted_sidewalk'
    construction_path = MANIFEST.parent / candidate['construction']
    if sha(construction_path) != candidate['construction_sha256']:
        raise ValueError('Conditional construction changed')
    construction = json.loads(construction_path.read_text())
    config = json.loads(next(row['content'] for row in construction['files']
                             if row['path'] == 'config.json'))
    if (config.get('case_id') != case_id or
            config.get('candidate_id') != candidate['id'] or
            config.get('selected_for_delivery') is not False or
            config.get('electric_asset_review') is not None or
            any(config.get(key) != value for key, value in
                candidate['changed_knobs'].items())):
        raise ValueError('Conditional candidate differs from its source-gated plan')
    attempt, _ = fixture(kind, behavior)
    fixture_config = json.loads((attempt / 'config.json').read_text())
    config['electric_asset_review'] = fixture_config['electric_asset_review']
    config['electric_asset_source_root'] = fixture_config['electric_asset_source_root']
    (attempt / 'config.json').write_text(json.dumps(config, indent=2) + '\n')
    return attempt, config


def expect_rejection(audit, walk, ride, kind, expected):
    try:
        audit(walk, ride, kind)
    except ValueError as error:
        if expected not in str(error):
            raise
    else:
        raise ValueError('Changed fixed comparison condition accepted: ' + expected)


def main():
    manifest = json.loads(MANIFEST.read_text())
    if manifest.get('selected_for_delivery') is not False or len(manifest['cases']) != 4:
        raise ValueError('Four unselected electric cases required')
    by_suffix = {row['case_id'].rsplit('__', 1)[-1]: row for row in manifest['cases']}
    fixture = load('electric_fixture', 'prove-electric-finalize.py').fixture
    audit = load('electric_comparison', 'electric-comparison-audit.py').audit
    proofs = []
    for kind in ('electric_bicycle', 'electric_scooter'):
        walk_case = by_suffix[kind + '_walk_cycle']
        ride_case = by_suffix[kind + '_mounted_sidewalk']
        for index, candidate_id in enumerate(('fallback1', 'fallback2', 'fallback3')):
            walk_candidate = walk_case['candidates'][index]
            ride_candidate = ride_case['candidates'][index]
            if (walk_candidate['id'] != candidate_id or
                    ride_candidate['id'] != candidate_id or
                    walk_candidate['changed_knobs'] != ride_candidate['changed_knobs']):
                raise ValueError('Walking/riding fallback plans differ')
            walk, walk_config = configured_attempt(fixture, walk_case, walk_candidate)
            ride, ride_config = configured_attempt(fixture, ride_case, ride_candidate)
            comparison = audit(walk, ride, kind)
            if (comparison.get('passed') is not True or
                    comparison.get('physical_acceptance_claimed') is not False or
                    comparison.get('machine_class') != kind):
                raise ValueError('Synthetic comparison receipt incomplete')
            poses_path = ride / 'bicycle-poses.jsonl'
            pose_lines = poses_path.read_text().splitlines()
            original_lines = list(pose_lines)
            first = json.loads(pose_lines[0])
            first['operator_xy_m'][0] += 0.4
            pose_lines[0] = json.dumps(first)
            poses_path.write_text('\n'.join(pose_lines) + '\n')
            try:
                expect_rejection(audit, walk, ride, kind,
                                 'original operator start station differs')
            finally:
                poses_path.write_text('\n'.join(original_lines) + '\n')
            pose_lines = list(original_lines)
            middle = json.loads(pose_lines[40])
            middle['operator_xy_m'][0] += 0.4
            pose_lines[40] = json.dumps(middle)
            poses_path.write_text('\n'.join(pose_lines) + '\n')
            try:
                expect_rejection(audit, walk, ride, kind,
                                 'original operator shared approach differs')
            finally:
                pose_lines = original_lines
                poses_path.write_text('\n'.join(original_lines) + '\n')
            pose_lines = list(original_lines)
            middle = json.loads(pose_lines[40])
            middle['operator_xy_m'][1] += 0.4
            pose_lines[40] = json.dumps(middle)
            poses_path.write_text('\n'.join(pose_lines) + '\n')
            try:
                expect_rejection(audit, walk, ride, kind,
                                 'original walking lateral offset drifts')
            finally:
                poses_path.write_text('\n'.join(original_lines) + '\n')
            ride_config['requested_speed_mps'] = walk_config['requested_speed_mps'] + 0.1
            (ride / 'config.json').write_text(json.dumps(ride_config, indent=2) + '\n')
            expect_rejection(audit, walk, ride, kind,
                             'Saved electric candidate profile differs')
            ride_config['requested_speed_mps'] = walk_config['requested_speed_mps']
            ride_config['cycle_start_x_m'] = walk_config['cycle_start_x_m'] + 1
            (ride / 'config.json').write_text(json.dumps(ride_config, indent=2) + '\n')
            expect_rejection(audit, walk, ride, kind,
                             'Saved electric candidate profile differs')
            proofs.append({'machine_class': kind, 'candidate_id': candidate_id,
                           'walk_case_id': walk_case['case_id'],
                           'ride_case_id': ride_case['case_id'],
                           'walk_construction_sha256': walk_candidate['construction_sha256'],
                           'ride_construction_sha256': ride_candidate['construction_sha256'],
                           'fixed_requested_speed_mps': walk_config['requested_speed_mps'],
                           'fixed_cycle_start_x_m': walk_config['cycle_start_x_m'],
                           'comparison_passed': True,
                           'changed_speed_rejected': True,
                           'changed_start_rejected': True,
                           'changed_operator_start_rejected': True,
                           'changed_operator_approach_rejected': True,
                           'changed_walking_lateral_offset_rejected': True,
                           'selected_for_delivery': False,
                           'physical_acceptance_claimed': False})
    receipt = {'format': 'c230207-conditional-electric-fallback-comparisons-cpu-v1',
               'pair_count': len(proofs), 'fixture_kind': 'synthetic_cpu_diagnostic',
               'selected_for_delivery': False, 'physical_acceptance_claimed': False,
               'proofs': proofs}
    (HERE / 'conditional-electric-fallback-comparison-proof.json').write_text(
        json.dumps(receipt, indent=2) + '\n')
    return {'passed': True, 'pair_count': len(proofs),
            'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
