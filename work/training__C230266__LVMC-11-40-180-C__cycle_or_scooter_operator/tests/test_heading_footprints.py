"""Saved-source heading projection regression for conditional electric cases."""
import json
import tempfile
import unittest
from pathlib import Path

from measure_sidewalk import measure
from electric_delivery_audit import check_original_pass
from test_saved import SCRATCH, write_fixture


class HeadingFootprintTest(unittest.TestCase):
    def test_rider_already_ahead_is_not_an_overtaking_overlap(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root = Path(temp)
            write_fixture(root)
            path = root / 'sidewalk-actors.jsonl'
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            for row in rows:
                row['rider_xyz_m'][0] = row['pedestrian_xyz_m'][0] + 3.0
                row['mounted_operator_xyz_m'][0] = row['rider_xyz_m'][0]
            path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
            measured = measure(root)
            self.assertIsNone(measured['first_footprint_overlap_frame'])
            self.assertIsNone(measured['first_full_ahead_frame'])
            self.assertIsNone(measured['minimum_lateral_footprint_gap_m'])
            with self.assertRaisesRegex(ValueError, 'overtaking not observed'):
                check_original_pass(rows, measured)

    def test_local_box_center_changes_original_pass_and_gap(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root = Path(temp)
            write_fixture(root)
            straight = measure(root)
            path = root / 'sidewalk-actors.jsonl'
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            for row in rows:
                row['rider_bbox_center_xyz_m'] = [0.5, 0.3, 0]
                row['pedestrian_bbox_center_xyz_m'] = [0, 0, 0]
            path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
            shifted = measure(root)
            self.assertLess(shifted['first_footprint_overlap_frame'],
                            straight['first_footprint_overlap_frame'])
            self.assertLess(shifted['first_full_ahead_frame'],
                            straight['first_full_ahead_frame'])
            self.assertGreater(shifted['minimum_lateral_footprint_gap_m'],
                               straight['minimum_lateral_footprint_gap_m'])
            self.assertEqual(check_original_pass(rows, shifted),
                             (shifted['first_footprint_overlap_frame'],
                              shifted['first_full_ahead_frame']))

    def test_heading_changes_original_pass_and_lateral_gap(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root = Path(temp)
            write_fixture(root)
            straight = measure(root)
            path = root / 'sidewalk-actors.jsonl'
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            for row in rows:
                row['rider_yaw_deg'] = 90.0
                row['pedestrian_yaw_deg'] = 90.0
            path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
            turned = measure(root)
            self.assertGreater(turned['first_footprint_overlap_frame'],
                               straight['first_footprint_overlap_frame'])
            self.assertLess(turned['first_full_ahead_frame'],
                            straight['first_full_ahead_frame'])
            self.assertAlmostEqual(turned['minimum_lateral_footprint_gap_m'], 0.4)


if __name__ == '__main__':
    unittest.main()
