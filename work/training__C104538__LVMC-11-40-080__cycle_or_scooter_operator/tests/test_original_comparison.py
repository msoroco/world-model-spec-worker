"""Source-shaped mutations for the original Native comparison gate."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'native'))
from comparison_audit import check_group


def fixture(machine):
    samples, labels = {}, {}
    for kind in ('obey', 'turn', 'dismount'):
        samples[kind] = []
        labels[kind] = []
        for i in range(600):
            samples[kind].append({
                'frame': i, 'machine_class': machine,
                'sign_id': 'c104538-no-u-turn-1',
                'road_id': 1, 'approach_lane_id': -1,
                'native_road_id': 1, 'native_lane_id': -1,
                'native_center_xy_m': [i * 0.1, 4.0],
                'native_forward_xy': [1.0, 0.0],
                'mounted': not (kind == 'dismount' and i >= 300),
                'walking_machine': kind == 'dismount' and i >= 300,
                'u_turn_active': kind != 'obey' and i >= 350})
            dismounted = kind == 'dismount' and i >= 300
            labels[kind].append({
                'frame': i, 'mounted': not dismounted,
                'walking_machine': dismounted,
                'u_turn_active': kind != 'obey' and i >= 350})
    return samples, labels


class OriginalComparisonTest(unittest.TestCase):
    def test_three_exact_classes(self):
        for machine in ('bicycle', 'electric_bicycle', 'electric_scooter'):
            with self.subTest(machine=machine):
                samples, labels = fixture(machine)
                result = check_group(machine, samples, labels)
                self.assertEqual(result['approach_frames_checked'], 221)
                self.assertEqual(result['dismount_frame'], 300)

    def test_changed_sign_rejected(self):
        samples, labels = fixture('bicycle')
        samples['turn'][100]['sign_id'] = 'different-sign'
        with self.assertRaisesRegex(ValueError, 'sign or approach'):
            check_group('bicycle', samples, labels)

    def test_changed_original_road_or_lane_rejected(self):
        for field, changed in (('native_road_id', 2), ('native_lane_id', -2)):
            with self.subTest(field=field):
                samples, labels = fixture('bicycle')
                samples['turn'][100][field] = changed
                with self.assertRaisesRegex(ValueError, 'Native approach road or lane'):
                    check_group('bicycle', samples, labels)

    def test_turn_can_change_original_lane_after_approach(self):
        samples, labels = fixture('bicycle')
        for i in range(350, 600):
            samples['turn'][i]['native_lane_id'] = 1
        self.assertEqual(check_group('bicycle', samples, labels)['approach_frames_checked'], 221)

    def test_changed_approach_pose_rejected(self):
        samples, labels = fixture('electric_bicycle')
        samples['turn'][100]['native_center_xy_m'][0] += 0.6
        with self.assertRaisesRegex(ValueError, 'approach pose'):
            check_group('electric_bicycle', samples, labels)
        samples, labels = fixture('electric_bicycle')
        samples['dismount'][100]['native_forward_xy'] = [0.0, 1.0]
        with self.assertRaisesRegex(ValueError, 'approach pose'):
            check_group('electric_bicycle', samples, labels)

    def test_posture_order_rejected(self):
        samples, labels = fixture('electric_scooter')
        labels['dismount'][350]['mounted'] = True
        with self.assertRaisesRegex(ValueError, 'rider labels'):
            check_group('electric_scooter', samples, labels)

    def test_review_label_mismatch_rejected(self):
        samples, labels = fixture('electric_scooter')
        labels['turn'][400]['u_turn_active'] = False
        with self.assertRaisesRegex(ValueError, 'rider labels'):
            check_group('electric_scooter', samples, labels)

    def test_early_behavior_rejected(self):
        for kind, change in (
            ('turn', {'u_turn_active': True}),
            ('dismount', {'mounted': False, 'walking_machine': True}),
        ):
            with self.subTest(kind=kind):
                samples, labels = fixture('electric_bicycle')
                labels[kind][100].update(change)
                samples[kind][100].update(change)
                with self.assertRaisesRegex(ValueError, 'shared approach'):
                    check_group('electric_bicycle', samples, labels)


if __name__ == '__main__':
    unittest.main()
