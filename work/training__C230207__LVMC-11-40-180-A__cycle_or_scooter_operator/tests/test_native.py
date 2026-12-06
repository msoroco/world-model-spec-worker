import unittest
import json
from pathlib import Path
import tempfile
from geometry import SIGN_NAME, check as geometry_check, open_drive
from measure import measure, full_footprint_inside
from runner import (behavior_plan, bicycle_blueprint, camera_bytes,
                    check as runner_check, cleanup_native_attempt, survey,
                    spawn_mounted_operator, validate_camera_plan, verify_spawned_actor,
                    operator_posture_readback, verify_native_clock,
                    bicycle_box_readback)


class FakeCarla:
    class AttachmentType:
        Rigid = 'rigid'

    class LaneType:
        Sidewalk = 'sidewalk'

    class Location:
        def __init__(self, x, y, z):
            self.x, self.y, self.z = x, y, z

    class Rotation:
        def __init__(self, yaw):
            self.yaw = yaw

    class Transform:
        def __init__(self, location, rotation):
            self.location, self.rotation = location, rotation


class FakeWaypoint:
    def __init__(self, x, y, lane_id):
        self.road_id = 1
        self.lane_id = lane_id
        self.transform = type('T', (), {'location': FakeCarla.Location(x, y, 0)})()


class FakeMap:
    def __init__(self, wrong_sign=False, wrong_lane=False):
        self.wrong_sign, self.wrong_lane = wrong_sign, wrong_lane

    def to_opendrive(self):
        return open_drive().replace(SIGN_NAME, 'SCOOTERS ONLY') if self.wrong_sign else open_drive()

    def get_waypoint(self, location, project_to_road, lane_type):
        assert lane_type == FakeCarla.LaneType.Sidewalk
        return FakeWaypoint(location.x, location.y, -1 if self.wrong_lane else -2)


class FakeWorld:
    def __init__(self, **kwargs):
        self.mapping = FakeMap(**kwargs)

    def get_map(self):
        return self.mapping


