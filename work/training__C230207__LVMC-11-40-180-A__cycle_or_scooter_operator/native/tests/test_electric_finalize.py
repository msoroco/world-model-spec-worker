"""Saved-only electric source binding tests; generated data is not a recording."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from electric_finalize import finalize, validate_electric_recording
from electric_asset import review_digest


class ElectricFinalizeTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(__file__).resolve().parents[4] / '.runtime-work' / 'c230207-electric-tests'
        scratch.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        source = self.root / 'asset-source.txt'
        source.write_text('Synthetic class and power review fixture only.\n'
                          'synthetic review fixture\nsynthetic rider position\n'
                          'rider_mount_geometry: {"locator":"synthetic rider position",'
                          '"offset_xyz_m":[0,0,1],"yaw_deg":0}\n')
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        self.config = {'machine_class': 'electric_scooter',
                       'rider_class': 'electric_scooter',
                       'case_id': 'test-electric-scooter-walk',
                       'controlled_behavior': 'walk_cycle',
                       'electric_asset_source_root': str(self.root),
                       'electric_asset_review': {
                           'machine_class': 'electric_scooter',
                           'blueprint_id': 'vehicle.reviewed.escooter',
                           'source_refs': [{'path': source.name, 'sha256': digest}]}}
        self.context = {'blueprint_id': 'vehicle.reviewed.escooter',
                        'rider_class': 'electric_scooter',
                        'controlled_behavior': 'walk_cycle',
                        'electric_asset_binding': {
                            'machine_class': 'electric_scooter',
                            'blueprint_id': 'vehicle.reviewed.escooter',
                            'native_actor_id': 42,
                            'classification_review_bound': True,
                            'review_source_sha256': {source.name: digest},
                            'review_sha256': review_digest(self.config['electric_asset_review'])}}
        self.row = {'machine_class': 'electric_scooter',
                    'controlled_behavior': 'walk_cycle',
                    'electric_asset_blueprint_id': 'vehicle.reviewed.escooter',
                    'rider_blueprint_id': 'vehicle.reviewed.escooter',
                    'rider_actor_id': 42}
        self.provenance = {'source': 'synthetic_native_sample',
                           'diagnostic_fixture': True,
                           'case_id': self.config['case_id'],
                           'machine_class': 'electric_scooter',
                           'controlled_behavior': 'walk_cycle',
                           'electric_asset_binding': self.context['electric_asset_binding']}
        self.write_sources()

    def write_sources(self, count=600):
        (self.root / 'config.json').write_text(json.dumps(self.config) + '\n')
        (self.root / 'restriction-context.json').write_text(json.dumps(self.context) + '\n')
        (self.root / 'acquisition-provenance.json').write_text(json.dumps(self.provenance) + '\n')
        (self.root / 'bicycle-poses.jsonl').write_text(
            ''.join(json.dumps(self.row) + '\n' for _ in range(count)))

    def write_finalization_sources(self):
        (self.root / 'measurement-contract.json').write_text('{}\n')
        for name in ('video_frames.jsonl', 'road.xodr', 'trace.jsonl'):
            (self.root / name).write_text('Synthetic finalization source.\n')

    def test_finalization_source_snapshot_rejects_drift(self):
        self.write_finalization_sources()
        output = self.root / 'electric-result.json'
        with patch('electric_finalize.finalize_sidewalk', return_value={'case_id': 'fixture'}):
            self.assertEqual(finalize(self.root, output)['electric_asset_binding']['native_actor_id'], 42)
        output.unlink()

        original_validate = validate_electric_recording

        def change_after_validation(attempt):
            binding = original_validate(attempt)
            (self.root / 'asset-source.txt').write_text('Changed during validation.\n')
            return binding

        with patch('electric_finalize.validate_electric_recording', side_effect=change_after_validation), \
                patch('electric_finalize.finalize_sidewalk', return_value={'case_id': 'fixture'}):
            with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
                finalize(self.root, output)
        self.root.joinpath('asset-source.txt').write_text(
            'Synthetic class and power review fixture only.\n'
            'synthetic review fixture\nsynthetic rider position\n'
            'rider_mount_geometry: {"locator":"synthetic rider position",'
            '"offset_xyz_m":[0,0,1],"yaw_deg":0}\n')

        def change_during_sidewalk(attempt, result_path):
            (self.root / 'bicycle-poses.jsonl').write_text('Changed during measurement.\n')
            Path(result_path).write_text('Unverified derived result.\n')
            (self.root / 'result.json').write_text('Unverified derived result.\n')
            observations = self.root / 'recorded-observations'
            observations.mkdir()
            (observations / 'cycle_pose.jsonl').write_text('Unverified observation.\n')
            return {'case_id': 'fixture'}

        with patch('electric_finalize.finalize_sidewalk', side_effect=change_during_sidewalk):
            with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
                finalize(self.root, output)
        self.assertFalse(output.exists())

        self.assertFalse((self.root / 'result.json').exists())
        self.assertFalse((self.root / 'recorded-observations').exists())

        self.write_sources()
        alternate = self.root / 'alternate-asset-source.txt'
        alternate.write_text('Substituted through a source link.\n')

        def switch_asset_link(attempt, result_path):
            source = self.root / 'asset-source.txt'
            source.unlink()
            source.symlink_to(alternate)
            return {'case_id': 'fixture'}

        with patch('electric_finalize.finalize_sidewalk', side_effect=switch_asset_link):
            with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
                finalize(self.root, output)

        (self.root / 'asset-source.txt').unlink()
        (self.root / 'asset-source.txt').write_text(
            'Synthetic class and power review fixture only.\n'
            'synthetic review fixture\nsynthetic rider position\n'
            'rider_mount_geometry: {"locator":"synthetic rider position",'
            '"offset_xyz_m":[0,0,1],"yaw_deg":0}\n')
        self.write_sources()
        same_bytes = self.root / 'same-byte-asset-source.txt'
        same_bytes.write_bytes((self.root / 'asset-source.txt').read_bytes())

        def switch_to_same_bytes(attempt, result_path):
            source = self.root / 'asset-source.txt'
            source.unlink()
            source.symlink_to(same_bytes)
            return {'case_id': 'fixture'}

        with patch('electric_finalize.finalize_sidewalk', side_effect=switch_to_same_bytes):
            with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
                finalize(self.root, output)
        self.assertFalse(output.exists())

    def test_late_source_change_removes_written_report(self):
        self.write_finalization_sources()
        output = self.root / 'electric-result.json'
        from electric_finalize import verify_finalization_sources

        checks = 0

        def change_on_final_check(snapshot):
            nonlocal checks
            checks += 1
            if checks == 3:
                (self.root / 'asset-source.txt').write_text('Changed after final report write.\n')
            return verify_finalization_sources(snapshot)

        with patch('electric_finalize.verify_finalization_sources',
                   side_effect=change_on_final_check), \
                patch('electric_finalize.finalize_sidewalk',
                      return_value={'case_id': 'fixture'}):
            with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
                finalize(self.root, output)
        self.assertEqual(checks, 3)
        self.assertFalse(output.exists())

    def test_sidewalk_failure_removes_only_new_derived_files(self):
        self.write_finalization_sources()
        output = self.root / 'electric-result.json'
        observations = self.root / 'recorded-observations'

        def fail_after_writing(attempt, result_path):
            Path(result_path).write_text('Unverified report.\n')
            (Path(attempt) / 'result.json').write_text('Unverified result.\n')
            observations.mkdir()
            (observations / 'cycle_pose.jsonl').write_text('Unverified observation.\n')
            raise ValueError('Forced sidewalk finalization failure')

        with patch('electric_finalize.finalize_sidewalk', side_effect=fail_after_writing):
            with self.assertRaisesRegex(ValueError, 'Forced sidewalk finalization failure'):
                finalize(self.root, output)
        self.assertFalse(output.exists())
        self.assertFalse((self.root / 'result.json').exists())
        self.assertFalse(observations.exists())

        output.write_text('Preexisting report.\n')
        (self.root / 'result.json').write_text('Preexisting result.\n')
        observations.mkdir()
        (observations / 'cycle_pose.jsonl').write_text('Preexisting observation.\n')
        with patch('electric_finalize.finalize_sidewalk', side_effect=ValueError('Already present')):
            with self.assertRaisesRegex(ValueError, 'Already present'):
                finalize(self.root, output)
        self.assertEqual(output.read_text(), 'Preexisting report.\n')
        self.assertEqual((self.root / 'result.json').read_text(), 'Preexisting result.\n')
        self.assertEqual((observations / 'cycle_pose.jsonl').read_text(),
                         'Preexisting observation.\n')

    def test_positive_original_actor_and_source_join(self):
        binding = validate_electric_recording(self.root)
        self.assertEqual(binding['native_actor_id'], 42)
        self.assertFalse(binding['original_class_pixels_verified'])
        self.assertFalse(binding['physical_acceptance_claimed'])

    def test_saved_capture_source_cannot_link_to_another_attempt(self):
        self.write_finalization_sources()
        other = self.root.parent / (self.root.name + '-other-poses')
        other.write_bytes((self.root / 'bicycle-poses.jsonl').read_bytes())
        self.addCleanup(other.unlink)
        poses = self.root / 'bicycle-poses.jsonl'
        poses.unlink()
        poses.symlink_to(other)
        with self.assertRaisesRegex(ValueError, 'must be local to its attempt'):
            finalize(self.root, self.root / 'electric-result.json')

    def test_saved_candidate_profile_bound_to_authored_construction(self):
        profiles = {
            'primary': ('mounted_sidewalk', 2.3, -65.0),
            'fallback1': ('walk_cycle', 1.8, -65.0),
            'fallback2': ('mounted_sidewalk', 2.7, -65.0),
            'fallback3': ('mounted_sidewalk', 2.3, -58.0),
        }
        for candidate_id, (behavior, speed, start) in profiles.items():
            with self.subTest(candidate_id=candidate_id):
                self.config.update(candidate_id=candidate_id,
                                   controlled_behavior=behavior,
                                   requested_speed_mps=speed,
                                   cycle_start_x_m=start)
                self.context['controlled_behavior'] = behavior
                self.row['controlled_behavior'] = behavior
                self.provenance['controlled_behavior'] = behavior
                self.write_sources()
                candidate = validate_electric_recording(self.root)['candidate_source']
                self.assertEqual(candidate['candidate_id'], candidate_id)
                self.assertEqual(candidate['requested_speed_mps'], speed)
                self.config['requested_speed_mps'] = speed + 0.1
                self.write_sources()
                with self.assertRaisesRegex(ValueError, 'candidate profile differs'):
                    validate_electric_recording(self.root)
                self.config['requested_speed_mps'] = speed
                self.config['cycle_start_x_m'] = start + 1.0
                self.write_sources()
                with self.assertRaisesRegex(ValueError, 'candidate profile differs'):
                    validate_electric_recording(self.root)
                self.config['cycle_start_x_m'] = start
        self.config['candidate_id'] = 'unknown'
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'candidate ID unknown'):
            validate_electric_recording(self.root)

    def test_saved_portable_root_rechecks_original_source_bytes(self):
        self.config['electric_asset_source_root'] = None
        self.write_sources()
        with patch.dict('os.environ', {'CARLA_ELECTRIC_ASSET_SOURCE_ROOT': str(self.root)}):
            self.assertEqual(validate_electric_recording(self.root)['native_actor_id'], 42)
            (self.root / 'asset-source.txt').write_text('Changed fixture.\n')
            with self.assertRaisesRegex(ValueError, 'source changed'):
                validate_electric_recording(self.root)
        with patch.dict('os.environ', {'CARLA_ELECTRIC_ASSET_SOURCE_ROOT': 'relative-assets'}):
            with self.assertRaisesRegex(ValueError, 'source root'):
                validate_electric_recording(self.root)

    def test_stale_review_and_missing_asset_source_rejected(self):
        source = self.root / 'asset-source.txt'
        source.write_text('Changed fixture.\n')
        with self.assertRaisesRegex(ValueError, 'source changed'):
            validate_electric_recording(self.root)
        source.unlink()
        with self.assertRaisesRegex(ValueError, 'source unavailable'):
            validate_electric_recording(self.root)

    def test_actor_and_class_substitution_rejected(self):
        self.row['rider_actor_id'] = 43
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'pose and reviewed asset binding differ'):
            validate_electric_recording(self.root)
        self.row['rider_actor_id'] = 42
        self.config['rider_class'] = 'human_propelled_bicycle'
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'Exact electric class'):
            validate_electric_recording(self.root)

    def test_short_source_rejected(self):
        self.write_sources(count=599)
        with self.assertRaisesRegex(ValueError, '600-frame'):
            validate_electric_recording(self.root)

    def test_replayed_behavior_rejected_in_context_and_poses(self):
        self.context['controlled_behavior'] = 'mounted_sidewalk'
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'context and selected behavior differ'):
            validate_electric_recording(self.root)
        self.context['controlled_behavior'] = 'walk_cycle'
        self.row['controlled_behavior'] = 'mounted_sidewalk'
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'pose and reviewed asset binding differ'):
            validate_electric_recording(self.root)

    def test_missing_or_changed_acquisition_provenance_rejected(self):
        path = self.root / 'acquisition-provenance.json'
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'provenance missing'):
            validate_electric_recording(self.root)
        self.provenance['electric_asset_binding'] = dict(
            self.context['electric_asset_binding'], native_actor_id=43)
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'provenance binding differs'):
            validate_electric_recording(self.root)
        self.provenance['electric_asset_binding'] = self.context['electric_asset_binding']
        self.provenance['diagnostic_fixture'] = False
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'Native acquisition provenance missing'):
            validate_electric_recording(self.root)

    def test_native_claim_with_synthetic_asset_review_rejected(self):
        self.provenance['diagnostic_fixture'] = False
        self.provenance['provenance_kind'] = 'native'
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'Native electric class review missing'):
            validate_electric_recording(self.root)

    def test_native_claim_with_review_note_but_no_asset_source_rejected(self):
        review = self.config['electric_asset_review']
        review.update(source_kind='reviewed_native_asset',
                      reviewer='synthetic test reviewer', asset_author='fixture author',
                      review_date='2026-11-30',
                      classification_conclusion='electric_scooter',
                      power_source_evidence='asset-source.txt: test power',
                      device_geometry_evidence='asset-source.txt: test deck')
        binding = self.context['electric_asset_binding']
        binding['review_sha256'] = review_digest(review)
        self.provenance.update(diagnostic_fixture=False, provenance_kind='native')
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'loadable asset source reference'):
            validate_electric_recording(self.root)

    def test_native_shaped_mounted_operator_source_join(self):
        asset = self.root / 'fixture.uasset'
        asset.write_bytes(b'Synthetic source gate test asset only.')
        source = self.root / 'asset-source.txt'
        source_digest = hashlib.sha256(source.read_bytes()).hexdigest()
        asset_ref = {'path': asset.name,
                     'sha256': hashlib.sha256(asset.read_bytes()).hexdigest()}
        registration = self.root / 'scooter-registration.json'
        registration.write_text(json.dumps({
            'format': 'worker-c230207-native-blueprint-registration-v1',
            'source_kind': 'original_native_registry_export',
            'fixture_only': False,
            'machine_class': 'electric_scooter',
            'blueprint_id': 'vehicle.reviewed.escooter',
            'loadable_asset_sha256': asset_ref['sha256']}) + '\n')
        registration_ref = {'path': registration.name,
                            'sha256': hashlib.sha256(registration.read_bytes()).hexdigest()}
        finding = {'source_path': source.name, 'source_sha256': source_digest,
                   'locator': 'synthetic review fixture',
                   'finding': 'Synthetic class and power review fixture only.'}
        mount = {'source_path': source.name, 'source_sha256': source_digest,
                 'locator': 'synthetic rider position',
                 'offset_xyz_m': [0, 0, 1], 'yaw_deg': 0}
        review = self.config['electric_asset_review']
        review.update(source_kind='reviewed_native_asset', reviewer='synthetic fixture',
                      asset_author='fixture author',
                      review_date='2026-12-01', classification_conclusion='electric_scooter',
                      power_source_evidence=finding,
                      device_geometry_evidence=finding, rider_mount=mount,
                      loadable_asset_source_ref=asset_ref,
                      native_blueprint_registration=registration_ref)
        review['source_refs'].extend([asset_ref, registration_ref])
        self.config['controlled_behavior'] = 'mounted_sidewalk'
        self.config.update(candidate_id='primary', requested_speed_mps=2.3,
                           cycle_start_x_m=-65.0)
        self.context.update(controlled_behavior='mounted_sidewalk',
                            operator_actor_id=43,
                            operator_blueprint_id='walker.pedestrian.0001',
                            operator_role_name='c230207_mounted_operator',
                            operator_attachment_mode='rigid_relative',
                            operator_mount_review=mount)
        bound = self.context['electric_asset_binding']
        bound.update(review_sha256=review_digest(review),
                     review_source_sha256={source.name: source_digest,
                                           asset.name: asset_ref['sha256'],
                                           registration.name: registration_ref['sha256']},
                     loadable_asset_source_ref=asset_ref,
                     native_blueprint_registration=registration_ref,
                     live_blueprint_verified=True)
        self.provenance.update(diagnostic_fixture=False, provenance_kind='native',
                               controlled_behavior='mounted_sidewalk',
                               electric_asset_binding=bound)
        self.row.update(controlled_behavior='mounted_sidewalk',
                        rider_role_name='c230207_reviewed_electric_subject',
                        rider_parent_actor_id=None,
                        operator_actor_id=43,
                        operator_blueprint_id='walker.pedestrian.0001',
                        operator_role_name='c230207_mounted_operator',
                        operator_parent_actor_id=42,
                        mounted_posture='mounted',
                        operator_attachment_verified=True,
                        operator_xy_m=[0, 0],
                        operator_z_m=1.0,
                        rider_velocity_z_mps=0.0,
                        operator_velocity_z_mps=0.0,
                        operator_velocity_xy_mps=[0, 0],
                        rider_yaw_deg=0.0,
                        device_bbox_extent_xyz_m=[0.8, 0.3, 0.5],
                        device_bbox_center_xyz_m=[0.0, 0.0, 0.5],
                        operator_bbox_extent_xyz_m=[0.3, 0.25, 0.9],
                        operator_bbox_center_xyz_m=[0.0, 0.0, 0.9],
                        operator_yaw_deg=0.0)
        self.write_sources()
        result = validate_electric_recording(self.root)
        self.assertEqual(result['operator_actor_id'], 43)
        self.assertFalse(result['physical_acceptance_claimed'])
        for field, value in (('live_blueprint_verified', False),
                             ('native_actor_id', True),
                             ('native_blueprint_registration',
                              {'path': registration.name, 'sha256': '0' * 64})):
            with self.subTest(field=field):
                original = bound[field]
                bound[field] = value
                self.write_sources()
                with self.assertRaisesRegex(ValueError, 'live blueprint or asset source binding'):
                    validate_electric_recording(self.root)
                bound[field] = original
        for changed in ({'rider_role_name': 'wrong'},
                        {'rider_parent_actor_id': 99},
                        {'rider_parent_actor_id': 'missing'}):
            with self.subTest(changed=changed):
                self.write_sources()
                poses = self.root / 'bicycle-poses.jsonl'
                rows = poses.read_text().splitlines()
                bad = {**self.row, **changed}
                if changed.get('rider_parent_actor_id') == 'missing':
                    del bad['rider_parent_actor_id']
                rows[311] = json.dumps(bad)
                poses.write_text('\n'.join(rows) + '\n')
                with self.assertRaisesRegex(ValueError, 'device role or attachment source'):
                    validate_electric_recording(self.root)
        self.write_sources()
        self.context['operator_blueprint_id'] = 'vehicle.fake'
        self.row['operator_blueprint_id'] = 'vehicle.fake'
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'operator actor source missing'):
            validate_electric_recording(self.root)
        self.context['operator_blueprint_id'] = 'walker.pedestrian.0001'
        self.row['operator_blueprint_id'] = 'walker.pedestrian.0001'
        self.context['operator_role_name'] = 'wrong_role'
        self.row['operator_role_name'] = 'wrong_role'
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'operator actor source missing'):
            validate_electric_recording(self.root)
        self.context['operator_role_name'] = 'c230207_mounted_operator'
        self.row['operator_role_name'] = 'c230207_mounted_operator'
        self.write_sources()
        poses = self.root / 'bicycle-poses.jsonl'
        rows = poses.read_text().splitlines()
        rows[311] = json.dumps({**self.row, 'operator_role_name': 'wrong_role'})
        poses.write_text('\n'.join(rows) + '\n')
        with self.assertRaisesRegex(ValueError, 'operator pose and actor join'):
            validate_electric_recording(self.root)
        for field, value in (('operator_z_m', float('nan')),
                             ('rider_velocity_z_mps', float('nan')),
                             ('operator_velocity_z_mps', float('inf')),
                             ('operator_velocity_xy_mps', [float('inf'), 0]),
                             ('operator_bbox_extent_xyz_m', [0, 0.25, 0.9]),
                             ('operator_bbox_extent_xyz_m', [float('nan'), 0.25, 0.9]),
                             ('operator_bbox_extent_xyz_m', [0.3, 0.25]),
                             ('operator_bbox_center_xyz_m', [float('nan'), 0, .9]),
                             ('operator_bbox_center_xyz_m', [0, 0]),
                             ('operator_yaw_deg', float('nan'))):
            with self.subTest(field=field):
                self.write_sources()
                poses = self.root / 'bicycle-poses.jsonl'
                rows = poses.read_text().splitlines()
                rows[311] = json.dumps({**self.row, field: value})
                poses.write_text('\n'.join(rows) + '\n')
                with self.assertRaisesRegex(ValueError, 'operator pose and actor join'):
                    validate_electric_recording(self.root)
        for field, value in (('rider_yaw_deg', float('nan')),
                             ('device_bbox_extent_xyz_m', [0, 0.3, 0.5]),
                             ('device_bbox_extent_xyz_m', [float('nan'), 0.3, 0.5]),
                             ('device_bbox_extent_xyz_m', [0.8, 0.3]),
                             ('device_bbox_center_xyz_m', [float('nan'), 0, 0.5]),
                             ('device_bbox_center_xyz_m', [0, 0])):
            with self.subTest(field=field, value=value):
                self.write_sources()
                poses = self.root / 'bicycle-poses.jsonl'
                rows = poses.read_text().splitlines()
                rows[311] = json.dumps({**self.row, field: value})
                poses.write_text('\n'.join(rows) + '\n')
                with self.assertRaisesRegex(ValueError, 'device footprint source missing'):
                    validate_electric_recording(self.root)
        self.row['operator_actor_id'] = 99
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'operator pose and actor join'):
            validate_electric_recording(self.root)
        self.row['operator_actor_id'] = 43
        for field, value in (('operator_parent_actor_id', 99),
                             ('mounted_posture', 'unverified'),
                             ('operator_attachment_verified', False)):
            with self.subTest(field=field):
                self.write_sources()
                poses = self.root / 'bicycle-poses.jsonl'
                rows = poses.read_text().splitlines()
                changed = dict(self.row, **{field: value})
                rows[311] = json.dumps(changed)
                poses.write_text('\n'.join(rows) + '\n')
                with self.assertRaisesRegex(ValueError, 'mounted operator attachment source'):
                    validate_electric_recording(self.root)
        self.context['operator_mount_review'] = {**mount, 'yaw_deg': 5}
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'rider mount review differs'):
            validate_electric_recording(self.root)
        self.config['controlled_behavior'] = 'walk_cycle'
        self.context.update(controlled_behavior='walk_cycle',
                            operator_attachment_mode=None,
                            operator_role_name='c230207_dismounted_operator',
                            operator_mount_review=None)
        self.provenance['controlled_behavior'] = 'walk_cycle'
        self.row.update(controlled_behavior='walk_cycle',
                        operator_role_name='c230207_dismounted_operator',
                        operator_parent_actor_id=None,
                        mounted_posture='dismounted',
                        operator_attachment_verified=False)
        self.write_sources()
        self.assertEqual(validate_electric_recording(self.root)['operator_actor_id'], 43)
        self.context['operator_attachment_mode'] = 'rigid_relative'
        self.write_sources()
        with self.assertRaisesRegex(ValueError, 'walking operator attachment context'):
            validate_electric_recording(self.root)
        self.context['operator_attachment_mode'] = None
        self.write_sources()
        poses = self.root / 'bicycle-poses.jsonl'
        rows = poses.read_text().splitlines()
        rows[311] = json.dumps({**self.row, 'operator_parent_actor_id': 42})
        poses.write_text('\n'.join(rows) + '\n')
        with self.assertRaisesRegex(ValueError, 'walking operator attachment source'):
            validate_electric_recording(self.root)
        self.write_sources()
        rows = poses.read_text().splitlines()
        rows[311] = json.dumps({**self.row, 'mounted_posture': 'unverified'})
        poses.write_text('\n'.join(rows) + '\n')
        with self.assertRaisesRegex(ValueError, 'walking operator attachment source'):
            validate_electric_recording(self.root)
