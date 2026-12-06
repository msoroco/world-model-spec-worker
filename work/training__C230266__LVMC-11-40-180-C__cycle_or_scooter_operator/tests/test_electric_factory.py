"""Conditional construction preserves both device-class comparison designs."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE))
import electric_case_factory as factory
from electric_case_factory import build, write_inline_bundles
from electric_original_comparison_audit import PAIRS, compare


class ConditionalFactoryChecks(unittest.TestCase):
    def test_cli_rejects_result_outside_scratch_before_build(self):
        output = PACKAGE / 'forbidden-conditional-result.json'
        args = ['electric_case_factory.py', '--inventory', 'unused-inventory.json',
                '--output', str(output)]
        with mock.patch.object(sys, 'argv', args), \
                mock.patch.object(factory, 'build') as build_mock:
            with self.assertRaisesRegex(ValueError, 'output must be under .runtime-work'):
                factory.main()
        build_mock.assert_not_called()
        self.assertFalse(output.exists())

    def test_corrupt_bundle_write_removes_fresh_directory(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            folder = Path(folder)
            source = folder / 'source.txt'
            source.write_text('reviewed source\n')
            bundle_dir = folder / 'bundles'
            entry = {'case_id': PACKAGE.name + '__probe', 'config': {}}
            result = {'cases': [entry],
                      'source_snapshot': {str(source): factory.source_identity(source)}}
            original_write = Path.write_text
            corrupted = False
            def corrupt_first_construction(path, content, *write_args, **write_kwargs):
                nonlocal corrupted
                if path.parent == bundle_dir and not corrupted:
                    corrupted = True
                    content = 'corrupted construction\n'
                return original_write(path, content, *write_args, **write_kwargs)
            with mock.patch.object(factory, 'validate_result_configs'), \
                    mock.patch.object(factory, 'inline_bundle', return_value={'case_id': entry['case_id']}), \
                    mock.patch.object(Path, 'write_text', autospec=True,
                                      side_effect=corrupt_first_construction):
                with self.assertRaisesRegex(ValueError, 'bundle changed during publication'):
                    write_inline_bundles(result, bundle_dir)
            self.assertFalse(bundle_dir.exists())

    def test_late_bundle_change_removes_fresh_directory(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            folder = Path(folder)
            source = folder / 'source.txt'
            source.write_text('reviewed source\n')
            bundle_dir = folder / 'bundles'
            entry = {'case_id': PACKAGE.name + '__probe', 'config': {}}
            result = {'cases': [entry],
                      'source_snapshot': {str(source): factory.source_identity(source)}}
            original_write = Path.write_text
            def change_earlier_output_at_manifest(path, content, *write_args, **write_kwargs):
                written = original_write(path, content, *write_args, **write_kwargs)
                if path.name == 'conditional-manifest.json':
                    (bundle_dir / 'probe-construction.json').write_bytes(b'changed after write\n')
                return written
            with mock.patch.object(factory, 'validate_result_configs'), \
                    mock.patch.object(factory, 'inline_bundle', return_value={'case_id': entry['case_id']}), \
                    mock.patch.object(Path, 'write_text', autospec=True,
                                      side_effect=change_earlier_output_at_manifest):
                with self.assertRaisesRegex(ValueError, 'bundle changed before publication'):
                    write_inline_bundles(result, bundle_dir)
            self.assertFalse(bundle_dir.exists())

    def test_cli_bundle_failure_does_not_publish_result(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            folder = Path(folder)
            output = folder / 'conditional-result.json'
            args = ['electric_case_factory.py', '--inventory', str(folder / 'inventory.json'),
                    '--output', str(output), '--bundle-dir', str(folder / 'bundles')]
            with mock.patch.object(sys, 'argv', args), \
                    mock.patch.object(factory, 'build', return_value={'cases': []}), \
                    mock.patch.object(factory, 'write_inline_bundles',
                                      side_effect=ValueError('bundle source changed')):
                with self.assertRaisesRegex(ValueError, 'bundle source changed'):
                    factory.main()
            self.assertFalse(output.exists())

    def test_cli_publishes_result_after_bundle(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            folder = Path(folder)
            output = folder / 'conditional-result.json'
            manifest = folder / 'bundles' / 'conditional-manifest.json'
            source = folder / 'source.txt'
            source.write_text('reviewed source\n')
            args = ['electric_case_factory.py', '--inventory', str(folder / 'inventory.json'),
                    '--output', str(output), '--bundle-dir', str(folder / 'bundles')]
            def stage_bundle(_result, _directory):
                self.assertFalse(output.exists())
                return manifest
            with mock.patch.object(sys, 'argv', args), \
                    mock.patch.object(factory, 'build', return_value={'cases': [],
                                                                      'status': 'conditional_unselected',
                                                                      'source_snapshot': {
                                                                          str(source): factory.source_identity(source)}}), \
                    mock.patch.object(factory, 'write_inline_bundles',
                                      side_effect=stage_bundle):
                factory.main()
            self.assertEqual(json.loads(output.read_text())['status'],
                             'conditional_unselected')

    def test_cli_late_source_change_restores_result_and_bundle(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            folder = Path(folder)
            output = folder / 'conditional-result.json'
            output.write_text('prior result\n')
            source = folder / 'source.txt'
            source.write_text('reviewed source\n')
            bundle_dir = folder / 'bundles'
            manifest = bundle_dir / 'conditional-manifest.json'
            args = ['electric_case_factory.py', '--inventory', str(folder / 'inventory.json'),
                    '--output', str(output), '--bundle-dir', str(bundle_dir)]
            def stage_bundle(_result, _directory):
                bundle_dir.mkdir()
                manifest.write_text('conditional manifest\n')
                return manifest
            original_write = Path.write_text
            def change_source_after_result(path, content, *write_args, **write_kwargs):
                written = original_write(path, content, *write_args, **write_kwargs)
                if path == output:
                    source.write_bytes(b'changed source\n')
                return written
            result = {'cases': [], 'status': 'conditional_unselected',
                      'source_snapshot': {str(source): factory.source_identity(source)}}
            with mock.patch.object(sys, 'argv', args), \
                    mock.patch.object(factory, 'build', return_value=result), \
                    mock.patch.object(factory, 'write_inline_bundles',
                                      side_effect=stage_bundle), \
                    mock.patch.object(Path, 'write_text', autospec=True,
                                      side_effect=change_source_after_result):
                with self.assertRaisesRegex(ValueError, 'during result publication'):
                    factory.main()
            self.assertEqual(output.read_text(), 'prior result\n')
            self.assertFalse(bundle_dir.exists())

    def test_cli_corrupt_result_restores_prior_result_and_bundle(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            folder = Path(folder)
            output = folder / 'conditional-result.json'
            output.write_text('prior result\n')
            source = folder / 'source.txt'
            source.write_text('reviewed source\n')
            bundle_dir = folder / 'bundles'
            manifest = bundle_dir / 'conditional-manifest.json'
            args = ['electric_case_factory.py', '--inventory', str(folder / 'inventory.json'),
                    '--output', str(output), '--bundle-dir', str(bundle_dir)]
            def stage_bundle(_result, _directory):
                bundle_dir.mkdir()
                manifest.write_text('conditional manifest\n')
                return manifest
            original_write = Path.write_text
            def corrupt_result(path, content, *write_args, **write_kwargs):
                if path == output:
                    content = 'corrupted result\n'
                return original_write(path, content, *write_args, **write_kwargs)
            result = {'cases': [], 'status': 'conditional_unselected',
                      'source_snapshot': {str(source): factory.source_identity(source)}}
            with mock.patch.object(sys, 'argv', args), \
                    mock.patch.object(factory, 'build', return_value=result), \
                    mock.patch.object(factory, 'write_inline_bundles',
                                      side_effect=stage_bundle), \
                    mock.patch.object(Path, 'write_text', autospec=True,
                                      side_effect=corrupt_result):
                with self.assertRaisesRegex(ValueError, 'result changed during publication'):
                    factory.main()
            self.assertEqual(output.read_text(), 'prior result\n')
            self.assertFalse(bundle_dir.exists())

    def test_conditional_electric_semantic_proposals_cover_exact_cases(self):
        plan = json.loads((PACKAGE / 'electric-alternative-plan.json').read_text())
        proposals = json.loads((PACKAGE / 'proposals' / 'cases.json').read_text())
        rows = {row['case_id']: row for row in proposals['cases']}
        self.assertEqual(len(plan['cases']), 6)
        self.assertTrue(set(row['case_id'] for row in plan['cases']) <= set(rows))
        for planned in plan['cases']:
            row = rows[planned['case_id']]
            self.assertEqual(row['target_law_id'], planned['target_law_id'])
            self.assertEqual(row['variable_assignments']['device_class']['value'],
                             planned['device_class'])
            self.assertEqual(row['variable_assignments']['signal_request']['value'] is not None,
                             planned['requested_signal'])
            self.assertEqual(row['variable_assignments']['pause_request']['value'],
                             planned['requested_yield_pause'])
            self.assertTrue(row['source_asset_required'])
            self.assertFalse(row['selected_for_delivery'])
            self.assertEqual(len(row['recording_description']['channels']), 4)
            self.assertEqual({channel['sampling_rate_hz'] for channel in
                              row['recording_description']['channels']}, {20})
        for comparison in plan['comparisons']:
            first, second = (rows[case_id] for case_id in comparison['case_ids'])
            self.assertEqual(first['variable_assignments']['device_class'],
                             second['variable_assignments']['device_class'])
            self.assertIn(comparison['comparison_id'], first['comparison_ids'])
            self.assertIn(comparison['comparison_id'], second['comparison_ids'])
            changed = 'signal_request' if 'signal' in comparison['comparison_id'] else 'pause_request'
            held = 'pause_request' if changed == 'signal_request' else 'signal_request'
            self.assertNotEqual(first['variable_assignments'][changed],
                                second['variable_assignments'][changed])
            self.assertEqual(first['variable_assignments'][held],
                             second['variable_assignments'][held])

    def test_six_exact_cases_and_missing_class_rejection(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            folder = Path(folder)
            assets = []
            for device_class in ('electric_bicycle', 'electric_scooter'):
                source = folder / (device_class + '.uasset')
                law = folder / (device_class + '.txt')
                source.write_text('synthetic CPU asset receipt: ' + device_class)
                law.write_text('synthetic CPU class receipt')
                assets.append({'device_class': device_class,
                               'blueprint_id': 'vehicle.custom.' + device_class,
                               'native_asset_source': str(source),
                               'native_asset_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                               'legal_class_source': str(law),
                               'legal_class_sha256': hashlib.sha256(law.read_bytes()).hexdigest(),
                               **{prefix + '_source': str(law) for prefix in
                                   ('device_type', 'motor_power')},
                               **{prefix + '_sha256': hashlib.sha256(law.read_bytes()).hexdigest()
                                  for prefix in ('device_type', 'motor_power')},
                               'original_class_review_required': True})
            inventory = folder / 'inventory.json'
            inventory.write_text(json.dumps({'assets': assets}))
            result = build(inventory)
            self.assertFalse(result['delivery_ready'])
            self.assertEqual(len(result['cases']), 6)
            altered = copy.deepcopy(result)
            altered['cases'][0]['config']['rider_target_speed_mps'] = 1.5
            rejected_bundle = folder / 'tampered-bundles'
            with self.assertRaisesRegex(ValueError, 'candidate behavior differs'):
                write_inline_bundles(altered, rejected_bundle)
            self.assertFalse(rejected_bundle.exists())
            import electric_runner
            with mock.patch.object(electric_runner, 'check', wraps=electric_runner.check) as checked:
                build(inventory)
            self.assertEqual(checked.call_count, 24)
            original_fallbacks = factory.FALLBACKS
            invalid_fallback = (('fallback1', {'rider_target_speed_mps': 9.0},
                                 'invalid test fallback'), *original_fallbacks[1:])
            with mock.patch.object(factory, 'FALLBACKS', invalid_fallback):
                with self.assertRaisesRegex(ValueError,
                                            'Finite bounded rider_target_speed_mps required'):
                    build(inventory)
            same_bytes = folder / 'duplicate-electric-scooter.uasset'
            same_bytes.write_bytes((folder / 'electric_bicycle.uasset').read_bytes())
            duplicate = {**assets[1], 'native_asset_source': str(same_bytes),
                         'native_asset_sha256': hashlib.sha256(same_bytes.read_bytes()).hexdigest()}
            inventory.write_text(json.dumps({'assets': [assets[0], duplicate]}))
            with self.assertRaisesRegex(ValueError, 'Distinct original Native asset bytes'):
                build(inventory)
            inventory.write_text(json.dumps({'assets': assets}))
            original_check = electric_runner.check
            source = folder / 'electric_bicycle.uasset'
            original_source = source.read_bytes()
            calls = 0
            def change_asset_during_build(config):
                nonlocal calls
                original_check(config)
                calls += 1
                if calls == 24:
                    source.write_bytes(b'changed synthetic CPU asset receipt')
            try:
                with mock.patch.object(electric_runner, 'check',
                                       side_effect=change_asset_during_build):
                    with self.assertRaisesRegex(ValueError,
                                                'Electric construction source changed during build'):
                        build(inventory)
            finally:
                source.write_bytes(original_source)
            calls = 0
            def replace_asset_during_build(config):
                nonlocal calls
                original_check(config)
                calls += 1
                if calls == 24:
                    replacement = folder / 'identical-asset-replacement.uasset'
                    replacement.write_bytes(source.read_bytes())
                    replacement.replace(source)
            with mock.patch.object(electric_runner, 'check',
                                   side_effect=replace_asset_during_build):
                with self.assertRaisesRegex(ValueError,
                                            'Electric construction source changed during build'):
                    build(inventory)
            original_inventory = inventory.read_bytes()
            calls = 0
            def change_inventory_during_build(config):
                nonlocal calls
                original_check(config)
                calls += 1
                if calls == 24:
                    inventory.write_bytes(original_inventory + b' ')
            try:
                with mock.patch.object(electric_runner, 'check',
                                       side_effect=change_inventory_during_build):
                    with self.assertRaisesRegex(ValueError,
                                                'Electric construction source changed during build'):
                        build(inventory)
            finally:
                inventory.write_bytes(original_inventory)
            source.write_bytes(b'changed before bundle write')
            stale_bundle = folder / 'stale-inline-bundles'
            try:
                with self.assertRaisesRegex(ValueError, 'during bundle write'):
                    write_inline_bundles(result, stale_bundle)
                self.assertFalse(stale_bundle.exists())
            finally:
                source.write_bytes(original_source)
            original_inline_bundle = factory.inline_bundle
            calls = 0
            def change_asset_during_bundle(entry):
                nonlocal calls
                bundle = original_inline_bundle(entry)
                calls += 1
                if calls == 1:
                    source.write_bytes(b'changed during bundle write')
                return bundle
            changed_bundle = folder / 'changed-inline-bundles'
            try:
                with mock.patch.object(factory, 'inline_bundle',
                                       side_effect=change_asset_during_bundle):
                    with self.assertRaisesRegex(ValueError, 'during bundle write'):
                        write_inline_bundles(result, changed_bundle)
                self.assertFalse(changed_bundle.exists())
            finally:
                source.write_bytes(original_source)
            result = build(inventory)
            replacement = folder / 'identical-bundle-replacement.uasset'
            replacement.write_bytes(source.read_bytes())
            replacement.replace(source)
            same_byte_bundle = folder / 'same-byte-inline-bundles'
            with self.assertRaisesRegex(ValueError, 'during bundle write'):
                write_inline_bundles(result, same_byte_bundle)
            self.assertFalse(same_byte_bundle.exists())
            result = build(inventory)
            original_write_text = Path.write_text
            def change_asset_during_manifest(path, content, *args, **kwargs):
                written = original_write_text(path, content, *args, **kwargs)
                if path.name == 'conditional-manifest.json':
                    source.write_bytes(b'changed during manifest publication')
                return written
            late_bundle = folder / 'late-change-inline-bundles'
            try:
                with mock.patch.object(Path, 'write_text',
                                       autospec=True, side_effect=change_asset_during_manifest):
                    with self.assertRaisesRegex(ValueError, 'during bundle write'):
                        write_inline_bundles(result, late_bundle)
                self.assertFalse(late_bundle.exists())
            finally:
                source.write_bytes(original_source)
            result = build(inventory)
            manifest = write_inline_bundles(result, folder / 'inline-bundles')
            inline = json.loads(manifest.read_text())
            self.assertFalse(inline['delivery_ready'])
            self.assertEqual(len(inline['cases']), 6)
            for row in inline['cases']:
                construction_path = manifest.parent / row['construction']
                self.assertEqual(hashlib.sha256(construction_path.read_bytes()).hexdigest(),
                                 row['construction_sha256'])
                construction = json.loads(construction_path.read_text())
                files = {item['path']: item['content'] for item in construction['files']}
                self.assertEqual(json.loads(files['config.json'])['case_id'], row['case_id'])
                self.assertEqual(json.loads(files['measurement-contract.json'])['case_id'],
                                 row['case_id'])
                self.assertIn('electric-alternative-plan.json', files)
                self.assertIn('runner.py', files)
                self.assertIn('tests/test_saved.py', files)
                self.assertEqual([c['id'] for c in row['candidates']],
                                 ['fallback1', 'fallback2', 'fallback3'])
                for candidate in row['candidates']:
                    alternate = json.loads((manifest.parent / candidate['construction']).read_text())
                    self.assertEqual(hashlib.sha256(
                        (manifest.parent / candidate['construction']).read_bytes()).hexdigest(),
                        candidate['construction_sha256'])
                    config = json.loads(next(item['content'] for item in alternate['files']
                                             if item['path'] == 'config.json'))
                    self.assertEqual(config['case_id'], row['case_id'])
                    self.assertEqual(config['candidate_id'], candidate['id'])
                    for key, value in candidate['changed_knobs'].items():
                        self.assertEqual(config[key], value)
            configs = {entry['case_id']: entry['config'] for entry in result['cases']}
            for pair, (first, second, changed) in PAIRS.items():
                ca = configs[PACKAGE.name + '__' + first]
                cb = configs[PACKAGE.name + '__' + second]
                self.assertEqual(ca['rider_speaker_alsa_device_env'],
                                 cb['rider_speaker_alsa_device_env'])
                ma = {'first_footprint_overlap_frame': 350,
                      'first_full_ahead_frame': 400, 'first_rider_pause_frame': 80,
                      'first_microphone_pulse_video_frame_approx': 80}
                mb = dict(ma)
                if changed == 'signal_frame':
                    mb['first_microphone_pulse_video_frame_approx'] = None
                else:
                    mb['first_rider_pause_frame'] = None
                def item(config, measured):
                    pause_requested = config['target_request']['pause_requested']
                    def rider_x(frame):
                        return (frame if not pause_requested or frame < 80 else
                                80 if frame < 85 else frame - 4) * .07
                    actors = [{'video_frame': frame,
                               'rider_xyz_m': [rider_x(frame), -4.5, 1.0],
                               'rider_velocity_xyz_mps': [0.0, 0.0, 0.0] if
                               pause_requested and 80 <= frame < 85 else [1.4, 0.0, 0.0],
                               'pedestrian_velocity_xyz_mps': [0.8, 0.0, 0.0],
                               'pedestrian_xyz_m': [frame * .04, -5.7, 1.0],
                               'rider_yaw_deg': 0.0, 'pedestrian_yaw_deg': 0.0,
                               'rider_bbox_extent_xyz_m': [1.0, 0.4, 0.8],
                               'pedestrian_bbox_extent_xyz_m': [0.3, 0.3, 0.9]}
                              for frame in range(600)]
                    return {'config': config, 'result': {'measured_values': measured},
                            'review': {'rider_speaker_placement_reviewed': True,
                                       'rider_speaker_device_sha256': '1' * 64},
                            'microphone_contract': {'device': 'hw:cpu-test',
                                'sample_rate_hz': 8000, 'channels': 1,
                                'pcm_path': 'pedestrian-microphone.s16le'},
                            'actors': actors,
                            'road_sha256': 'same-road', 'map': {'lane_id': -2},
                            'source_result_sha256': 'synthetic-result',
                            'delivery_receipt_sha256': 'synthetic-receipt',
                            'electric_evidence_sha256': 'synthetic-electric'}
                self.assertTrue(compare(pair, item(ca, ma), item(cb, mb))['passed'])
            for device_class in ('electric_bicycle', 'electric_scooter'):
                group = [entry['config'] for entry in result['cases']
                         if entry['device_class'] == device_class]
                self.assertEqual(len(group), 3)
                self.assertEqual({(c['target_request']['signal_requested'],
                                   c['target_request']['pause_requested']) for c in group},
                                 {(True, True), (False, True), (True, False)})
                self.assertEqual(len({json.dumps(c['cameras'], sort_keys=True)
                                      for c in group}), 1)
                self.assertEqual({c['duration_s'] for c in group}, {30})
                self.assertEqual({c['rate_hz'] for c in group}, {20})
                self.assertEqual({len(c['supported_case_ids']) for c in group}, {6})
            inventory.write_text(json.dumps({'assets': assets[:1]}))
            with self.assertRaisesRegex(ValueError, 'Both source-bound'):
                build(inventory)
            inventory.write_text(json.dumps({'assets': [assets[0],
                {**assets[1], 'blueprint_id': assets[0]['blueprint_id']}]}))
            with self.assertRaisesRegex(ValueError, 'One Native blueprint'):
                build(inventory)
            inventory.write_text(json.dumps({'assets': [assets[0],
                {**assets[1], 'original_class_review_required': 'false'}]}))
            with self.assertRaisesRegex(ValueError, 'asset source/class contract missing'):
                build(inventory)


if __name__ == '__main__':
    unittest.main()
