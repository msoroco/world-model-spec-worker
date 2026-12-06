"""Original comparisons reject a swapped case or contradictory request."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import electric_delivery_audit
from delivery_audit import check_saved_measurements
from original_comparison_audit import (AID, ROOT, compare,
                                       selected_candidate_source,
                                       selected_capture_source, verify_measured_values)
from measure_sidewalk import measure
from test_saved import write_fixture


def attempt(suffix, signal, pause):
    config = {
        'case_id': AID + '__' + suffix,
        'signal_frame': 80 if signal else None,
        'pause_window_frames': [80, 110] if pause else [0, 0],
        'target_request': {'signal_requested': signal, 'pause_requested': pause},
    }
    measured = {
        'first_footprint_overlap_frame': 300,
        'first_full_ahead_frame': 400,
        'first_rider_pause_frame': 80 if pause else None,
        'first_microphone_pulse_video_frame_approx': 80 if signal else None,
        'pulse_precedes_overlap_with_engineering_margin': signal,
    }
    def rider_x(frame):
        return float(frame if not pause or frame < 80 else
                     80 if frame < 85 else frame - 4)
    return {
        'config': config,
        'result': {'measured_values': measured},
        'review': {key: True for key in (
            'device_class_reviewed', 'sidewalk_context_reviewed',
            'pedestrian_identity_reviewed', 'microphone_placement_reviewed')},
        'road_sha256': 'road', 'map': {'lane_id': -2},
        'actors': [{'video_frame': frame,
                    'rider_xyz_m': [rider_x(frame), 0.0, 0.0],
                    'rider_velocity_xyz_mps': [0.0, 0.0, 0.0] if
                    pause and 80 <= frame < 85 else [1.0, 0.0, 0.0],
                    'pedestrian_velocity_xyz_mps': [0.0, 0.0, 0.0],
                    'pedestrian_xyz_m': [100.0, 0.0, 0.0],
                    'rider_yaw_deg': 0.0, 'pedestrian_yaw_deg': 0.0,
                    'rider_bbox_extent_xyz_m': [1.0, 0.4, 0.8],
                    'pedestrian_bbox_extent_xyz_m': [0.3, 0.3, 0.9]}
                   for frame in range(600)],
        'source_result_sha256': suffix, 'delivery_receipt_sha256': suffix,
    }


class OriginalComparisonBranchTests(unittest.TestCase):
    def test_selected_config_matches_hashed_construction_options(self):
        manifest = json.loads((ROOT / 'execution-manifest.json').read_text())
        for case in manifest['cases']:
            for candidate in (case, *case['candidates']):
                construction = json.loads((ROOT / candidate['construction']).read_text())
                config = json.loads(next(file['content'] for file in construction['files']
                                         if file['path'] == 'config.json'))
                with self.subTest(case=case['case_id'], candidate=candidate.get('id')):
                    options = selected_candidate_source(config)
                    self.assertIn(candidate.get('id', 'primary'), [item[0] for item in options])
                    forged = copy.deepcopy(config)
                    forged['signal_frame'] = 123
                    with self.assertRaisesRegex(ValueError, 'differs from selected construction'):
                        selected_candidate_source(forged)

    def test_selected_pair_rejects_different_candidate_options(self):
        a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
        a['selected_candidate_options'] = (('primary', 'source-a'),)
        b['selected_candidate_options'] = (('fallback2', 'source-b'),)
        with self.assertRaisesRegex(ValueError, 'fixed selected candidate options differ'):
            compare('signal', a, b)

    def test_capture_seal_resolves_identical_selected_configs(self):
        manifest = json.loads((ROOT / 'execution-manifest.json').read_text())
        scratch = ROOT.parents[1] / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        for case in manifest['cases']:
            for candidate in (case, *case['candidates']):
                construction = (ROOT / candidate['construction']).read_bytes()
                config = json.loads(next(file['content'] for file in
                                         json.loads(construction)['files']
                                         if file['path'] == 'config.json'))
                with self.subTest(case=case['case_id'], candidate=candidate.get('id')):
                    with tempfile.TemporaryDirectory(dir=scratch) as folder:
                        attempt_root = Path(folder)
                        (attempt_root / 'construction.json').write_bytes(construction)
                        seal = {'format': 'worker-sealed-capture',
                                'provenance_kind': 'native', 'diagnostic_fixture': False,
                                'native_revision': {'construction_sha256':
                                                    candidate['construction_sha256']}}
                        (attempt_root / 'capture-seal.json').write_text(json.dumps(seal) + '\n')
                        selected = selected_capture_source(attempt_root, config)
                        self.assertEqual(selected[0], candidate.get('id', 'primary'))
                        seal['native_revision']['construction_sha256'] = '0' * 64
                        (attempt_root / 'capture-seal.json').write_text(json.dumps(seal) + '\n')
                        with self.assertRaisesRegex(ValueError, 'captured construction seal differs'):
                            selected_capture_source(attempt_root, config)
                        changed = construction + b' '
                        (attempt_root / 'construction.json').write_bytes(changed)
                        seal['native_revision']['construction_sha256'] = hashlib.sha256(
                            changed).hexdigest()
                        (attempt_root / 'capture-seal.json').write_text(json.dumps(seal) + '\n')
                        with self.assertRaisesRegex(ValueError, 'differs from selected construction'):
                            selected_capture_source(attempt_root, config)

    def test_individual_selected_receipt_recomputes_saved_meter(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            root = Path(folder)
            write_fixture(root)
            reported = measure(root)
            self.assertEqual(check_saved_measurements(root, reported), reported)
            changed = copy.deepcopy(reported)
            changed['first_footprint_overlap_frame'] = 1
            with self.assertRaisesRegex(ValueError, 'differ from saved sources'):
                check_saved_measurements(root, changed)

    def test_individual_electric_receipt_recomputes_saved_meter(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            root = Path(folder)
            write_fixture(root)
            measured = measure(root)
            result = {'measured_values': measured}
            (root / 'result.json').write_text(json.dumps(result) + '\n')
            args = SimpleNamespace(attempt=str(root), case='source-shaped-test',
                                   review='unused', output=str(root / 'audit.json'))
            with mock.patch.object(electric_delivery_audit, 'validate', return_value={}), \
                    mock.patch.object(electric_delivery_audit, 'snapshot_electric_sources',
                                      return_value={}), \
                    mock.patch.object(electric_delivery_audit, 'verify_electric_source_snapshot'), \
                    mock.patch.object(electric_delivery_audit, 'base_audit',
                                      return_value={'passed': True,
                                                    'auditor_sha256': 'source-shaped-test'}):
                self.assertTrue(electric_delivery_audit.audit(args)['passed'])
                changed = copy.deepcopy(result)
                changed['measured_values']['first_footprint_overlap_frame'] = 1
                (root / 'result.json').write_text(json.dumps(changed) + '\n')
                with self.assertRaisesRegex(ValueError, 'differ from saved sources'):
                    electric_delivery_audit.audit(args)

    def test_reported_measurements_are_recomputed_from_sources(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            root = Path(folder)
            write_fixture(root)
            reported = measure(root)
            self.assertEqual(verify_measured_values(root, reported), reported)
            changed = copy.deepcopy(reported)
            changed['pulse_precedes_overlap_with_engineering_margin'] = not changed[
                'pulse_precedes_overlap_with_engineering_margin']
            with self.assertRaisesRegex(ValueError, 'differ from saved sources'):
                verify_measured_values(root, changed)

    def test_signal_pair_and_wrong_binding(self):
        a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
        self.assertTrue(compare('signal', a, b)['passed'])
        for key, value in (('case_id', AID + '__probe_c'),
                           ('target_request', {'signal_requested': True,
                                               'pause_requested': True})):
            bad = copy.deepcopy(b)
            bad['config'][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'selected probe branch'):
                compare('signal', a, bad)

    def test_yield_pair_and_wrong_branch(self):
        a, c = attempt('probe_a', True, True), attempt('probe_c', True, False)
        self.assertTrue(compare('yield', a, c)['passed'])
        bad = copy.deepcopy(c)
        bad['config']['pause_window_frames'] = [80, 110]
        with self.assertRaisesRegex(ValueError, 'selected probe branch'):
            compare('yield', a, bad)

    def test_original_requests_match_selected_construction_timings(self):
        a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
        self.assertTrue(compare('signal', a, b)['passed'])
        for item, key, value in ((a, 'signal_frame', 100),
                                 (b, 'pause_window_frames', [200, 250])):
            changed = copy.deepcopy(item)
            changed['config'][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(
                    ValueError, 'request differs from selected construction'):
                compare('signal', changed if item is a else a,
                        changed if item is b else b)
        a['config']['pause_window_frames'] = [80, 100]
        b['config']['pause_window_frames'] = [80, 100]
        self.assertTrue(compare('signal', a, b)['passed'])
        c = attempt('probe_c', True, False)
        c['config']['signal_frame'] = 60
        with self.assertRaisesRegex(ValueError, 'changed fixed request'):
            compare('yield', a, c)
        a['config']['signal_frame'] = 60
        with self.assertRaisesRegex(ValueError, 'request differs from selected construction'):
            compare('yield', a, c)

    def test_requested_yield_pause_must_be_inside_source_window(self):
        for pair, suffix in (('signal', 'probe_a'), ('signal', 'probe_b'),
                             ('yield', 'probe_a')):
            for frame in (0, 79, 110, True):
                a = attempt('probe_a', True, True)
                b = attempt('probe_b', False, True) if pair == 'signal' else (
                    attempt('probe_c', True, False))
                changed = a if suffix == 'probe_a' else b
                changed['result']['measured_values']['first_rider_pause_frame'] = frame
                with self.subTest(pair=pair, suffix=suffix, frame=frame), self.assertRaisesRegex(
                        ValueError, 'yield pause outside requested source window'):
                    compare(pair, a, b)

    def test_requested_yield_pause_requires_five_saved_stationary_samples(self):
        for frame in range(80, 85):
            a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
            a['actors'][frame]['rider_velocity_xyz_mps'] = [0.1, 0.0, 0.0]
            with self.subTest(frame=frame), self.assertRaisesRegex(
                    ValueError, 'lacks sustained source evidence'):
                compare('signal', a, b)
        a, c = attempt('probe_a', True, True), attempt('probe_c', True, False)
        a['actors'][82].pop('rider_velocity_xyz_mps')
        with self.assertRaisesRegex(ValueError, 'lacks sustained source evidence'):
            compare('yield', a, c)

    def test_requested_yield_pause_precedes_pedestrian_overlap(self):
        a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
        self.assertTrue(compare('signal', a, b)['passed'])
        for overlap in (None, 84, True):
            changed = copy.deepcopy(b)
            changed['result']['measured_values']['first_footprint_overlap_frame'] = overlap
            with self.subTest(overlap=overlap), self.assertRaisesRegex(
                    ValueError, 'does not precede pedestrian overlap'):
                compare('signal', a, changed)
        a, c = attempt('probe_a', True, True), attempt('probe_c', True, False)
        a['result']['measured_values']['first_footprint_overlap_frame'] = 83
        with self.assertRaisesRegex(ValueError, 'does not precede pedestrian overlap'):
            compare('yield', a, c)

    def test_stationary_yield_velocity_must_match_saved_position(self):
        for pair in ('signal', 'yield'):
            a = attempt('probe_a', True, True)
            b = attempt('probe_b', False, True) if pair == 'signal' else (
                attempt('probe_c', True, False))
            self.assertTrue(compare(pair, a, b)['passed'])
            a['actors'][82]['rider_xyz_m'][0] += 0.1
            with self.subTest(pair=pair), self.assertRaisesRegex(
                    ValueError, 'position moves despite stationary velocity'):
                compare(pair, a, b)

    def test_original_pair_rejects_changed_heading_and_footprint(self):
        a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
        self.assertTrue(compare('signal', a, b)['passed'])
        changed = copy.deepcopy(b)
        changed['actors'][100]['pedestrian_yaw_deg'] = 25.0
        with self.assertRaisesRegex(ValueError, 'actor heading differs'):
            compare('signal', a, changed)
        changed = copy.deepcopy(b)
        changed['actors'][100]['pedestrian_bbox_extent_xyz_m'][0] += 0.2
        with self.assertRaisesRegex(ValueError, 'actor footprint differs'):
            compare('signal', a, changed)
        changed = copy.deepcopy(b)
        changed['actors'][20]['rider_yaw_deg'] = 25.0
        with self.assertRaisesRegex(ValueError, 'actor heading differs'):
            compare('signal', a, changed)
        changed = copy.deepcopy(b)
        changed['actors'][20]['rider_bbox_extent_xyz_m'][0] += 0.2
        with self.assertRaisesRegex(ValueError, 'actor footprint differs'):
            compare('signal', a, changed)
        for frame, actor in ((100, 'pedestrian'), (20, 'rider')):
            changed = copy.deepcopy(b)
            changed['actors'][frame][actor + '_bbox_center_xyz_m'] = [0.2, 0.0, 0.0]
            with self.subTest(actor=actor), self.assertRaisesRegex(
                    ValueError, 'actor footprint center differs'):
                compare('signal', a, changed)
        wrapped = copy.deepcopy(b)
        wrapped['actors'][20]['rider_yaw_deg'] = 359.0
        self.assertTrue(compare('signal', a, wrapped)['passed'])

    def test_changed_original_actor_geometry(self):
        a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
        for frame, actor, expected in ((0, 'rider_xyz_m', 'start geometry'),
                                       (0, 'pedestrian_xyz_m', 'start geometry'),
                                       (300, 'pedestrian_xyz_m', 'pedestrian path'),
                                       (40, 'rider_xyz_m', 'shared rider approach')):
            bad = copy.deepcopy(b)
            bad['actors'][frame][actor][0] += 2.0
            with self.subTest(frame=frame, actor=actor), self.assertRaisesRegex(ValueError, expected):
                compare('signal', a, bad)

    def test_fixed_original_velocities_reject_saved_readback_drift(self):
        a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
        self.assertTrue(compare('signal', a, b)['passed'])
        for frame, key, expected in (
                (40, 'rider_velocity_xyz_mps', 'shared rider approach velocity'),
                (100, 'pedestrian_velocity_xyz_mps', 'pedestrian velocity')):
            bad = copy.deepcopy(b)
            bad['actors'][frame][key] = [2.0, 0.0, 0.0]
            with self.subTest(frame=frame, key=key), self.assertRaisesRegex(ValueError, expected):
                compare('signal', a, bad)

    def test_pulse_must_precede_pass_with_margin(self):
        a, b = attempt('probe_a', True, True), attempt('probe_b', False, True)
        a['result']['measured_values']['pulse_precedes_overlap_with_engineering_margin'] = False
        with self.assertRaisesRegex(ValueError, 'audible signal timing contrast'):
            compare('signal', a, b)
        a, c = attempt('probe_a', True, True), attempt('probe_c', True, False)
        c['result']['measured_values']['pulse_precedes_overlap_with_engineering_margin'] = False
        with self.assertRaisesRegex(ValueError, 'audible signal timing contrast'):
            compare('yield', a, c)


if __name__ == '__main__':
    unittest.main()
