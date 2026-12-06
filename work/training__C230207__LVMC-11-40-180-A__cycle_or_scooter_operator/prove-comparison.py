"""Synthetic source fixtures exercise comparison invariants and rejections."""
import importlib.util
import hashlib
import json
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reject(audit, walk, ride, expected):
    try:
        audit(walk, ride)
    except ValueError as exc:
        if expected not in str(exc):
            raise
        return str(exc)
    raise AssertionError('invalid comparison source accepted')


def main():
    source = load('source_fixtures', 'prove-measure.py')
    module = load('comparison_audit', 'comparison-audit.py')
    audit = module.audit
    walk = source.fixture('comparison_walk', 'dismounted', behavior='walk_cycle')
    ride = source.fixture('comparison_ride', 'mounted', behavior='mounted_sidewalk')
    for paths, stem in ((walk, 'walk_cycle'), (ride, 'mounted_sidewalk')):
        construction_bytes = (HERE / 'draft-mounted-sidewalk' / stem /
                              'primary/construction.json').read_bytes()
        construction = json.loads(construction_bytes)
        config = next(json.loads(row['content']) for row in construction['files']
                      if row['path'] == 'config.json')
        (paths[0].parent / 'config.json').write_text(json.dumps(config) + '\n')
        (paths[0].parent / 'construction.json').write_bytes(construction_bytes)
        seal = {'format': 'worker-sealed-capture', 'provenance_kind': 'native',
                'diagnostic_fixture': False,
                'native_revision': {'construction_sha256': hashlib.sha256(
                    construction_bytes).hexdigest()}}
        (paths[0].parent / 'capture-seal.json').write_text(json.dumps(seal) + '\n')
        context = json.loads(paths[1].read_text())
        context.update(sign_orientation='positive_s', sign_x_m=-55)
        paths[1].write_text(json.dumps(context) + '\n')
    passed = audit(walk, ride)
    assert passed['passed'] and not passed['physical_acceptance_claimed']
    original_measure = module.measure
    saved_pose = walk[0].read_bytes()
    def change_source_after_measure(*sources):
        measured = original_measure(*sources)
        if Path(sources[0]) == walk[0]:
            rows = [json.loads(line) for line in saved_pose.splitlines()]
            rows[40]['rider_xy_m'][0] += .01
            walk[0].write_text('\n'.join(json.dumps(row) for row in rows) + '\n')
        return measured
    try:
        with mock.patch.object(module, 'measure', side_effect=change_source_after_measure):
            changed_during_measurement = reject(
                audit, walk, ride, 'comparison saved source changed during measurement')
    finally:
        walk[0].write_bytes(saved_pose)
    displaced_rows = [json.loads(line) for line in ride[0].read_text().splitlines()]
    for row in displaced_rows:
        row['rider_xy_m'][0] += 2.0
        row['operator_xy_m'][0] += 2.0
    displaced_pose = ride[0].parent / 'displaced-original-path.jsonl'
    displaced_pose.write_text('\n'.join(json.dumps(row) for row in displaced_rows) + '\n')
    displaced_start = reject(audit, walk, (displaced_pose, ride[1], ride[2]),
                             'comparison original bicycle start geometry differs')
    changed_approach_rows = [json.loads(line) for line in ride[0].read_text().splitlines()]
    changed_approach_rows[40]['rider_xy_m'][0] += 1.0
    changed_approach_rows[40]['operator_xy_m'][0] += 1.0
    changed_approach = ride[0].parent / 'changed-shared-approach.jsonl'
    changed_approach.write_text('\n'.join(json.dumps(row) for row in changed_approach_rows) + '\n')
    changed_shared_approach = reject(
        audit, walk, (changed_approach, ride[1], ride[2]),
        'comparison original shared approach differs')
    footprint_rows = [json.loads(line) for line in ride[0].read_text().splitlines()]
    footprint_rows[150]['rider_bbox_extent_xyz_m'][1] += .2
    changed_footprint = ride[0].parent / 'changed-footprint.jsonl'
    changed_footprint.write_text('\n'.join(json.dumps(row) for row in footprint_rows) + '\n')
    changed_footprint_source = reject(
        audit, walk, (changed_footprint, ride[1], ride[2]),
        'comparison original bicycle footprint source differs')
    heading_rows = [json.loads(line) for line in ride[0].read_text().splitlines()]
    heading_rows[40]['rider_yaw_deg'] = 20
    changed_heading = ride[0].parent / 'changed-heading.jsonl'
    changed_heading.write_text('\n'.join(json.dumps(row) for row in heading_rows) + '\n')
    changed_shared_heading = reject(
        audit, walk, (changed_heading, ride[1], ride[2]),
        'comparison original shared approach heading differs')
    ride_rows = ride[0].read_text().splitlines()
    altered = json.loads(ride_rows[100])
    altered['mounted_posture'] = 'unverified'
    ride_rows[100] = json.dumps(altered)
    uncertain_pose = ride[0].parent / 'unverified-posture.jsonl'
    uncertain_pose.write_text('\n'.join(ride_rows) + '\n')
    unverified_posture = reject(audit, walk, (uncertain_pose, ride[1], ride[2]),
                               'comparison observed posture contrast differs')
    policy = module.audit_pair_policy(walk[0].parent, ride[0].parent)
    assert policy['fixed_capture_policy_checked'] and not policy['physical_acceptance_claimed']
    assert policy['fixed_selected_candidate_id'] == 'primary'
    seal_path = walk[0].parent / 'capture-seal.json'
    saved_seal = seal_path.read_bytes()
    seal = json.loads(saved_seal)
    seal['native_revision']['construction_sha256'] = '0' * 64
    seal_path.write_text(json.dumps(seal) + '\n')
    changed_capture_seal = reject(module.audit_pair_policy, walk[0].parent,
                                  ride[0].parent, 'captured construction seal differs')
    seal_path.write_bytes(saved_seal)
    construction_path = walk[0].parent / 'construction.json'
    saved_construction = construction_path.read_bytes()
    changed_construction = saved_construction + b' '
    construction_path.write_bytes(changed_construction)
    seal['native_revision']['construction_sha256'] = hashlib.sha256(
        changed_construction).hexdigest()
    seal_path.write_text(json.dumps(seal) + '\n')
    changed_sealed_construction = reject(
        module.audit_pair_policy, walk[0].parent, ride[0].parent,
        'captured construction differs from selected candidate')
    construction_path.write_bytes(saved_construction)
    seal_path.write_bytes(saved_seal)
    manifest = json.loads((HERE / 'execution-manifest.json').read_text())
    selected_candidate_checks = 0
    for case in manifest['cases']:
        choices = [dict(id='primary', construction=case['construction'],
                        construction_sha256=case['construction_sha256']),
                   *case['candidates']]
        for choice in choices:
            construction = json.loads((HERE / choice['construction']).read_text())
            config = next(json.loads(row['content']) for row in construction['files']
                          if row['path'] == 'config.json')
            assert module.selected_candidate(config) == (
                choice['id'], choice['construction_sha256'])
            selected_candidate_checks += 1
    assert selected_candidate_checks == 8
    ride_config_path = ride[0].parent / 'config.json'
    primary_config = ride_config_path.read_text()
    forged_config = json.loads(primary_config)
    forged_config['candidate_id'] = 'fallback1'
    ride_config_path.write_text(json.dumps(forged_config) + '\n')
    forged_candidate = reject(module.audit_pair_policy, walk[0].parent,
                              ride[0].parent, 'saved config differs from selected candidate')
    fallback = json.loads((HERE / 'draft-mounted-sidewalk/mounted_sidewalk/'
                           'fallback2/construction.json').read_text())
    fallback_config = next(json.loads(row['content']) for row in fallback['files']
                           if row['path'] == 'config.json')
    ride_config_path.write_text(json.dumps(fallback_config) + '\n')
    mixed_candidate = reject(module.audit_pair_policy, walk[0].parent,
                             ride[0].parent, 'fixed selected candidate differs')
    ride_config_path.write_text(primary_config)
    outside = ride[0].parent / 'outside-comparison-source'
    outside.mkdir(exist_ok=True)
    local_source_rejections = {}
    for name in ('config.json', 'restriction-context.json',
                 'bicycle-poses.jsonl', 'video_frames.jsonl'):
        original = walk[0].parent / name
        external = outside / name
        external.write_bytes(original.read_bytes())
        original.unlink()
        original.symlink_to(external)
        try:
            local_source_rejections[name] = reject(
                module.audit_pair_policy, walk[0].parent, ride[0].parent,
                'comparison attempt-local source missing: ' + name)
        finally:
            original.unlink()
            original.write_bytes(external.read_bytes())
    walk_road, ride_road = (walk[0].parent / 'road.xodr', ride[0].parent / 'road.xodr')
    walk_road.write_text('<OpenDRIVE name="walk"/>\n')
    ride_road.write_text('<OpenDRIVE name="ride"/>\n')
    external_road = outside / 'road.xodr'
    external_road.write_bytes(walk_road.read_bytes())
    walk_road.unlink()
    walk_road.symlink_to(external_road)
    try:
        local_source_rejections['road.xodr'] = reject(
            module.audit_pair_policy, walk[0].parent, ride[0].parent,
            'comparison attempt-local source missing: road.xodr')
    finally:
        walk_road.unlink()
        walk_road.write_bytes(external_road.read_bytes())
    changed_road = reject(module.audit_pair_policy, walk[0].parent, ride[0].parent,
                          'fixed saved road differs')
    ride_road.unlink()
    missing_paired_road = reject(module.audit_pair_policy, walk[0].parent, ride[0].parent,
                                 'paired saved road source missing')
    walk_road.unlink()
    ride_config_path = ride[0].parent / 'config.json'
    ride_config = json.loads(ride_config_path.read_text())
    ride_config['duration_s'] = 31
    ride_config_path.write_text(json.dumps(ride_config) + '\n')
    changed_duration = reject(module.audit_pair_policy, walk[0].parent,
                              ride[0].parent, 'full camera and duration plan differs')
    ride_config['duration_s'] = 30
    ride_config_path.write_text(json.dumps(ride_config) + '\n')
    ride_context = json.loads(ride[1].read_text())
    ride_context['native_sign_survey']['id'] = '101'
    ride[1].write_text(json.dumps(ride_context) + '\n')
    changed_native_sign = reject(module.audit_pair_policy, walk[0].parent,
                                 ride[0].parent, 'fixed Native survey differs')
    ride_context['native_sign_survey']['id'] = '100'
    ride[1].write_text(json.dumps(ride_context) + '\n')
    missing_original_delivery = reject(module.audit_reviewed, walk[0].parent,
                                       ride[0].parent, 'Missing delivery source')
    saved_pose = walk[0].read_bytes()
    def change_source_during_delivery(root, case):
        if case.endswith('__controlled_1'):
            rows = [json.loads(line) for line in saved_pose.splitlines()]
            rows[40]['rider_xy_m'][0] += .01
            walk[0].write_text('\n'.join(json.dumps(row) for row in rows) + '\n')
        return {'passed': True, 'native_executed': True}
    try:
        with mock.patch.object(module, 'delivery_audit',
                               side_effect=change_source_during_delivery):
            changed_during_delivery = reject(
                module.audit_reviewed, walk[0].parent, ride[0].parent,
                'comparison saved source changed during delivery review')
    finally:
        walk[0].write_bytes(saved_pose)
    context = json.loads(ride[1].read_text())
    context['sign_id'] = '101'
    bad_context = ride[1].parent / 'wrong-sign-context.json'
    bad_context.write_text(json.dumps(context) + '\n')
    wrong_sign = reject(audit, walk, (ride[0], bad_context, ride[2]),
                        'comparison fixed source condition differs')
    context = json.loads(walk[1].read_text())
    context['controlled_behavior'] = 'mounted_sidewalk'
    bad_context = walk[1].parent / 'wrong-behavior-context.json'
    bad_context.write_text(json.dumps(context) + '\n')
    wrong_behavior = reject(audit, (walk[0], bad_context, walk[2]), ride,
                            'comparison deliberate behavior source missing')
    rows = walk[0].read_text().splitlines()
    rows[0] = json.dumps({key: value for key, value in json.loads(rows[0]).items()
                          if key != 'operator_xy_m'})
    bad_pose = walk[0].parent / 'missing-operator-pose.jsonl'
    bad_pose.write_text('\n'.join(rows) + '\n')
    missing_operator = reject(audit, (bad_pose, walk[1], walk[2]), ride,
                              'dismounted operator pose source missing')
    return {'passed': True, 'fixture_kind': 'synthetic_native_sample',
            'source_pre_audit': passed, 'negative_wrong_sign': wrong_sign,
            'negative_changed_during_measurement': changed_during_measurement,
            'negative_changed_during_delivery_review': changed_during_delivery,
            'negative_unverified_posture': unverified_posture,
            'negative_displaced_original_start': displaced_start,
            'negative_changed_shared_approach': changed_shared_approach,
            'negative_changed_footprint': changed_footprint_source,
            'negative_changed_shared_heading': changed_shared_heading,
            'negative_wrong_behavior': wrong_behavior,
            'negative_missing_operator': missing_operator,
            'pair_policy': policy,
            'selected_candidate_checks': selected_candidate_checks,
            'negative_forged_candidate': forged_candidate,
            'negative_mixed_candidate': mixed_candidate,
            'negative_changed_capture_seal': changed_capture_seal,
            'negative_changed_sealed_construction': changed_sealed_construction,
            'negative_nonlocal_attempt_sources': local_source_rejections,
            'negative_changed_duration': changed_duration,
            'negative_changed_native_sign': changed_native_sign,
            'negative_changed_saved_road': changed_road,
            'negative_missing_paired_road': missing_paired_road,
            'negative_missing_original_delivery': missing_original_delivery}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
