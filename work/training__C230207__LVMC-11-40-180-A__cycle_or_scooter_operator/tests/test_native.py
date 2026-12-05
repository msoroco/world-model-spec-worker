import unittest
from geometry import SIGN_NAME, check as geometry_check, open_drive
from runner import (behavior_plan, bicycle_blueprint, camera_bytes,
                    check as runner_check, cleanup_native_attempt, survey,
                    spawn_mounted_operator, validate_camera_plan, verify_spawned_actor)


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
