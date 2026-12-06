"""Saved bicycle result claims must agree with the independent source meter."""
import copy
from pathlib import Path
import unittest

from delivery_audit import (check_observed_behavior, check_reported_measurements,
                            check_original_full_footprint)
from measure import measure


class DeliveryResultBindingTests(unittest.TestCase):
    def test_original_delivery_requires_moving_full_footprint(self):
        root = Path(__file__).resolve().parents[2] / 'diagnostic-source/walk_cycle'
        observed = measure(root / 'bicycle-poses.jsonl',
                           root / 'restriction-context.json',
                           root / 'video_frames.jsonl')
        self.assertGreater(observed['full_footprint_moving_sidewalk_frames'], 0)
        self.assertIsNone(check_original_full_footprint(observed))
        for value in (0, None, True):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'full footprint absent'):
                    check_original_full_footprint(dict(
                        observed, full_footprint_moving_sidewalk_frames=value))

    def test_original_behavior_requires_complete_matching_posture_source(self):
        mounted = {'moving_sidewalk_frames': 80,
                   'mounted_moving_sidewalk_frames': 80,
                   'dismounted_moving_sidewalk_frames': 0,
                   'posture_unverified_frames': 0}
        self.assertIsNone(check_observed_behavior(mounted, 'mounted_sidewalk'))
        walking = dict(mounted, mounted_moving_sidewalk_frames=0,
                       dismounted_moving_sidewalk_frames=80)
        self.assertIsNone(check_observed_behavior(walking, 'walk_cycle'))
        with self.assertRaisesRegex(ValueError, 'mounted behavior not observed'):
            check_observed_behavior(walking, 'mounted_sidewalk')
        with self.assertRaisesRegex(ValueError, 'walking behavior not observed'):
            check_observed_behavior(mounted, 'walk_cycle')
        for changed in (dict(mounted, posture_unverified_frames=1),
                        dict(mounted, mounted_moving_sidewalk_frames=79),
                        dict(mounted, moving_sidewalk_frames=0)):
            with self.assertRaisesRegex(ValueError, 'posture source incomplete'):
                check_observed_behavior(changed, 'mounted_sidewalk')

    def test_reported_original_counts_match_saved_pose_and_frame_sources(self):
        root = Path(__file__).resolve().parents[2] / 'diagnostic-source/walk_cycle'
        observed = measure(root / 'bicycle-poses.jsonl',
                           root / 'restriction-context.json',
                           root / 'video_frames.jsonl')
        self.assertIsNone(check_reported_measurements(
            {'measured_values': observed}, observed))
        changed = copy.deepcopy(observed)
        changed['mounted_moving_sidewalk_frames'] += 1
        with self.assertRaisesRegex(ValueError, 'differ from saved sources'):
            check_reported_measurements({'measured_values': changed}, observed)
        with self.assertRaisesRegex(ValueError, 'differ from saved sources'):
            check_reported_measurements({}, observed)
