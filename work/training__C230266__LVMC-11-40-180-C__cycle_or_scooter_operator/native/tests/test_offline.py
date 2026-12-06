import json
import unittest
from pathlib import Path
from runner import (RiderPolicy, actor_bbox_center_readback, camera_bytes, check, cleanup_native_attempt,
                    select_blueprint, spawn_mounted_operator, verify_spawned_actor)
from audio_source import validate_source
import hashlib
import importlib.util
import tempfile

HERE = Path(__file__).resolve().parent.parent
SELECTED_MEASURE_SPEC = importlib.util.spec_from_file_location(
    'selected_measure_sidewalk', HERE / 'measure_sidewalk.py')
SELECTED_MEASURE = importlib.util.module_from_spec(SELECTED_MEASURE_SPEC)
SELECTED_MEASURE_SPEC.loader.exec_module(SELECTED_MEASURE)
verify_mounted_operator_source = SELECTED_MEASURE.verify_mounted_operator_source


class SidewalkOffline(unittest.TestCase):
    def test_actor_bbox_center_readback(self):
        center = type('Center', (), {'x': 0.2, 'y': -0.1, 'z': 0.3})()
        actor = type('Actor', (), {'bounding_box': type('Box', (), {'location': center})()})()
        self.assertEqual(actor_bbox_center_readback(actor), [0.2, -0.1, 0.3])
        center.y = float('nan')
        with self.assertRaisesRegex(RuntimeError, 'bounding box center invalid'):
            actor_bbox_center_readback(actor)

    def test_mounted_source_requires_distinct_actor_and_parent_per_frame(self):
        rows = [{'rider_id': 17, 'pedestrian_id': 19,
                 'rider_xyz_m': [0, -5, 1],
                 'mounted_operator_id': 23,
                 'mounted_operator_blueprint': 'walker.pedestrian.0001',
                 'mounted_operator_parent_actor_id': 17,
                 'mounted_operator_attachment_verified': True,
                 'mounted_operator_xyz_m': [0, -5, 1.8]} for _ in range(3)]
        self.assertEqual(verify_mounted_operator_source(rows), 23)
        rows[1]['mounted_operator_parent_actor_id'] = 19
        with self.assertRaisesRegex(ValueError, 'attachment source missing'):
            verify_mounted_operator_source(rows)
        rows[1]['mounted_operator_parent_actor_id'] = 17
        rows[2]['mounted_operator_attachment_verified'] = False
        with self.assertRaisesRegex(ValueError, 'attachment source missing'):
            verify_mounted_operator_source(rows)
        rows[2]['mounted_operator_attachment_verified'] = True
        rows[0]['mounted_operator_id'] = 19
        with self.assertRaisesRegex(ValueError, 'identity source missing'):
            verify_mounted_operator_source(rows)

    def test_mounted_operator_attachment_and_readback(self):
        bicycle = type('Bicycle', (), {'id': 17})()
        blueprint = type('Blueprint', (), {'id': 'walker.pedestrian.0001'})()
        operator = type('Operator', (), {'id': 19, 'type_id': blueprint.id,
            'parent': bicycle, 'attributes': {'role_name': 'c230266_mounted_operator'}})()
        class Carla:
            class AttachmentType:
                Rigid = 'rigid'
            class Location:
                def __init__(self, x, y, z):
                    self.x, self.y, self.z = x, y, z
            class Rotation:
                def __init__(self, yaw):
                    self.yaw = yaw
            class Transform:
                def __init__(self, location, rotation):
                    self.location, self.rotation = location, rotation
        class World:
            def spawn_actor(self, bp, transform, **kwargs):
                self.call = bp, transform, kwargs
                return operator
        world = World()
        self.assertIs(spawn_mounted_operator(world, Carla, blueprint, bicycle), operator)
        self.assertEqual(world.call[1].location.z, 0.8)
        self.assertIs(world.call[2]['attach_to'], bicycle)
        self.assertEqual(world.call[2]['attachment_type'], Carla.AttachmentType.Rigid)
        verify_spawned_actor(operator, blueprint, 'mounted operator',
                             'c230266_mounted_operator', expected_parent=bicycle)
        operator.parent = type('Wrong', (), {'id': 20})()
        with self.assertRaisesRegex(RuntimeError, 'identity readback failed'):
            verify_spawned_actor(operator, blueprint, 'mounted operator',
                                 'c230266_mounted_operator', expected_parent=bicycle)

    def test_original_actor_identity_readback(self):
        blueprints = [type('Blueprint', (), {'id': name})() for name in
                      ('walker.pedestrian.0040', 'walker.pedestrian.0002')]
        chosen = select_blueprint(blueprints, 'Pedestrian')
        self.assertEqual(chosen.id, 'walker.pedestrian.0002')
        with self.assertRaisesRegex(RuntimeError, 'unavailable'):
            select_blueprint([], 'Pedestrian')
        with self.assertRaisesRegex(RuntimeError, 'ambiguous'):
            select_blueprint([chosen, chosen], 'Pedestrian')
        actor = type('Actor', (), {'type_id': chosen.id, 'parent': None,
                                   'attributes': {'role_name': 'c230266_rider'}})()
        verify_spawned_actor(actor, chosen, 'bicycle', 'c230266_rider')
        actor.type_id = 'vehicle.other'
        with self.assertRaisesRegex(RuntimeError, 'identity readback failed'):
            verify_spawned_actor(actor, chosen, 'bicycle')
        actor.type_id = chosen.id
        actor.parent = object()
        with self.assertRaisesRegex(RuntimeError, 'identity readback failed'):
            verify_spawned_actor(actor, chosen, 'bicycle')
        actor.parent = None
        actor.attributes['role_name'] = 'other'
        with self.assertRaisesRegex(RuntimeError, 'role readback failed'):
            verify_spawned_actor(actor, chosen, 'bicycle', 'c230266_rider')

    def test_cleanup_restores_world_after_microphone_and_capture_errors(self):
        events = []

        class Microphone:
            def abort(self):
                events.append('abort microphone')
                raise RuntimeError('microphone failed')

        class Capture:
            def close(self, confirmed):
                events.append(('close capture', confirmed))
                raise RuntimeError('capture failed')

        class Encoder:
            def poll(self):
                return None

            def kill(self):
                events.append('kill encoder')

            def wait(self):
                events.append('wait encoder')

        class Actor:
            def stop(self):
                events.append('stop actor')

            def destroy(self):
                events.append('destroy actor')

        def restore(client, saved):
            events.append('restore world')
            return {'restored': True}

        def seal(*args, **kwargs):
            events.append('seal')

        with self.assertRaisesRegex(RuntimeError, 'attempt cleanup failed'):
            cleanup_native_attempt(Microphone(), Capture(), {'overview': Encoder()},
                                   [Actor()], True, object(), {}, {}, Path('/unused'),
                                   'case', restore, seal, lambda *args: events.append('exit'))
        self.assertEqual(events, ['abort microphone', ('close capture', False),
                                  'kill encoder', 'wait encoder', 'stop actor',
                                  'destroy actor', 'restore world'])

    def setUp(self):
        config_path = HERE / 'config.json'
        if config_path.is_file():
            self.config = json.loads(config_path.read_text())
        else:
            construction = json.loads((HERE.parent / 'construction.json').read_text())
            self.config = json.loads(next(item['content'] for item in construction['files']
                                          if item['path'] == 'config.json'))

    def test_full_duration_and_sidewalk(self):
        summary = check(self.config)
        self.assertEqual(summary['frames'], 600)
        self.assertEqual(summary['sidewalk_lane_id'], -2)
        self.assertEqual(len(summary['cameras']), 4)
        self.assertFalse(summary['native_imported'])

    def test_signal_request_timing(self):
        policy = RiderPolicy(self.config)
        requested = [i for i in range(600) if policy.request(i)['audible_signal_request']]
        self.assertEqual(requested, [] if self.config['signal_frame'] is None else [self.config['signal_frame']])
        self.assertEqual(policy.request(90)['forward_speed_mps'],
                         0 if self.config['pause_window_frames'] == [80, 110] else 1.4)
        self.assertEqual(policy.request(120)['forward_speed_mps'], 1.4)

    def test_missing_microphone_rejected(self):
        modified = dict(self.config)
        modified['pedestrian_microphone'] = {'location': 'rider_actor'}
        with self.assertRaisesRegex(ValueError, 'pedestrian location'):
            check(modified)

    def test_wrong_camera_rejected(self):
        modified = dict(self.config)
        modified['cameras'] = self.config['cameras'][:3]
        with self.assertRaisesRegex(ValueError, 'Four authored original'):
            check(modified)

    def test_original_camera_profile_and_payload(self):
        for field, value in [('width', 64), ('height', 64), ('fov_deg', 85)]:
            modified = json.loads(json.dumps(self.config))
            modified['cameras'][0][field] = value
            with self.assertRaisesRegex(ValueError, 'authored original camera profiles'):
                check(modified)
        image = type('Image', (), {'frame': 21, 'width': 2, 'height': 3,
                                   'raw_data': bytes(24)})()
        self.assertEqual(camera_bytes(image, 'overview', 21, 2, 3), bytes(24))
        for field, value in [('frame', 22), ('width', 3), ('height', 4)]:
            setattr(image, field, value)
            with self.assertRaisesRegex(RuntimeError, 'frame or dimensions'):
                camera_bytes(image, 'overview', 21, 2, 3)
            setattr(image, field, {'frame': 21, 'width': 2, 'height': 3}[field])
        for length in (23, 25):
            image.raw_data = bytes(length)
            with self.assertRaisesRegex(RuntimeError, 'BGRA payload'):
                camera_bytes(image, 'overview', 21, 2, 3)

    def test_original_microphone_integrity_and_frame_join(self):
        scratch = HERE.parents[1] / '.runtime-work'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            output = Path(temporary)
            pcm = output/'pedestrian-microphone.s16le'
            pcm.write_bytes(b'\x00\x00\x40\x00')
            metadata = {'source_kind':'live_external_microphone',
                        'device':'hw:pedestrian-mic','pedestrian_id':19,
                        'pcm_path':pcm.name,'sample_rate_hz':8000,'channels':1,
                        'pcm_sha256':hashlib.sha256(pcm.read_bytes()).hexdigest(),
                        'pcm_bytes':4,'start_monotonic_ns':1,
                        'first_chunk_monotonic_ns':2,
                        'device_placement_verified':False}
            (output/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            (output/'pedestrian-microphone-frames.jsonl').write_text(
                json.dumps({'video_frame':0,'native_frame':100,'monotonic_ns':3,'pedestrian_id':19})+'\n'+
                json.dumps({'video_frame':1,'native_frame':101,'monotonic_ns':4,'pedestrian_id':19})+'\n')
            self.assertEqual(validate_source(output,expected_frames=2)['frames'],2)
            for key, value in (('sample_rate_hz', 8000.0),
                               ('channels', True)):
                with self.subTest(format_key=key):
                    changed_metadata = {**metadata, key: value}
                    (output/'pedestrian-microphone.json').write_text(
                        json.dumps(changed_metadata)+'\n')
                    with self.assertRaisesRegex(ValueError, 'format changed'):
                        validate_source(output,expected_frames=2)
            (output/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            for bad_count in (0, -1, True, 2.0):
                with self.subTest(expected_frames=bad_count):
                    with self.assertRaisesRegex(ValueError,'Positive original microphone frame count'):
                        validate_source(output,expected_frames=bad_count)
            for start, first in ((-1, 2), (1, -2), (0, 2)):
                with self.subTest(start=start, first=first):
                    changed_metadata = dict(metadata, start_monotonic_ns=start,
                                            first_chunk_monotonic_ns=first)
                    (output/'pedestrian-microphone.json').write_text(
                        json.dumps(changed_metadata)+'\n')
                    with self.assertRaisesRegex(ValueError,'integer clock/frame source missing'):
                        validate_source(output,expected_frames=2)
            (output/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            frame_path = output/'pedestrian-microphone-frames.jsonl'
            original_rows = [json.loads(line) for line in frame_path.read_text().splitlines()]
            changed = [dict(row) for row in original_rows]
            changed[1]['pedestrian_id'] = 20
            frame_path.write_text(''.join(json.dumps(row)+'\n' for row in changed))
            with self.assertRaisesRegex(ValueError,'participant binding differs'):
                validate_source(output,expected_frames=2)
            frame_path.write_text(''.join(json.dumps(row)+'\n' for row in original_rows))
            metadata.pop('device')
            (output/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            with self.assertRaisesRegex(ValueError,'device missing'):
                validate_source(output,expected_frames=2)
            metadata['device'] = 'hw:pedestrian-mic'
            (output/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            for key, value in (('video_frame', True),
                               ('native_frame', 101.0),
                               ('monotonic_ns', float('nan'))):
                with self.subTest(key=key):
                    changed = [dict(row) for row in original_rows]
                    changed[1][key] = value
                    frame_path.write_text(''.join(json.dumps(row)+'\n' for row in changed))
                    with self.assertRaisesRegex(ValueError,'integer clock/frame source missing'):
                        validate_source(output,expected_frames=2)
            frame_path.write_text(''.join(json.dumps(row)+'\n' for row in original_rows))
            metadata['first_chunk_monotonic_ns'] = 2.0
            (output/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            with self.assertRaisesRegex(ValueError,'integer clock/frame source missing'):
                validate_source(output,expected_frames=2)
            metadata['first_chunk_monotonic_ns'] = 2
            (output/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            pcm.write_bytes(b'\x00\x00\x41\x00')
            with self.assertRaisesRegex(ValueError,'bytes changed'):
                validate_source(output,expected_frames=2)


if __name__ == '__main__':
    unittest.main()
