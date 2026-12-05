"""Saved bicycle result claims must agree with the independent source meter."""
import copy
from pathlib import Path
import unittest

from delivery_audit import check_reported_measurements
from measure import measure


class DeliveryResultBindingTests(unittest.TestCase):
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
