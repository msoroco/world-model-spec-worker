"""Reviewed electric pair requires two independently accepted original attempts."""
import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


PACKAGE = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    'electric_comparison_reviewed', PACKAGE / 'electric-comparison-audit.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ReviewedElectricComparisonTests(unittest.TestCase):
    def test_electric_pair_rejects_borrowed_attempt_sources(self):
        scratch = PACKAGE.parents[1] / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            walk, ride = Path(folder) / 'walk', Path(folder) / 'ride'
            walk.mkdir()
            ride.mkdir()
            context = {'native_sign_survey': {}, 'native_sidewalk_survey': {},
                       'sign_orientation': 'east', 'sidewalk_xy_m': [0, 0],
                       'street_name': 'source-shaped', 'west_boundary': 'west',
                       'east_boundary': 'east'}
            config = {'case_id': PACKAGE.name + '__electric_bicycle_walk_cycle',
                      'machine_class': 'electric_bicycle',
                      'controlled_behavior': 'walk_cycle', 'law_id': 'LVMC-11-40-180-A',
                      'cell_id': 'C230207', 'actor': 'cycle_or_scooter_operator',
                      'rate_hz': 20, 'duration_s': 30, 'cameras': list(MODULE.CAMERAS)}
            for root in (walk, ride):
                (root / 'restriction-context.json').write_text(json.dumps(context) + '\n')
                (root / 'config.json').write_text(json.dumps(config) + '\n')
            binding = {'machine_class': 'electric_bicycle', 'blueprint_id': 'source-shaped',
                       'review_sha256': 'a' * 64, 'review_source_sha256': {}}
            for name in ('restriction-context.json', 'config.json'):
                (walk / name).unlink()
                (walk / name).symlink_to(ride / name)
                with self.subTest(name=name), patch.object(
                        MODULE, 'validate_electric_recording', return_value=binding), \
                        self.assertRaisesRegex(ValueError, 'attempt-local source missing'):
                    MODULE.audit(walk, ride, 'electric_bicycle')
                (walk / name).unlink()
                (walk / name).write_text(json.dumps(context if name.startswith('restriction')
                                                      else config) + '\n')
            for name in ('acquisition-provenance.json', 'road.xodr',
                         'bicycle-poses.jsonl', 'video_frames.jsonl'):
                (ride / name).write_text('source-shaped\n')
                (walk / name).symlink_to(ride / name)
                with self.subTest(name=name), self.assertRaisesRegex(
                        ValueError, 'attempt-local source missing'):
                    MODULE.attempt_source(walk, name)
                (walk / name).unlink()

    def pair(self, kind):
        comparison = {'diagnostic_fixture': False,
                      'fixed_reviewed_asset_blueprint_id': 'vehicle.reviewed.' + kind,
                      'fixed_review_sha256': 'a' * 64,
                      'fixed_review_source_sha256': {'asset.uasset': 'f' * 64},
                      'input_source_sha256': [{}, {}]}
        cases = [PACKAGE.name + '__' + kind + '_' + behavior
                 for behavior in ('walk_cycle', 'mounted_sidewalk')]
        def receipt(case):
            return {'passed': True, 'native_executed': True, 'case_id': case,
                    'electric_asset_binding': {
                        'blueprint_id': comparison['fixed_reviewed_asset_blueprint_id'],
                        'review_sha256': comparison['fixed_review_sha256'],
                        'review_source_sha256': comparison['fixed_review_source_sha256']},
                    'candidate_source': {'candidate_id': 'primary'},
                    'review_sha256': 'b' * 64,
                    'source_sha256': {name: 'd' * 64 for name in MODULE.SOURCES},
                    'video_decode': {row['name']: {'sha256': 'c' * 64,
                                                  'first_frame_rgb_sha256': 'e' * 64}
                                     for row in MODULE.CAMERAS},
                    'camera_pixel_binding': {row['name']: {
                        'camera': row['name'], 'checked_frames': 600,
                        'acquisition_hashes_sha256': '1' * 64}
                        for row in MODULE.CAMERAS}}
        return comparison, [receipt(case) for case in cases]

    def test_two_original_receipts_required(self):
        for kind in ('electric_bicycle', 'electric_scooter'):
            with self.subTest(kind=kind):
                comparison, receipts = self.pair(kind)
                with patch.object(MODULE, 'audit', return_value=comparison), patch.object(
                        MODULE, 'electric_delivery_audit', side_effect=receipts) as individual:
                    result = MODULE.audit_reviewed('walk', 'ride', kind)
                self.assertTrue(result['passed'])
                self.assertTrue(result['native_executed'])
                self.assertEqual(result['case_ids'], [row['case_id'] for row in receipts])
                self.assertEqual(result['original_source_sha256'],
                                 [row['source_sha256'] for row in receipts])
                self.assertEqual(len(result['first_frame_rgb_sha256']), 2)
                self.assertEqual(len(result['camera_pixel_binding']), 2)
                self.assertEqual(individual.call_count, 2)
                self.assertFalse(result['legal_verdict_claimed'])
                with tempfile.TemporaryDirectory(dir=PACKAGE.parents[1] / '.runtime-work') as folder:
                    saved = Path(folder) / 'saved-config.json'
                    saved.write_text('{"case":"original"}\n')
                    checked = {**comparison, 'input_source_sha256': [
                        {str(saved): hashlib.sha256(saved.read_bytes()).hexdigest()}, {}]}
                    calls = iter(receipts)
                    def changed_during_delivery(_attempt, _case):
                        saved.write_text('{"case":"changed"}\n')
                        return next(calls)
                    with patch.object(MODULE, 'audit', return_value=checked), patch.object(
                            MODULE, 'electric_delivery_audit', side_effect=changed_during_delivery):
                        with self.assertRaisesRegex(ValueError, 'saved source changed during audit'):
                            MODULE.audit_reviewed('walk', 'ride', kind)
                with patch.object(MODULE, 'audit', return_value={
                        **comparison, 'diagnostic_fixture': True}), patch.object(
                        MODULE, 'electric_delivery_audit') as individual:
                    with self.assertRaisesRegex(ValueError, 'original Native attempts'):
                        MODULE.audit_reviewed('walk', 'ride', kind)
                    individual.assert_not_called()
                for altered in (
                    {**receipts[1], 'native_executed': False},
                    {**receipts[1], 'electric_asset_binding': {
                        **receipts[1]['electric_asset_binding'], 'review_sha256': '0' * 64}},
                    {**receipts[1], 'electric_asset_binding': {
                        **receipts[1]['electric_asset_binding'],
                        'review_source_sha256': {'asset.uasset': '0' * 64}}},
                ):
                    with patch.object(MODULE, 'audit', return_value=comparison), patch.object(
                            MODULE, 'electric_delivery_audit', side_effect=[receipts[0], altered]):
                        with self.assertRaisesRegex(ValueError, 'individual delivery missing'):
                            MODULE.audit_reviewed('walk', 'ride', kind)
                changed_candidate = {**receipts[1], 'candidate_source': {'candidate_id': 'fallback1'}}
                with patch.object(MODULE, 'audit', return_value=comparison), patch.object(
                        MODULE, 'electric_delivery_audit', side_effect=[receipts[0], changed_candidate]):
                    with self.assertRaisesRegex(ValueError, 'fixed candidate differs'):
                        MODULE.audit_reviewed('walk', 'ride', kind)
                missing_source = {**receipts[1], 'source_sha256': {}}
                with patch.object(MODULE, 'audit', return_value=comparison), patch.object(
                        MODULE, 'electric_delivery_audit', side_effect=[receipts[0], missing_source]):
                    with self.assertRaisesRegex(ValueError, 'original source hashes missing'):
                        MODULE.audit_reviewed('walk', 'ride', kind)
                missing_pixels = {**receipts[1], 'video_decode': {
                    **receipts[1]['video_decode'], 'overview': {'sha256': 'c' * 64}}}
                with patch.object(MODULE, 'audit', return_value=comparison), patch.object(
                        MODULE, 'electric_delivery_audit', side_effect=[receipts[0], missing_pixels]):
                    with self.assertRaisesRegex(ValueError, 'original videos missing'):
                        MODULE.audit_reviewed('walk', 'ride', kind)
                for changed_binding in ({},
                    {**receipts[1]['camera_pixel_binding'],
                     'overview': {'camera': 'overview', 'checked_frames': 1,
                                  'acquisition_hashes_sha256': '1' * 64}}):
                    altered = {**receipts[1], 'camera_pixel_binding': changed_binding}
                    with patch.object(MODULE, 'audit', return_value=comparison), patch.object(
                            MODULE, 'electric_delivery_audit', side_effect=[receipts[0], altered]):
                        with self.assertRaisesRegex(ValueError, 'full camera pixel binding missing'):
                            MODULE.audit_reviewed('walk', 'ride', kind)

    def test_cli_requires_reviewed_mode_for_original_pair(self):
        for kind in ('electric_bicycle', 'electric_scooter'):
            with self.subTest(kind=kind):
                comparison, receipts = self.pair(kind)
                with patch.object(MODULE, 'audit', return_value=comparison), patch.object(
                        MODULE, 'electric_delivery_audit') as individual:
                    with self.assertRaisesRegex(ValueError, 'requires --reviewed'):
                        MODULE.audit_cli('walk', 'ride', kind, reviewed=False)
                    individual.assert_not_called()
                with patch.object(MODULE, 'audit', return_value={
                        **comparison, 'diagnostic_fixture': True}):
                    self.assertTrue(MODULE.audit_cli('walk', 'ride', kind,
                                                      reviewed=False)['diagnostic_fixture'])
                with patch.object(MODULE, 'audit', return_value=comparison), patch.object(
                        MODULE, 'electric_delivery_audit', side_effect=receipts) as individual:
                    self.assertTrue(MODULE.audit_cli('walk', 'ride', kind,
                                                     reviewed=True)['passed'])
                    self.assertEqual(individual.call_count, 2)


if __name__ == '__main__':
    unittest.main()
