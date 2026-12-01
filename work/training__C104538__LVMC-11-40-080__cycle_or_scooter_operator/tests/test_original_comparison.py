"""Source-shaped mutations for the original Native comparison gate."""
import sys
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'native'))
from comparison_audit import ASSIGNMENT, audit, check_group, sha


def fixture(machine):
    samples, labels = {}, {}
    for kind in ('obey', 'turn', 'dismount'):
        samples[kind] = []
        labels[kind] = []
        for i in range(600):
            if kind == 'obey' or i <= 220:
                x, y, forward, lane = -22 + i * 0.1, 4.0, [1.0, 0.0], -1
            elif i <= 350:
                x, y, forward, lane = 0.0, 4.0, [1.0, 0.0], -1
            elif i <= 430:
                angle = math.pi / 2 - math.pi * (i - 350) / 80
                x, y = 4 * math.cos(angle), 4 * math.sin(angle)
                forward, lane = [math.sin(angle), -math.cos(angle)], (-1 if y >= 0 else 1)
            else:
                x, y, forward, lane = -(i - 430) * 0.1, -4.0, [-1.0, 0.0], 1
            samples[kind].append({
                'frame': i, 'machine_class': machine,
                'sign_id': 'c104538-no-u-turn-1',
                'road_id': 1, 'approach_lane_id': -1,
                'native_road_id': 1, 'native_lane_id': lane,
                'native_center_xy_m': [x, y],
                'x_m': x, 'y_m': y,
                'native_forward_xy': forward,
                'mounted': None, 'walking_machine': None,
                'u_turn_active': None,
                'posture_source': 'original_pixel_review_pending',
                'turn_source': 'saved_geometry_review_pending'})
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
        result = check_group('bicycle', samples, labels)
        self.assertEqual(result['native_movement']['turn']['end_lane_id'], 1)
        self.assertGreaterEqual(result['native_movement']['turn']['center_crossing_frames'], 5)

    def test_wrong_original_native_movement_rejected(self):
        for kind, field, value in (
            ('turn', 'native_lane_id', -1),
            ('obey', 'native_lane_id', 1),
        ):
            with self.subTest(kind=kind, field=field):
                samples, labels = fixture('bicycle')
                samples[kind][-1][field] = value
                with self.assertRaisesRegex(ValueError, 'Native path'):
                    check_group('bicycle', samples, labels)
        samples, labels = fixture('bicycle')
        for sample in samples['dismount'][-20:]:
            sample['native_forward_xy'] = [1.0, 0.0]
        with self.assertRaisesRegex(ValueError, 'Native path'):
            check_group('bicycle', samples, labels)

    def test_native_path_teleport_rejected(self):
        samples, labels = fixture('bicycle')
        samples['turn'][400]['native_center_xy_m'][0] += 4
        samples['turn'][400]['x_m'] += 4
        with self.assertRaisesRegex(ValueError, 'path discontinuous'):
            check_group('bicycle', samples, labels)

    def test_native_path_leaves_governed_road_rejected(self):
        samples, labels = fixture('bicycle')
        samples['turn'][400]['native_road_id'] = 2
        with self.assertRaisesRegex(ValueError, 'leaves governed road'):
            check_group('bicycle', samples, labels)

    def test_reviewed_turn_must_overlap_native_crossing(self):
        samples, labels = fixture('bicycle')
        for row in labels['turn']:
            row['u_turn_active'] = row['frame'] >= 500
        with self.assertRaisesRegex(ValueError, 'does not overlap Native crossing'):
            check_group('bicycle', samples, labels)

    def test_changed_approach_pose_rejected(self):
        samples, labels = fixture('electric_bicycle')
        samples['turn'][100]['native_center_xy_m'][0] += 0.6
        samples['turn'][100]['x_m'] += 0.6
        with self.assertRaisesRegex(ValueError, 'approach pose'):
            check_group('electric_bicycle', samples, labels)
        samples, labels = fixture('electric_bicycle')
        samples['dismount'][100]['native_forward_xy'] = [0.0, 1.0]
        with self.assertRaisesRegex(ValueError, 'approach pose'):
            check_group('electric_bicycle', samples, labels)

    def test_rider_position_native_join_rejected(self):
        samples, labels = fixture('electric_bicycle')
        samples['turn'][400]['x_m'] += 0.02
        with self.assertRaisesRegex(ValueError, 'rider position'):
            check_group('electric_bicycle', samples, labels)

    def test_posture_order_rejected(self):
        samples, labels = fixture('electric_scooter')
        labels['dismount'][350]['mounted'] = True
        with self.assertRaisesRegex(ValueError, 'mounted and walking conduct'):
            check_group('electric_scooter', samples, labels)

    def test_mutually_exclusive_rider_conduct(self):
        for kind, frame in (('obey', 400), ('turn', 400), ('dismount', 250)):
            with self.subTest(kind=kind):
                samples, labels = fixture('electric_bicycle')
                labels[kind][frame]['walking_machine'] = True
                with self.assertRaisesRegex(ValueError, 'mounted and walking conduct'):
                    check_group('electric_bicycle', samples, labels)

    def test_dismount_before_turn_must_be_mounted_until_dismount(self):
        samples, labels = fixture('bicycle')
        labels['dismount'][250]['walking_machine'] = True
        with self.assertRaisesRegex(ValueError, 'mounted and walking conduct'):
            check_group('bicycle', samples, labels)

    def test_fabricated_source_label_rejected(self):
        samples, labels = fixture('electric_scooter')
        samples['turn'][400]['u_turn_active'] = True
        with self.assertRaisesRegex(ValueError, 'rider labels'):
            check_group('electric_scooter', samples, labels)

    def test_wrong_pending_source_rejected(self):
        samples, labels = fixture('electric_scooter')
        samples['turn'][400]['posture_source'] = 'synthetic_timing_plan'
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
                with self.assertRaisesRegex(ValueError, 'shared approach'):
                    check_group('electric_bicycle', samples, labels)

    def test_three_original_attempt_source_wrapper(self):
        samples, labels = fixture('bicycle')
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work'
        with tempfile.TemporaryDirectory(dir=scratch, prefix='c104538-comparison-') as tmp:
            attempts = {}
            for kind in ('obey', 'turn', 'dismount'):
                attempt = Path(tmp) / kind
                attempt.mkdir()
                attempts[kind] = attempt
                rider = [{key: value for key, value in row.items()
                          if not key.startswith('native_')} for row in samples[kind]]
                native = [{'native_center_xy_m': row['native_center_xy_m'],
                           'native_forward_xy': row['native_forward_xy'],
                           'native_road_id': row['native_road_id'],
                           'native_lane_id': row['native_lane_id']}
                          for row in samples[kind]]
                for name, content in (
                    ('rider_native_samples.jsonl', ''.join(json.dumps(row) + '\n' for row in rider)),
                    ('native_samples.jsonl', ''.join(json.dumps(row) + '\n' for row in native)),
                    ('rider-review.jsonl', ''.join(json.dumps(row) + '\n' for row in labels[kind])),
                    ('sign-review.json', '{}\n'), ('pixel_review.jsonl', '{}\n'),
                    ('capture-seal.json', '{}\n'), ('result.json', '{}\n'),
                    ('trace.jsonl', '{}\n'), ('video_frames.jsonl', '{}\n'),
                ):
                    (attempt / name).write_text(content)
                (attempt / 'sign-review.json').write_text(json.dumps({
                    'rider_review_sha256': sha(attempt / 'rider-review.jsonl')}) + '\n')
            def review_from_sources(attempt, case):
                return {'format': 'worker-delivery-audit', 'passed': True,
                        'case_id': case,
                        'source_hashes': {name: sha(Path(attempt) / name)
                                          for name in ('trace.jsonl', 'video_frames.jsonl',
                                                       'native_samples.jsonl',
                                                       'rider_native_samples.jsonl',
                                                       'sign-review.json', 'pixel_review.jsonl')},
                        'capture_seal_sha256': sha(Path(attempt) / 'capture-seal.json')}
            retained_reviews = {kind: review_from_sources(path, ASSIGNMENT + '__' + suffix)
                                for kind, path, suffix in zip(
                                    ('obey', 'turn', 'dismount'),
                                    (attempts[k] for k in ('obey', 'turn', 'dismount')),
                                    ('controlled_1', 'controlled_2', 'controlled_3'))}
            def passing_review(attempt, case):
                return retained_reviews[Path(attempt).name]
            with patch('comparison_audit.check_sources', side_effect=passing_review):
                result = audit('bicycle', attempts)
                self.assertTrue(result['passed'])
                self.assertEqual(result['case_ids'][0], ASSIGNMENT + '__controlled_1')
                self.assertEqual(len(result['original_source_hashes']), 3)
                self.assertEqual(result['original_source_hashes']['obey']['result.json'],
                                 sha(attempts['obey'] / 'result.json'))
                (attempts['turn'] / 'rider-review.jsonl').unlink()
                with self.assertRaisesRegex(ValueError, 'Missing delivery source'):
                    audit('bicycle', attempts)
                (attempts['turn'] / 'rider-review.jsonl').write_text(''.join(
                    json.dumps(row) + '\n' for row in labels['turn']))
                rider_review_path = attempts['turn'] / 'rider-review.jsonl'
                original_review = rider_review_path.read_text()
                rider_review_path.write_text(' ' + original_review)
                with self.assertRaisesRegex(ValueError, 'rider review differs from sign review'):
                    audit('bicycle', attempts)
                rider_review_path.write_text(original_review)
                (attempts['turn'] / 'native_samples.jsonl').write_text('{}\n')
                with self.assertRaisesRegex(ValueError, 'source differs from delivery audit'):
                    audit('bicycle', attempts)
            (attempts['turn'] / 'native_samples.jsonl').write_text(''.join(
                json.dumps({'native_center_xy_m': row['native_center_xy_m'],
                            'native_forward_xy': row['native_forward_xy'],
                            'native_road_id': row['native_road_id'],
                            'native_lane_id': row['native_lane_id']}) + '\n'
                for row in samples['turn']))
            def stale_seal(attempt, case):
                review = passing_review(attempt, case)
                review['capture_seal_sha256'] = '0' * 64
                return review
            with patch('comparison_audit.check_sources', side_effect=stale_seal):
                with self.assertRaisesRegex(ValueError, 'capture seal differs'):
                    audit('bicycle', attempts)


if __name__ == '__main__':
    unittest.main()
