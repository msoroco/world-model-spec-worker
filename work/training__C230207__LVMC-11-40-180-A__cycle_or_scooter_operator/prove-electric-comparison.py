"""Exercise both exact electric source comparisons on synthetic saved sources."""
import importlib.util
import json
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    fixture = load('electric_fixture_proof', 'prove-electric-finalize.py').fixture
    module = load('electric_comparison_audit', 'electric-comparison-audit.py')
    audit = module.audit
    reports = []
    for kind in ('electric_bicycle', 'electric_scooter'):
        walk, _ = fixture(kind, 'walk_cycle')
        ride, _ = fixture(kind, 'mounted_sidewalk')
        result = audit(walk, ride, kind)
        assert result['passed'] and not result['physical_acceptance_claimed']
        assert result['machine_class'] == kind
        reports.append(result['comparison_id'])
    walk, _ = fixture('electric_bicycle', 'walk_cycle')
    ride, _ = fixture('electric_bicycle', 'mounted_sidewalk')
    mixed_path = ride / 'config.json'
    mixed = json.loads(mixed_path.read_text())
    mixed.update(candidate_id='fallback1', requested_speed_mps=1.8)
    mixed_path.write_text(json.dumps(mixed, indent=2) + '\n')
    try:
        audit(walk, ride, 'electric_bicycle')
    except ValueError as error:
        assert 'fixed candidate source differs' in str(error), str(error)
    else:
        raise AssertionError('Mixed primary and fallback electric sources accepted')
    walk, _ = fixture('electric_bicycle', 'walk_cycle')
    ride, _ = fixture('electric_scooter', 'mounted_sidewalk')
    try:
        audit(walk, ride, 'electric_bicycle')
    except ValueError as error:
        assert 'class source differs' in str(error), str(error)
    else:
        raise AssertionError('Cross-class comparison accepted')
    walk, _ = fixture('electric_bicycle', 'walk_cycle')
    ride, _ = fixture('electric_bicycle', 'mounted_sidewalk')
    context_path = ride / 'restriction-context.json'
    context = json.loads(context_path.read_text())
    context['sign_text'] = 'CHANGED SIGN'
    context_path.write_text(json.dumps(context) + '\n')
    try:
        audit(walk, ride, 'electric_bicycle')
    except ValueError as error:
        assert 'fixed source condition differs' in str(error), str(error)
    else:
        raise AssertionError('Changed fixed sign accepted')
    walk, _ = fixture('electric_bicycle', 'walk_cycle')
    ride, _ = fixture('electric_bicycle', 'mounted_sidewalk')
    (walk / 'road.xodr').write_text('<OpenDRIVE name="walk"/>\n')
    (ride / 'road.xodr').write_text('<OpenDRIVE name="ride"/>\n')
    try:
        audit(walk, ride, 'electric_bicycle')
    except ValueError as error:
        assert 'fixed saved road differs' in str(error), str(error)
    else:
        raise AssertionError('Changed fixed saved road accepted')
    (ride / 'road.xodr').unlink()
    try:
        audit(walk, ride, 'electric_bicycle')
    except ValueError as error:
        assert 'saved road source missing' in str(error), str(error)
    else:
        raise AssertionError('Missing paired saved road accepted')
    walk, _ = fixture('electric_bicycle', 'walk_cycle')
    ride, _ = fixture('electric_bicycle', 'mounted_sidewalk')
    config_path = ride / 'config.json'
    config = json.loads(config_path.read_text())
    config['cameras'][0]['width'] = 64
    config_path.write_text(json.dumps(config) + '\n')
    try:
        audit(walk, ride, 'electric_bicycle')
    except ValueError as error:
        assert 'exact authored capture plan differs' in str(error), str(error)
    else:
        raise AssertionError('Changed fixed camera policy accepted')
    walk, _ = fixture('electric_bicycle', 'walk_cycle')
    ride, _ = fixture('electric_bicycle', 'mounted_sidewalk')
    for attempt in (walk, ride):
        config_path = attempt / 'config.json'
        config = json.loads(config_path.read_text())
        config['law_id'] = 'CHANGED-LAW'
        config_path.write_text(json.dumps(config) + '\n')
    try:
        audit(walk, ride, 'electric_bicycle')
    except ValueError as error:
        assert 'exact authored case scope differs' in str(error), str(error)
    else:
        raise AssertionError('Matched wrong assignment scope accepted')
    walk, _ = fixture('electric_bicycle', 'walk_cycle')
    ride, _ = fixture('electric_bicycle', 'mounted_sidewalk')
    for attempt in (walk, ride):
        config_path = attempt / 'config.json'
        config = json.loads(config_path.read_text())
        config['cameras'][0]['width'] = 64
        config_path.write_text(json.dumps(config) + '\n')
    try:
        audit(walk, ride, 'electric_bicycle')
    except ValueError as error:
        assert 'exact authored capture plan differs' in str(error), str(error)
    else:
        raise AssertionError('Matched wrong camera plan accepted')
    walk, source = fixture('electric_scooter', 'walk_cycle')
    ride, _ = fixture('electric_scooter', 'mounted_sidewalk')
    source.write_text('Changed comparison asset fixture.\n')
    try:
        audit(walk, ride, 'electric_scooter')
    except ValueError as error:
        assert 'asset source changed' in str(error), str(error)
    else:
        raise AssertionError('Stale comparison asset source accepted')
    walk, _ = fixture('electric_bicycle', 'walk_cycle')
    ride, _ = fixture('electric_bicycle', 'mounted_sidewalk')
    ordinary = module.ordinary_pre_audit
    def change_after_comparison_read():
        preaudit = ordinary()
        def changed(walk_sources, ride_sources):
            report = preaudit(walk_sources, ride_sources)
            config_path = ride / 'config.json'
            config = json.loads(config_path.read_text())
            config['duration_s'] = 31
            config_path.write_text(json.dumps(config) + '\n')
            return report
        return changed
    with mock.patch.object(module, 'ordinary_pre_audit',
                           side_effect=change_after_comparison_read):
        try:
            audit(walk, ride, 'electric_bicycle')
        except ValueError as error:
            assert 'saved source changed during audit' in str(error), str(error)
        else:
            raise AssertionError('Electric comparison accepted changed saved config')
    return {'passed': True, 'fixture_kind': 'synthetic_native_sample',
            'comparison_ids': reports, 'negative_cross_class': True,
            'negative_changed_fixed_sign': True,
            'negative_changed_saved_road': True,
            'negative_missing_paired_road': True,
            'negative_changed_camera_policy': True,
            'negative_matched_wrong_scope': True,
            'negative_matched_wrong_camera_plan': True,
            'negative_stale_asset_source': True,
            'negative_mixed_candidate_source': True,
            'negative_source_changed_after_comparison_read': True,
            'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
