"""Source continuity checks for the saved electric sidewalk meter."""
import json
from pathlib import Path
import tempfile
import unittest

from measure import measure


SCRATCH = Path(__file__).resolve().parents[4] / '.runtime-work'
CAMERAS = ('overview', 'approach', 'reference_corner', 'driver_reference')


class ElectricMeasureContinuityTests(unittest.TestCase):
    def test_original_pose_frame_sequence_and_time_join(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temporary:
            root = Path(temporary)
            poses = root / 'poses.jsonl'
            frames = root / 'frames.jsonl'
            context = root / 'context.json'
            context.write_text(json.dumps({
                'street_name': 'Fremont Street', 'west_boundary': 'Main Street',
                'east_boundary': 'Seventh Street',
                'native_sidewalk_survey': [{'lane_id': -2}],
                'sidewalk_xy_m': [[-60, -6.5], [60, -6.5], [60, -3.5], [-60, -3.5]],
                'sign_text': 'NO BICYCLES, ELECTRIC BICYCLES OR ELECTRIC SCOOTERS ON SIDEWALK',
                'sign_id': '100', 'native_sign_survey': {'id': '100'},
                'rider_class': 'electric_scooter',
                'blueprint_id': 'vehicle.reviewed.escooter',
                'controlled_behavior': 'walk_cycle',
                'electric_original_operator_required': True,
                'operator_actor_id': 43,
                'operator_blueprint_id': 'walker.pedestrian.0001',
                'dismounted_association_max_separation_m': 1.5,
            }) + '\n')
            rows = []
            mapping = []
            for index in range(600):
                native_frame = 1000 + index
                rows.append({'video_frame': index, 'native_frame': native_frame,
                             'rider_actor_id': 42,
                             'time_s': index / 20, 'machine_class': 'electric_scooter',
                             'rider_blueprint_id': 'vehicle.reviewed.escooter',
                             'rider_xy_m': [index / 20, -5], 'velocity_xy_mps': [1, 0],
                             'mounted_posture': 'unverified', 'operator_actor_id': 43,
                             'operator_blueprint_id': 'walker.pedestrian.0001',
                             'operator_xy_m': [index / 20, -5],
                             'operator_velocity_xy_mps': [1, 0]})
                mapping.append({'video_frame': index, 'native_frame': native_frame,
                                'carla_frame': native_frame,
                                'time_s': index / 20,
                                'camera_native_frames': {name: native_frame for name in CAMERAS}})

            def write():
                poses.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                frames.write_text(''.join(json.dumps(row) + '\n' for row in mapping))

            write()
            self.assertEqual(measure(poses, context, frames)['frames'], 600)
            rows[311]['native_frame'] += 1
            mapping[311]['native_frame'] += 1
            mapping[311]['camera_native_frames'] = {
                name: mapping[311]['native_frame'] for name in CAMERAS}
            write()
            with self.assertRaisesRegex(ValueError, 'nonconsecutive Native frame'):
                measure(poses, context, frames)
            rows[311]['native_frame'] -= 1
            mapping[311]['native_frame'] -= 1
            mapping[311]['camera_native_frames'] = {name: 1311 for name in CAMERAS}
            for value in (float('nan'), True):
                with self.subTest(value=value):
                    rows[311]['time_s'] = value
                    mapping[311]['time_s'] = value
                    write()
                    with self.assertRaisesRegex(ValueError, '20 Hz timing'):
                        measure(poses, context, frames)
            rows[311]['time_s'] = 311 / 20
            mapping[311]['time_s'] = float('inf')
            write()
            with self.assertRaisesRegex(ValueError, 'pose/frame map source join'):
                measure(poses, context, frames)
            mapping[311]['time_s'] = 311 / 20
            write()
            original_context = json.loads(context.read_text())
            for polygon in (None, [[0, 0], [1, 1]],
                            [[0, 0], [1, 1], [2, 2]],
                            [[0, 0], [1, float('nan')], [1, 0]],
                            [[0, 0], [True, 1], [1, 0]]):
                with self.subTest(polygon=polygon):
                    changed = dict(original_context, sidewalk_xy_m=polygon)
                    context.write_text(json.dumps(changed) + '\n')
                    with self.assertRaisesRegex(ValueError,
                                                'Native sidewalk geometry source missing'):
                        measure(poses, context, frames)
            for bad_limit in (True, 0, float('nan'), '1.5', 1.6):
                with self.subTest(association_limit=bad_limit):
                    changed = dict(original_context,
                                   dismounted_association_max_separation_m=bad_limit)
                    context.write_text(json.dumps(changed) + '\n')
                    with self.assertRaisesRegex(ValueError,
                                                'dismounted operator association plan missing'):
                        measure(poses, context, frames)


if __name__ == '__main__':
    unittest.main()