class NativeDraft(unittest.TestCase):
    def test_footprint_edge_cannot_cross_concave_sidewalk_gap(self):
        sidewalk = [[0, 0], [5, 0], [5, 5], [4, 5],
                    [4, 1], [1, 1], [1, 5], [0, 5]]
        row = {'rider_xy_m': [2.5, 2.5],
               'rider_bbox_extent_xyz_m': [2, .5, .5],
               'rider_bbox_center_xyz_m': [0, 0, 0], 'rider_yaw_deg': 0}
        self.assertFalse(full_footprint_inside(row, sidewalk))

    def test_bicycle_box_readback_and_sidewalk_edge(self):
        vector = lambda x, y, z: type('Vector', (), {'x': x, 'y': y, 'z': z})()
        bicycle = type('Bicycle', (), {'bounding_box': type('Box', (), {
            'extent': vector(.8, .35, .5),
            'location': vector(0, 0, 0)})()})()
        extent, center = bicycle_box_readback(bicycle)
        sidewalk = [[-60, -6.5], [60, -6.5], [60, -3.5], [-60, -3.5]]
        row = {'rider_xy_m': [0, -5], 'rider_bbox_extent_xyz_m': extent,
               'rider_bbox_center_xyz_m': center, 'rider_yaw_deg': 0}
        self.assertTrue(full_footprint_inside(row, sidewalk))
        row['rider_xy_m'] = [0, -3.7]
        self.assertFalse(full_footprint_inside(row, sidewalk))
        row['rider_xy_m'] = [0, -5]
        row['rider_yaw_deg'] = 90
        row['rider_bbox_center_xyz_m'] = [1.2, 0, 0]
        self.assertFalse(full_footprint_inside(row, sidewalk))
        row['rider_bbox_center_xyz_m'] = [float('nan'), 0, 0]
        with self.assertRaisesRegex(ValueError, 'bounding box'):
            full_footprint_inside(row, sidewalk)
        bicycle.bounding_box.extent = vector(float('nan'), .35, .5)
        with self.assertRaisesRegex(RuntimeError, 'bounding box'):
            bicycle_box_readback(bicycle)

    def test_original_native_clock_rejects_skips_and_drift(self):
        first_frame, first_elapsed, relative = verify_native_clock(100, 10.0, 0, None, None)
        self.assertEqual((first_frame, first_elapsed, relative), (100, 10.0, 0.0))
        self.assertAlmostEqual(verify_native_clock(101, 10.05, 1,
                                                   first_frame, first_elapsed)[2], 0.05)
        for frame, elapsed, index, error in (
                (102, 10.05, 1, 'discontinuity'),
                (101, 10.08, 1, 'discontinuity'),
                (True, 10.0, 0, 'invalid'),
                (100, float('nan'), 0, 'invalid'),
                (100, -1.0, 0, 'invalid')):
            with self.subTest(frame=frame, elapsed=elapsed, index=index):
                with self.assertRaisesRegex(RuntimeError, error):
                    verify_native_clock(frame, elapsed, index, first_frame, first_elapsed)

    def test_original_operator_posture_uses_native_parent(self):
        bicycle = type('Bicycle', (), {'id': 17})()
        operator = type('Operator', (), {'parent': bicycle})()
        self.assertEqual(operator_posture_readback(operator, bicycle, 'mounted_sidewalk'),
                         ('mounted', 17, True))
        operator.parent = None
        self.assertEqual(operator_posture_readback(operator, bicycle, 'walk_cycle'),
                         ('dismounted', None, False))
        with self.assertRaisesRegex(RuntimeError, 'posture differs'):
            operator_posture_readback(operator, bicycle, 'mounted_sidewalk')
        operator.parent = type('Other', (), {'id': 18})()
        with self.assertRaisesRegex(RuntimeError, 'posture differs'):
            operator_posture_readback(operator, bicycle, 'walk_cycle')

    def test_mounted_source_requires_actor_and_parent_on_every_frame(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            base = Path(directory)
            poses, context, frames = (base / name for name in
                ('poses.jsonl', 'context.json', 'frames.jsonl'))
            source = {'rider_class': 'human_propelled_bicycle',
                'blueprint_id': 'vehicle.bh.crossbike',
                'street_name': 'Fremont Street', 'west_boundary': 'Main Street',
                'east_boundary': 'Seventh Street', 'sign_text': SIGN_NAME,
                'sign_id': '100', 'native_sign_survey': {'id': '100'},
                'native_sidewalk_survey': [{'lane_id': -2}],
                'sidewalk_xy_m': [[-60, -6.5], [60, -6.5],
                                  [60, -3.5], [-60, -3.5]],
                'controlled_behavior': 'mounted_sidewalk',
                'operator_actor_id': 19,
                'operator_blueprint_id': 'walker.pedestrian.0001',
                'mounted_operator_attachment_verified': True}
            context.write_text(json.dumps(source) + '\n')
            rows = []
            maps = []
            for i in range(600):
                native = 1000 + i
                rows.append({'video_frame': i, 'native_frame': native,
                    'time_s': i / 20, 'rider_actor_id': 17,
                    'rider_blueprint_id': 'vehicle.bh.crossbike',
                    'machine_class': 'human_propelled_bicycle',
                    'rider_xy_m': [0, -5], 'velocity_xy_mps': [2.3, 0],
                    'rider_yaw_deg': 0,
                    'rider_bbox_extent_xyz_m': [.8, .35, .5],
                    'rider_bbox_center_xyz_m': [0, 0, 0],
                    'mounted_posture': 'unverified', 'operator_actor_id': 19,
                    'operator_blueprint_id': 'walker.pedestrian.0001',
                    'operator_parent_actor_id': 17,
                    'operator_attachment_verified': True,
                    'operator_xy_m': [0, -5],
                    'operator_velocity_xy_mps': [2.3, 0]})
                maps.append({'video_frame': i, 'native_frame': native, 'carla_frame': native, 'time_s': i / 20,
                    'camera_native_frames': {name: native for name in
                        ('overview', 'approach', 'reference_corner',
                         'driver_reference')}})
            def save():
                poses.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                frames.write_text(''.join(json.dumps(row) + '\n' for row in maps))
            save()
            self.assertTrue(measure(poses, context, frames)[
                'mounted_operator_attachment_source_complete'])
            for field, bad_value, error in (
                    ('rider_actor_id', 17.0, 'rider actor identity'),
                    ('rider_actor_id', 18, 'rider actor identity'),
                    ('operator_actor_id', 19.0, 'operator attachment'),
                    ('operator_parent_actor_id', 17.0, 'operator attachment')):
                with self.subTest(actor_field=field):
                    original = rows[311][field]
                    rows[311][field] = bad_value
                    save()
                    with self.assertRaisesRegex(ValueError, error):
                        measure(poses, context, frames)
                    rows[311][field] = original
            for field, error in (
                    ('rider_xy_m', 'original pose or velocity source missing'),
                    ('velocity_xy_mps', 'original pose or velocity source missing'),
                    ('operator_xy_m', 'original mounted operator attachment source missing'),
                    ('operator_velocity_xy_mps', 'original mounted operator attachment source missing')):
                with self.subTest(vector_field=field):
                    original = rows[311][field]
                    rows[311][field] = [True, original[1]]
                    save()
                    with self.assertRaisesRegex(ValueError, error):
                        measure(poses, context, frames)
                    rows[311][field] = original
            save()
            for field, bad_value, error in (
                    ('video_frame', 312, 'pose/frame map source join'),
                    ('video_frame', 311.0, 'pose/frame map source join'),
                    ('native_frame', 1311.0, 'pose/frame map source join'),
                    ('carla_frame', 1312, 'pose/frame map source join'),
                    ('carla_frame', 1311.0, 'pose/frame map source join'),
                    ('camera_native_frames',
                     {**maps[311]['camera_native_frames'], 'overview': 1311.0},
                     'four source camera frame join')):
                with self.subTest(map_field=field):
                    original = maps[311][field]
                    maps[311][field] = bad_value
                    save()
                    with self.assertRaisesRegex(ValueError, error):
                        measure(poses, context, frames)
                    maps[311][field] = original
            save()
            source['operator_actor_id'] = 19.0
            context.write_text(json.dumps(source) + '\n')
            with self.assertRaisesRegex(ValueError, 'mounted operator attachment source'):
                measure(poses, context, frames)
            source['operator_actor_id'] = 19
            context.write_text(json.dumps(source) + '\n')
            for bad_limit in (True, 0, float('nan'), '1.5', 1.6):
                with self.subTest(association_limit=bad_limit):
                    changed = dict(source,
                                   controlled_behavior='walk_cycle',
                                   dismounted_association_max_separation_m=bad_limit)
                    context.write_text(json.dumps(changed) + '\n')
                    with self.assertRaisesRegex(ValueError,
                                                'dismounted operator association plan missing'):
                        measure(poses, context, frames)
            context.write_text(json.dumps(source) + '\n')
            for frame_index, bad_frame in ((0, False), (1, True),
                                           (0, 0.0), (1, 1.0)):
                with self.subTest(video_frame=bad_frame):
                    rows[frame_index]['video_frame'] = bad_frame
                    save()
                    with self.assertRaisesRegex(ValueError,
                                                'missing original 600-frame source'):
                        measure(poses, context, frames)
                    rows[frame_index]['video_frame'] = frame_index
            save()
            original_poses = poses.read_text()
            original_frames = frames.read_text()
            original_context = context.read_text()
            for target, original, duplicate in (
                    (poses, original_poses, '"native_frame":999,'),
                    (frames, original_frames, '"time_s":999,'),
                    (context, original_context, '"sign_id":"other",')):
                target.write_text(original.replace('{', '{' + duplicate, 1))
                with self.assertRaisesRegex(ValueError,
                                            'Duplicate saved sidewalk source field'):
                    measure(poses, context, frames)
                target.write_text(original)
            rows[311]['native_frame'] += 1
            maps[311]['native_frame'] += 1
            maps[311]['camera_native_frames'] = {
                name: maps[311]['native_frame'] for name in maps[311]['camera_native_frames']}
            save()
            with self.assertRaisesRegex(ValueError, 'nonconsecutive Native frame'):
                measure(poses, context, frames)
            rows[311]['native_frame'] -= 1
            maps[311]['native_frame'] -= 1
            maps[311]['camera_native_frames'] = {
                name: maps[311]['native_frame'] for name in maps[311]['camera_native_frames']}
            for bad_time in (float('nan'), True):
                with self.subTest(time_s=bad_time):
                    rows[311]['time_s'] = bad_time
                    save()
                    with self.assertRaisesRegex(ValueError, '20 Hz timing'):
                        measure(poses, context, frames)
            rows[311]['time_s'] = 311 / 20
            rows[311]['time_s'] += .002
            maps[311]['time_s'] += .002
            save()
            with self.assertRaisesRegex(ValueError, '20 Hz timing'):
                measure(poses, context, frames)
            rows[311]['time_s'] = 311 / 20
            maps[311]['time_s'] = 311 / 20
            maps[311]['time_s'] = float('inf')
            save()
            with self.assertRaisesRegex(ValueError, 'pose/frame map source join'):
                measure(poses, context, frames)
            maps[311]['time_s'] = 311 / 20 + .002
            save()
            with self.assertRaisesRegex(ValueError, 'pose/frame map source join'):
                measure(poses, context, frames)
            maps[311]['time_s'] = 311 / 20
            save()
            original_polygon = source['sidewalk_xy_m']
            for polygon in (None, [[0, 0], [1, 1]],
                            [[0, 0], [1, 1], [2, 2]],
                            [[0, 0], [1, float('nan')], [1, 0]],
                            [[0, 0], [True, 1], [1, 0]],
                            [[0, 0], [4, 4], [0, 4], [4, 0], [5, -1]],
                            [[0, 0], [4, 0], [4, 4], [0, 4], [4, 0]]):
                with self.subTest(polygon=polygon):
                    source['sidewalk_xy_m'] = polygon
                    context.write_text(json.dumps(source) + '\n')
                    with self.assertRaisesRegex(ValueError,
                                                'Native sidewalk geometry source missing'):
                        measure(poses, context, frames)
            source['sidewalk_xy_m'] = original_polygon
            source.pop('mounted_operator_attachment_verified')
            context.write_text(json.dumps(source) + '\n')
            with self.assertRaisesRegex(ValueError, 'mounted operator attachment source missing'):
                measure(poses, context, frames)
            source['mounted_operator_attachment_verified'] = True
            context.write_text(json.dumps(source) + '\n')
            rows[311]['operator_parent_actor_id'] = 18
            save()
            with self.assertRaisesRegex(ValueError, 'original mounted operator attachment source missing'):
                measure(poses, context, frames)

    def test_spawned_actor_identity_and_role(self):
        blueprint = type('Blueprint', (), {'id': 'vehicle.bh.crossbike'})()
        actor = type('Actor', (), {'type_id': blueprint.id, 'parent': None,
                                   'attributes': {'role_name': 'c230207_human_bicycle_subject'}})()
        verify_spawned_actor(actor, blueprint, 'bicycle', 'c230207_human_bicycle_subject')
        with self.assertRaisesRegex(RuntimeError, 'identity readback failed'):
            verify_spawned_actor(None, blueprint, 'bicycle', 'c230207_human_bicycle_subject')
        actor.type_id = 'vehicle.other'
        with self.assertRaisesRegex(RuntimeError, 'identity readback failed'):
            verify_spawned_actor(actor, blueprint, 'bicycle', 'c230207_human_bicycle_subject')
        actor.type_id = blueprint.id
        actor.parent = object()
        with self.assertRaisesRegex(RuntimeError, 'identity readback failed'):
            verify_spawned_actor(actor, blueprint, 'bicycle', 'c230207_human_bicycle_subject')
        actor.parent = None
        actor.attributes['role_name'] = 'wrong'
        with self.assertRaisesRegex(RuntimeError, 'role readback failed'):
            verify_spawned_actor(actor, blueprint, 'bicycle', 'c230207_human_bicycle_subject')

    def test_mounted_operator_attachment_and_readback(self):
        bicycle = type('Bicycle', (), {'id': 17})()
        blueprint = type('Blueprint', (), {'id': 'walker.pedestrian.0001'})()
        actor = type('Actor', (), {'type_id': blueprint.id, 'parent': bicycle,
                                   'attributes': {'role_name': 'c230207_mounted_operator'}})()
        class World:
            def spawn_actor(self, bp, transform, **kwargs):
                self.call = (bp, transform, kwargs)
                return actor
        world = World()
        self.assertIs(spawn_mounted_operator(world, FakeCarla, blueprint, bicycle,
                                             [0, 0, 0.8]), actor)
        self.assertIs(world.call[0], blueprint)
        self.assertEqual(world.call[1].location.z, 0.8)
        self.assertIs(world.call[2]['attach_to'], bicycle)
        self.assertEqual(world.call[2]['attachment_type'], FakeCarla.AttachmentType.Rigid)
        verify_spawned_actor(actor, blueprint, 'mounted walker',
                             'c230207_mounted_operator', expected_parent=bicycle)
        actor.parent = type('Other', (), {'id': 18})()
        with self.assertRaisesRegex(RuntimeError, 'identity readback failed'):
            verify_spawned_actor(actor, blueprint, 'mounted walker',
                                 'c230207_mounted_operator', expected_parent=bicycle)

    def test_original_camera_profile_and_payload(self):
        profile = [{'name': name, 'width': width, 'height': height, 'fov_deg': 75}
                   for name, width, height, *_ in __import__('runner').CAMERAS]
        validate_camera_plan({'cameras': profile})
        with self.assertRaisesRegex(ValueError, 'camera profile'):
            validate_camera_plan({'cameras': [{**profile[0], 'fov_deg': 85},
                                               *profile[1:]]})
        with self.assertRaisesRegex(ValueError, 'camera profile'):
            validate_camera_plan({'cameras': list(reversed(profile))})
        image = type('Image', (), {'frame': 17, 'width': 2, 'height': 3,
                                   'raw_data': bytes(24)})()
        self.assertEqual(camera_bytes(image, 'overview', 17, 2, 3), bytes(24))
        for field, value in [('frame', 18), ('width', 3), ('height', 4)]:
            setattr(image, field, value)
            with self.assertRaisesRegex(RuntimeError, 'frame or dimensions'):
                camera_bytes(image, 'overview', 17, 2, 3)
            setattr(image, field, {'frame': 17, 'width': 2, 'height': 3}[field])
        image.raw_data = bytes(23)
        with self.assertRaisesRegex(RuntimeError, 'BGRA payload'):
            camera_bytes(image, 'overview', 17, 2, 3)
        image.raw_data = bytes(25)
        with self.assertRaisesRegex(RuntimeError, 'BGRA payload'):
            camera_bytes(image, 'overview', 17, 2, 3)

    def test_cleanup_restores_world_after_capture_close_error(self):
        events = []
        class BrokenCapture:
            def close(self, confirmed):
                events.append('close')
                raise OSError('capture close failed')
        class Encoder:
            def poll(self):
                return None
            def kill(self):
                events.append('kill')
            def wait(self):
                events.append('wait')
        class Actor:
            def destroy(self):
                events.append('destroy')
        def restore(client, saved):
            events.append('restore')
            return {'restored': True}
        def seal(*args, **kwargs):
            events.append('seal')
        with self.assertRaisesRegex(RuntimeError, 'cleanup failed'):
            cleanup_native_attempt(BrokenCapture(), {'x': Encoder()}, [Actor()],
                                   True, object(), {}, False, {}, None,
                                   {'case_id': 'case'}, 'mounted_sidewalk', restore, seal)
        self.assertEqual(events, ['close', 'kill', 'wait', 'destroy', 'restore'])

    def test_geometry_and_plan(self):
        self.assertEqual(geometry_check()['sign_text'], SIGN_NAME)
        self.assertEqual(geometry_check()['sidewalk_lane_id'], -2)
        self.assertEqual(runner_check()['frames'], 600)
        self.assertEqual(len(runner_check()['cameras']), 4)

    def test_sign_and_sidewalk_survey(self):
        good = survey(FakeWorld(), FakeCarla)
        self.assertEqual(len(good['sidewalk']), 3)
        with self.assertRaisesRegex(RuntimeError, 'signed bicycle restriction'):
            survey(FakeWorld(wrong_sign=True), FakeCarla)
        with self.assertRaisesRegex(RuntimeError, 'governed roadway'):
            survey(FakeWorld(wrong_lane=True), FakeCarla)

    def test_controlled_dismount_plan(self):
        walk = behavior_plan('walk_cycle')
        ride = behavior_plan('mounted_sidewalk')
        self.assertEqual(walk['cycle_start_xy_m'], ride['cycle_start_xy_m'])
        self.assertEqual(walk['target_speed_mps'], ride['target_speed_mps'])
        self.assertEqual(walk['operator_start_xy_m'], [-65, -4.2])
        self.assertEqual(walk['operator_cycle_max_separation_m'], 1.5)
        self.assertIsNone(ride['operator_start_xy_m'])
        self.assertEqual(ride['operator_mount_offset_xyz_m'], [0, 0, 0.8])
        self.assertIsNone(walk['operator_mount_offset_xyz_m'])
        with self.assertRaisesRegex(ValueError, 'unknown controlled behavior'):
            behavior_plan('wrong')

    def test_source_listed_bicycle_fallback(self):
        self.assertEqual(bicycle_blueprint({}), 'vehicle.bh.crossbike')
        self.assertEqual(bicycle_blueprint({'bicycle_blueprint_id': 'vehicle.diamondback.century'}),
                         'vehicle.diamondback.century')
        with self.assertRaisesRegex(ValueError, 'source-listed ordinary bicycle'):
            bicycle_blueprint({'bicycle_blueprint_id': 'vehicle.unknown.electric_scooter'})
