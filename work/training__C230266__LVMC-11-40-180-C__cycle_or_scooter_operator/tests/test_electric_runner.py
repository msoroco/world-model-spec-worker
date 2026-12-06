"""CPU checks for the conditional electric-device Native entrypoint."""
import hashlib
import io
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE / 'native'))
from electric_runner import (ROAD, RiderPolicy, check, execute,
                             require_electric_device_blueprint,
                             actor_extent_readback,
                             actor_bbox_center_readback,
                             mark_tick_microphone,
                             verify_native_capture_clock,
                             source_bound_blueprint, pre_spawn_source_bound_blueprint,
                             pedestrian_blueprint,
                             post_spawn_pedestrian_actor,
                             pre_capture_source_bound_actors,
                             verify_capture_end,
                             snapshot_capture_review_sources,
                             verify_capture_review_sources, capture_source_identity,
                             read_reviewed_road, read_capture_config,
                             verify_capture_config,
                             camera_specs, configure_camera_blueprint,
                             verify_camera_image,
                             verify_encoded_camera,
                             operator_mount_plan, spawn_mounted_operator,
                             verify_mounted_operator,
                             cleanup_native_attempt)
from audio_source import LiveMicrophone, validate_source


class MicrophoneIdentityInputTests(unittest.TestCase):
    def test_rejects_untyped_device_and_participant(self):
        for device, participant in (('', 72), ('   ', 72), (7, 72),
                                    ('live-device', '72'), ('live-device', True),
                                    ('live-device', -1)):
            with self.subTest(device=device, participant=participant):
                with self.assertRaises(ValueError):
                    LiveMicrophone(ROOT / '.runtime-work', device, participant)

    def test_accepts_integer_zero_identity(self):
        microphone = LiveMicrophone(ROOT / '.runtime-work', 'live-device', 0)
        self.assertEqual(microphone.participant_id, 0)


class ElectricRunnerChecks(unittest.TestCase):
    def test_native_binding_rejects_pinned_electric_cars(self):
        for blueprint in ('vehicle.micro.microlino', 'vehicle.tesla.cybertruck',
                          'vehicle.tesla.model3', 'vehicle.toyota.prius'):
            with self.subTest(blueprint=blueprint):
                with self.assertRaisesRegex(ValueError, 'electric car cannot be relabeled'):
                    require_electric_device_blueprint(blueprint)
        self.assertEqual(require_electric_device_blueprint('vehicle.custom.ebike'),
                         'vehicle.custom.ebike')

    def test_capture_configuration_requires_same_file_through_attempt(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            path = Path(folder) / 'config.json'
            path.write_text('{"device_class":"electric_bicycle"}\n')
            config, identity = read_capture_config(path)
            self.assertEqual(config['device_class'], 'electric_bicycle')
            verify_capture_config(path, identity)
            replacement = path.with_name('replacement.json')
            replacement.write_bytes(path.read_bytes())
            replacement.replace(path)
            with self.assertRaisesRegex(ValueError, 'configuration changed'):
                verify_capture_config(path, identity)
            path.write_text('{"device_class":"electric_scooter"}\n')
            with self.assertRaisesRegex(ValueError, 'configuration changed'):
                verify_capture_config(path, identity)
            with self.assertRaisesRegex(ValueError, 'identity required'):
                verify_capture_config(None, None)
            with patch('electric_runner.check'), patch(
                    'electric_runner.capture_review_required'), patch(
                    'electric_runner.snapshot_capture_review_sources', return_value={}), patch(
                    'electric_runner.verify_capture_review_sources'):
                with self.assertRaisesRegex(ValueError, 'identity required'):
                    execute(config, folder, 'localhost', 2000)

    def test_authored_road_read_uses_pinned_file_identity(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            road = Path(folder) / 'authored-road.xodr'
            road.write_text('<OpenDRIVE/>\n')
            with patch('electric_runner.ROAD', road):
                identity = {str(road): capture_source_identity(road)[1]}
                self.assertEqual(read_reviewed_road(identity), '<OpenDRIVE/>\n')
                replacement = road.with_name('replacement.xodr')
                replacement.write_bytes(road.read_bytes())
                replacement.replace(road)
                with self.assertRaisesRegex(ValueError, 'road changed'):
                    read_reviewed_road(identity)
                with self.assertRaisesRegex(ValueError, 'road missing'):
                    read_reviewed_road({})

    def test_same_byte_source_swap_before_spawn_or_frame_one_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            source = Path(folder) / 'reviewed-asset.uasset'
            source.write_bytes(b'original source-shaped fixture')

            def snapshot():
                return {str(source): capture_source_identity(source)[1]}

            def replace_source():
                replacement = Path(folder) / 'same-byte-replacement.uasset'
                replacement.write_bytes(source.read_bytes())
                replacement.replace(source)

            identity = snapshot()
            def lookup(*args):
                replace_source()
                return SimpleNamespace(id='vehicle.custom.ebike')
            with patch('electric_runner.check'), patch(
                    'electric_runner.capture_review_required'), patch(
                    'electric_runner.source_bound_blueprint', side_effect=lookup):
                with self.assertRaisesRegex(ValueError,
                                            'reviewed source changed during capture'):
                    pre_spawn_source_bound_blueprint(object(), {}, identity)

            identity = snapshot()
            def final_readback(*args):
                replace_source()
                return args[0]
            with patch('electric_runner.check'), patch(
                    'electric_runner.capture_review_required'), patch(
                    'electric_runner.source_bound_blueprint'), patch(
                    'electric_runner.post_spawn_source_bound_actor'), patch(
                    'electric_runner.pedestrian_blueprint',
                    return_value=SimpleNamespace(id='walker.pedestrian.0001')), patch(
                    'electric_runner.verify_mounted_operator'), patch(
                    'electric_runner.post_spawn_pedestrian_actor',
                    side_effect=final_readback):
                with self.assertRaisesRegex(ValueError,
                                            'reviewed source changed during capture'):
                    pre_capture_source_bound_actors(object(),
                                                    {'pedestrian_blueprint_filter':
                                                     'walker.pedestrian.*'}, object(),
                                                    object(), object(), identity)

    def test_capture_pins_all_reviewed_source_identities(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            root = Path(folder)
            paths = {}
            for kind in ('electric_bicycle', 'electric_scooter'):
                paths[kind] = {}
                for prefix in ('native_asset', 'legal_class', 'device_type',
                               'motor_power', 'rider_mount', 'registration'):
                    path = root / (kind + '-' + prefix)
                    path.write_bytes((kind + prefix).encode())
                    paths[kind][prefix] = path
            inventory = {'assets': [
                {'device_class': kind, **{prefix + '_source': str(paths[kind][prefix])
                 for prefix in ('native_asset', 'legal_class', 'device_type',
                                'motor_power', 'rider_mount')}}
                for kind in paths]}
            review = {'classes': [
                {'device_class': kind,
                 'native_blueprint_registration': {'source': str(paths[kind]['registration'])},
                 'rider_mount': {'source_path': str(paths[kind]['rider_mount'])}}
                for kind in paths]}
            inventory_path = root / 'inventory.json'
            review_path = root / 'review.json'
            inventory_path.write_text(json.dumps(inventory))
            review_path.write_text(json.dumps(review))
            config = {'electric_source_inventory_path': str(inventory_path),
                      'electric_source_review_path': str(review_path),
                      **{prefix + '_source': str(paths['electric_bicycle'][prefix])
                         for prefix in ('native_asset', 'legal_class', 'device_type',
                                        'motor_power')}}
            snapshot = snapshot_capture_review_sources(config)
            self.assertIn(str(ROAD), snapshot)
            verify_capture_review_sources(snapshot)
            selected_type = paths['electric_bicycle']['device_type']
            original = selected_type.read_bytes()
            selected_type.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'reviewed source changed during capture'):
                verify_capture_review_sources(snapshot)
            selected_type.write_bytes(original)
            snapshot = snapshot_capture_review_sources(config)
            same_bytes = root / 'same-byte-type'
            same_bytes.write_bytes(selected_type.read_bytes())
            same_bytes.replace(selected_type)
            with self.assertRaisesRegex(ValueError, 'reviewed source changed during capture'):
                verify_capture_review_sources(snapshot)
            snapshot = snapshot_capture_review_sources(config)
            registration = paths['electric_scooter']['registration']
            replacement = root / 'same-byte-registration'
            replacement.write_bytes(registration.read_bytes())
            registration.unlink()
            registration.symlink_to(replacement)
            with self.assertRaisesRegex(ValueError, 'reviewed source changed during capture'):
                verify_capture_review_sources(snapshot)

    def test_capture_source_replacement_during_snapshot_read_is_rejected(self):
        from electric_runner import capture_source_identity
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            source = Path(folder) / 'asset.uasset'
            source.write_bytes(b'same source bytes')
            read_bytes = Path.read_bytes
            changed = False

            def replace_after_read(path):
                nonlocal changed
                data = read_bytes(path)
                if path == source and not changed:
                    changed = True
                    replacement = source.with_name('replacement.uasset')
                    replacement.write_bytes(data)
                    replacement.replace(source)
                return data

            with patch.object(Path, 'read_bytes', replace_after_read):
                with self.assertRaisesRegex(ValueError, 'changed during snapshot read'):
                    capture_source_identity(source)
            self.assertTrue(changed)

    def test_saved_live_microphone_requires_full_pcm_and_local_source(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            root = Path(folder)
            pcm = root / 'pedestrian-microphone.s16le'
            raw = b'\x00\x00' * 240000
            pcm.write_bytes(raw)
            metadata = {'source_kind': 'live_external_microphone',
                        'device': 'hw:pedestrian-mic', 'pedestrian_id': 19,
                        'pcm_path': pcm.name, 'sample_rate_hz': 8000,
                        'channels': 1, 'pcm_sha256': hashlib.sha256(raw).hexdigest(),
                        'pcm_bytes': len(raw), 'start_monotonic_ns': 1,
                        'first_chunk_monotonic_ns': 2,
                        'device_placement_verified': False}
            rows = [{'video_frame': i, 'native_frame': 100 + i,
                     'monotonic_ns': 3 + i, 'pedestrian_id': 19} for i in range(600)]
            (root / 'pedestrian-microphone-frames.jsonl').write_text(
                ''.join(json.dumps(row) + '\n' for row in rows))
            path = root / 'pedestrian-microphone.json'
            path.write_text(json.dumps(metadata) + '\n')
            self.assertEqual(validate_source(root)['pcm_bytes'], 480000)
            short = raw[:-2]
            pcm.write_bytes(short)
            metadata.update(pcm_sha256=hashlib.sha256(short).hexdigest(),
                            pcm_bytes=len(short))
            path.write_text(json.dumps(metadata) + '\n')
            with self.assertRaisesRegex(ValueError, 'shorter than 600 frames'):
                validate_source(root)
            metadata['pcm_path'] = '../pedestrian-microphone.s16le'
            path.write_text(json.dumps(metadata) + '\n')
            with self.assertRaisesRegex(ValueError, 'source path differs'):
                validate_source(root)

    def test_original_actor_extent_readback_rejects_degenerate_footprint(self):
        actor = SimpleNamespace(bounding_box=SimpleNamespace(
            extent=SimpleNamespace(x=0.25, y=0.2, z=0.9)))
        self.assertEqual(actor_extent_readback(actor), [0.25, 0.2, 0.9])
        for value in (0, -0.1, float('nan'), float('inf'), True):
            with self.subTest(value=value):
                actor.bounding_box.extent.x = value
                with self.assertRaisesRegex(RuntimeError, 'bounding box extent invalid'):
                    actor_extent_readback(actor)

    def test_original_actor_box_center_readback_rejects_nonfinite_offset(self):
        actor = SimpleNamespace(bounding_box=SimpleNamespace(
            location=SimpleNamespace(x=0.2, y=-0.1, z=0.5)))
        self.assertEqual(actor_bbox_center_readback(actor), [0.2, -0.1, 0.5])
        actor.bounding_box.location.y = float('nan')
        with self.assertRaisesRegex(RuntimeError, 'bounding box center invalid'):
            actor_bbox_center_readback(actor)

    def test_encoded_camera_requires_full_ffv1_profile(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            video = Path(folder) / 'source.mkv'
            subprocess.run([
                'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                '-f', 'lavfi', '-i', 'color=c=black:s=32x24:r=20',
                '-frames:v', '3', '-c:v', 'ffv1', str(video)],
                check=True, timeout=30)
            spec = {'width': 32, 'height': 24}
            receipt = verify_encoded_camera(video, spec, frames=3)
            self.assertEqual(receipt['nb_read_frames'], '3')
            with self.assertRaisesRegex(RuntimeError, 'frame count differs'):
                verify_encoded_camera(video, spec, frames=4)
            with self.assertRaisesRegex(RuntimeError, 'profile or frame count differs'):
                verify_encoded_camera(video, {'width': 33, 'height': 24}, frames=3)
            corrupt = Path(folder) / 'corrupt.mkv'
            corrupt.write_bytes(b'not encoded video')
            with self.assertRaisesRegex(RuntimeError, 'camera probe failed'):
                verify_encoded_camera(corrupt, spec, frames=3)

    def test_capture_end_rechecks_source_mount_and_actors_before_seal(self):
        mount = {'source_sha256': 'a' * 64}
        config = {'source_bound_blueprint_id': 'vehicle.custom.ebike',
                  'pedestrian_blueprint_filter': 'walker.pedestrian.*'}
        blueprint = SimpleNamespace(id='walker.pedestrian.0001')
        bicycle = SimpleNamespace(id=47, type_id='vehicle.custom.ebike',
                                  attributes={'role_name': 'c230266_rider'},
                                  parent=None)
        operator = SimpleNamespace(type_id=blueprint.id,
                                   attributes={'role_name': 'c230266_mounted_operator'},
                                   parent=bicycle)
        pedestrian = SimpleNamespace(type_id=blueprint.id,
                                     attributes={'role_name': 'c230266_pedestrian_reference'},
                                     parent=None)
        library = object()
        with patch('electric_runner.check'), patch(
                'electric_runner.capture_review_required', return_value=mount) as reviewed, patch(
                'electric_runner.source_bound_blueprint'), patch(
                'electric_runner.pedestrian_blueprint', return_value=blueprint):
            self.assertEqual(verify_capture_end(
                library, config, mount, bicycle, operator, pedestrian, 600),
                (bicycle, operator, pedestrian))
            self.assertGreaterEqual(reviewed.call_count, 2)
            for frames in (599, True):
                with self.assertRaisesRegex(RuntimeError, 'before all source frames'):
                    verify_capture_end(library, config, mount, bicycle,
                                       operator, pedestrian, frames)
            with patch('electric_runner.capture_review_required',
                       side_effect=ValueError('source changed')):
                with self.assertRaisesRegex(RuntimeError, 'changed at capture end'):
                    verify_capture_end(library, config, mount, bicycle,
                                       operator, pedestrian, 600)
            with patch('electric_runner.capture_review_required',
                       return_value={'source_sha256': 'b' * 64}):
                with self.assertRaisesRegex(RuntimeError, 'changed at capture end'):
                    verify_capture_end(library, config, mount, bicycle,
                                       operator, pedestrian, 600)
            operator.parent = pedestrian
            with self.assertRaisesRegex(RuntimeError, 'changed at capture end'):
                verify_capture_end(library, config, mount, bicycle,
                                   operator, pedestrian, 600)

    def test_reviewed_operator_mount_and_attachment(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            source = Path(folder) / 'mount.json'
            source.write_text('{"seat_anchor": [0, 0, 1]}\n')
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            mount = {'source_path': str(source), 'source_sha256': digest,
                     'locator': 'seat_anchor', 'offset_xyz_m': [0, 0, 1],
                     'yaw_deg': 0}
            asset = {'rider_mount_source': str(source), 'rider_mount_sha256': digest}
            row = {'rider_mount': mount, 'source_sha256': {'rider_mount': digest}}
            self.assertEqual(operator_mount_plan(asset, row), mount)
            for change in ({'locator': 'missing_anchor'},
                           {'offset_xyz_m': [float('nan'), 0, 1]},
                           {'source_sha256': '0' * 64}):
                bad = {**row, 'rider_mount': {**mount, **change}}
                with self.assertRaises(ValueError):
                    operator_mount_plan(asset, bad)
            source.write_text('{"seat_anchor": [0, 0, 2]}\n')
            with self.assertRaisesRegex(ValueError, 'source changed'):
                operator_mount_plan(asset, row)

        bicycle = SimpleNamespace(id=47)
        blueprint = SimpleNamespace(id='walker.pedestrian.0001')

        class Carla:
            class Location:
                def __init__(self, **xyz):
                    self.xyz = xyz

            class Rotation:
                def __init__(self, **angles):
                    self.angles = angles

            class Transform:
                def __init__(self, location, rotation):
                    self.location = location
                    self.rotation = rotation

            class AttachmentType:
                Rigid = 'rigid'

        class World:
            def spawn_actor(self, bp, transform, attach_to, attachment_type):
                self.transform = transform
                self.attachment_type = attachment_type
                return SimpleNamespace(type_id=bp.id, parent=attach_to,
                                       attributes={'role_name': 'c230266_mounted_operator'})

        world = World()
        operator = spawn_mounted_operator(world, Carla, blueprint, bicycle, mount)
        self.assertEqual(world.attachment_type, 'rigid')
        self.assertEqual(world.transform.location.xyz, {'x': 0, 'y': 0, 'z': 1})
        self.assertIs(verify_mounted_operator(operator, blueprint.id, bicycle), operator)
        operator.parent = None
        with self.assertRaisesRegex(RuntimeError, 'mounted operator identity or attachment'):
            verify_mounted_operator(operator, blueprint.id, bicycle)

    def test_microphone_clock_marked_at_native_tick(self):
        marks = []

        class Microphone:
            def mark_frame(self, video_frame, native_frame):
                marks.append((video_frame, native_frame))

        snapshot = SimpleNamespace(frame=203,
                                   timestamp=SimpleNamespace(elapsed_seconds=10.15))
        microphone = Microphone()
        self.assertEqual(mark_tick_microphone(microphone, snapshot, 203, 2), 10.15)
        self.assertEqual(marks, [(2, 203)])
        with self.assertRaisesRegex(RuntimeError, 'snapshot/frame mismatch'):
            mark_tick_microphone(microphone, snapshot, 204, 3)
        self.assertEqual(marks, [(2, 203)])

    def test_capture_clock_rejects_discontinuity_before_audio_mark(self):
        self.assertAlmostEqual(
            verify_native_capture_clock(203, 10.15, 2, 201, 10.05), 0.1)
        for native_frame, elapsed in ((204, 10.15), (203, 10.16),
                                      (203, float('nan')), (203, -1)):
            with self.subTest(native_frame=native_frame, elapsed=elapsed):
                with self.assertRaisesRegex(RuntimeError, 'native capture clock'):
                    verify_native_capture_clock(native_frame, elapsed, 2,
                                                201, 10.05)

    def test_original_camera_profile_applied_and_sample_joined(self):
        config = json.loads((PACKAGE / 'config.json').read_text())
        specs = camera_specs(config)
        self.assertEqual(tuple(specs), ('overview', 'approach',
                                        'reference_corner', 'driver_reference'))
        for name, spec in specs.items():
            with self.subTest(camera=name):
                class Blueprint:
                    def __init__(self):
                        self.attributes = {}

                    def set_attribute(self, key, value):
                        self.attributes[key] = value

                blueprint = Blueprint()
                configure_camera_blueprint(blueprint, spec)
                self.assertEqual(blueprint.attributes['fov'], '75')
                self.assertEqual(blueprint.attributes['image_size_x'], str(spec['width']))
                self.assertEqual(blueprint.attributes['image_size_y'], str(spec['height']))
                image = SimpleNamespace(frame=10, width=spec['width'],
                                        height=spec['height'],
                                        raw_data=bytes(spec['width'] * spec['height'] * 4))
                self.assertIs(verify_camera_image(image, 10, spec), image.raw_data)
                for change in ({'frame': 11}, {'width': spec['width'] - 1},
                               {'height': spec['height'] - 1},
                               {'raw_data': bytes(3)}):
                    with self.assertRaisesRegex(RuntimeError, 'BGRA payload differ'):
                        verify_camera_image(SimpleNamespace(**{**vars(image), **change}),
                                            10, spec)
        for change in ({'width': 640}, {'fov_deg': 90}, {'extra': 'drift'}):
            bad = dict(config)
            bad['cameras'] = [dict(item) for item in config['cameras']]
            bad['cameras'][0].update(change)
            with self.assertRaisesRegex(ValueError, 'camera profiles required'):
                camera_specs(bad)

    def test_failed_capture_cleanup_restores_world_after_close_error(self):
        events = []

        class Capture:
            def close(self, confirmed):
                events.append(('close', confirmed))
                raise RuntimeError('close failed')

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

        def record(*args):
            events.append('record exit')

        with self.assertRaisesRegex(RuntimeError, 'attempt cleanup failed'):
            cleanup_native_attempt(None, Capture(), {'overview': Encoder()},
                                   [Actor()], True, object(), {}, {}, Path('/unused'),
                                   'case', restore, seal, record)
        self.assertEqual(events, [('close', False), 'kill encoder', 'wait encoder',
                                  'stop actor', 'destroy actor', 'restore world'])
        events.clear()
        cleanup_native_attempt(None, None, {}, [], True, object(), {},
                               {name: 0 for name in ('overview', 'approach',
                                                      'reference_corner', 'driver_reference')},
                               Path('/unused'), 'case', restore, seal, record)
        self.assertEqual(events, ['restore world', 'seal', 'record exit'])

    def test_failed_capture_aborts_live_microphone_and_copy_thread(self):
        class RunningProcess:
            def __init__(self):
                self.killed = False
                self.waited = False

            def poll(self):
                return -9 if self.killed else None

            def kill(self):
                self.killed = True

            def wait(self, timeout=None):
                self.waited = True
                return -9

        class CopyThread:
            def __init__(self):
                self.joined = False
                self.ident = 1

            def join(self, timeout=None):
                self.joined = True

            def is_alive(self):
                return not self.joined

        microphone = LiveMicrophone(ROOT / '.runtime-work', 'live-device', 72)
        process, thread = RunningProcess(), CopyThread()
        microphone.process, microphone.thread = process, thread
        microphone.abort()
        self.assertTrue(process.killed)
        self.assertTrue(process.waited)
        self.assertTrue(thread.joined)
        self.assertIsNone(microphone.process)
        microphone.abort()

    def test_live_microphone_rejects_failed_copy_and_frame_join(self):
        class Process:
            def poll(self):
                return None

        class Thread:
            def __init__(self):
                self.running = True

            def is_alive(self):
                return self.running

        microphone = LiveMicrophone(ROOT / '.runtime-work', 'live-device', 72)
        microphone.process = Process()
        microphone.thread = Thread()
        microphone.mark_frame(0, 101)
        with self.assertRaisesRegex(ValueError, 'Native frame join differs'):
            microphone.mark_frame(1, 101)
        with self.assertRaisesRegex(ValueError, 'Native frame join differs'):
            microphone.mark_frame(2, 102)
        microphone.mark_frame(1, 102)
        microphone.error = 'PCM writer failed'
        with self.assertRaisesRegex(RuntimeError, 'PCM copy stopped'):
            microphone.mark_frame(2, 103)
        microphone.error = None
        microphone.thread.running = False
        with self.assertRaisesRegex(RuntimeError, 'PCM copy stopped'):
            microphone.mark_frame(2, 103)
        self.assertEqual([row['native_frame'] for row in microphone.frames], [101, 102])

    def test_live_microphone_finish_requires_complete_pcm(self):
        class Process:
            def __init__(self):
                self.exit_code = None
                self.terminated = False

            def poll(self):
                return self.exit_code

            def terminate(self):
                self.terminated = True

            def wait(self, timeout=None):
                return 0

        class Thread:
            def join(self, timeout=None):
                pass

            def is_alive(self):
                return False

        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            microphone = LiveMicrophone(folder, 'live-device', 72)
            microphone.process = Process()
            microphone.thread = Thread()
            microphone.start_ns = 100
            microphone.first_chunk_ns = 200
            microphone.frames = [
                {'video_frame': i, 'native_frame': i + 101,
                 'monotonic_ns': 1_000_000_000 + i * 50_000_000,
                 'pedestrian_id': 72}
                for i in range(600)]
            microphone.pcm.write_bytes(b'\0' * (600 * 400 * 2 - 2))
            with self.assertRaisesRegex(ValueError, 'PCM shorter than complete Native capture'):
                microphone.finish()
            self.assertFalse((Path(folder) / 'pedestrian-microphone.json').exists())
            microphone.pcm.write_bytes(b'\0' * (600 * 400 * 2))
            microphone.process.exit_code = 1
            microphone.process.terminated = False
            with self.assertRaisesRegex(RuntimeError, 'stopped before capture closure'):
                microphone.finish()
            self.assertFalse(microphone.process.terminated)
            self.assertFalse((Path(folder) / 'pedestrian-microphone.json').exists())
            microphone.process.exit_code = None
            self.assertEqual(microphone.finish()['frames'], 600)

    def test_capture_start_rechecks_review_and_both_live_actors(self):
        blueprint = type('Blueprint', (), {'id': 'walker.pedestrian.0001'})()
        config = {'source_bound_blueprint_id': 'vehicle.custom.ebike',
                  'pedestrian_blueprint_filter': 'walker.pedestrian.*'}
        bicycle = type('Actor', (), {
            'id': 47,
            'type_id': 'vehicle.custom.ebike',
            'attributes': {'role_name': 'c230266_rider'}})()
        pedestrian = type('Actor', (), {
            'type_id': blueprint.id,
            'attributes': {'role_name': 'c230266_pedestrian_reference'},
            'parent': None})()
        operator = type('Actor', (), {
            'type_id': blueprint.id,
            'attributes': {'role_name': 'c230266_mounted_operator'},
            'parent': bicycle})()
        with patch('electric_runner.check') as checked, patch(
                'electric_runner.capture_review_required') as reviewed, patch(
                'electric_runner.source_bound_blueprint') as device_bp, patch(
                'electric_runner.pedestrian_blueprint', return_value=blueprint):
            self.assertEqual(pre_capture_source_bound_actors(
                object(), config, bicycle, operator, pedestrian),
                (bicycle, operator, pedestrian))
            self.assertGreaterEqual(checked.call_count, 1)
            self.assertGreaterEqual(reviewed.call_count, 1)
            device_bp.assert_called_once()
        with patch('electric_runner.check'), patch(
                'electric_runner.capture_review_required',
                side_effect=ValueError('Original electric source changed during capture preflight')):
            with self.assertRaisesRegex(ValueError, 'source changed'):
                pre_capture_source_bound_actors(object(), config, bicycle, operator, pedestrian)
        with patch('electric_runner.check'), patch(
                'electric_runner.capture_review_required'), patch(
                'electric_runner.source_bound_blueprint'), patch(
                'electric_runner.pedestrian_blueprint', return_value=blueprint):
            bicycle.attributes['role_name'] = 'wrong'
            with self.assertRaisesRegex(RuntimeError, 'electric actor type or role'):
                pre_capture_source_bound_actors(object(), config, bicycle, operator, pedestrian)
            bicycle.attributes['role_name'] = 'c230266_rider'
            bicycle.parent = pedestrian
            with self.assertRaisesRegex(RuntimeError, 'electric actor type or role readback differs'):
                pre_capture_source_bound_actors(object(), config, bicycle, operator, pedestrian)
            bicycle.parent = None
            operator.parent = pedestrian
            with self.assertRaisesRegex(RuntimeError, 'mounted operator identity or attachment'):
                pre_capture_source_bound_actors(object(), config, bicycle, operator, pedestrian)
            operator.parent = bicycle
            pedestrian.parent = bicycle
            with self.assertRaisesRegex(RuntimeError, 'pedestrian type, role or attachment'):
                pre_capture_source_bound_actors(object(), config, bicycle, operator, pedestrian)

    def test_failed_live_microphone_start_reaps_process_and_copy_thread(self):
        class ExitedProcess:
            def __init__(self):
                self.stdout = io.BytesIO(b'')
                self.stderr = io.BytesIO(b'')
                self.waited = False

            def poll(self):
                return 1

            def wait(self, timeout=None):
                self.waited = True
                return 1

        process = ExitedProcess()
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            with patch('audio_source.subprocess.Popen', return_value=process):
                microphone = LiveMicrophone(folder, 'failed-device', 72)
                with self.assertRaisesRegex(RuntimeError, 'microphone did not start'):
                    microphone.start()
        self.assertTrue(process.waited)
        self.assertFalse(microphone.thread.is_alive())

    def test_reference_pedestrian_blueprint_and_spawn_readback(self):
        class Library:
            def __init__(self, ids):
                self.ids = ids

            def filter(self, pattern):
                return [type('Blueprint', (), {'id': value})() for value in self.ids]

        selected = pedestrian_blueprint(Library([
            'walker.pedestrian.0002', 'vehicle.other', 'walker.pedestrian.0001']),
            'walker.pedestrian.*')
        self.assertEqual(selected.id, 'walker.pedestrian.0001')
        for pattern, ids in (('vehicle.*', ['walker.pedestrian.0001']),
                             ('walker.pedestrian.*', ['vehicle.other'])):
            with self.subTest(pattern=pattern, ids=ids), self.assertRaises(
                    (ValueError, RuntimeError)):
                pedestrian_blueprint(Library(ids), pattern)
        actor = type('Actor', (), {'type_id': selected.id,
                                  'attributes': {'role_name': 'c230266_pedestrian_reference'},
                                  'parent': None})()
        self.assertIs(post_spawn_pedestrian_actor(actor, selected), actor)
        for field, bad in (('type_id', 'walker.pedestrian.0002'),
                           ('attributes', {'role_name': 'wrong'}),
                           ('parent', type('Parent', (), {'id': 17})())):
            with self.subTest(field=field), self.assertRaisesRegex(
                    RuntimeError, 'pedestrian type, role or attachment'):
                changed = type('Actor', (), {'type_id': actor.type_id,
                                             'attributes': dict(actor.attributes),
                                             'parent': None})()
                setattr(changed, field, bad)
                post_spawn_pedestrian_actor(changed, selected)

    def test_original_capture_requires_review_receipts_before_carla(self):
        config = {'electric_source_inventory_path': '/review/inventory.json',
                  'electric_source_inventory_sha256': 'a' * 64,
                  'electric_source_review_path': '/review/review.json',
                  'electric_source_review_sha256': 'b' * 64}
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            for field in config:
                with self.subTest(field=field):
                    changed = {**config, field: None}
                    with patch('electric_runner.check'), self.assertRaisesRegex(
                            ValueError, 'inventory and review required'):
                        execute(changed, folder, 'localhost', 2000)

    def test_live_electric_blueprint_requires_one_exact_match(self):
        class Library:
            def __init__(self, ids):
                self.ids = ids

            def filter(self, query):
                return [type('Blueprint', (), {'id': value})() for value in self.ids]

        config = {'device_blueprint_filter': 'vehicle.custom.ebike',
                  'source_bound_blueprint_id': 'vehicle.custom.ebike'}
        self.assertEqual(source_bound_blueprint(
            Library(['vehicle.custom.ebike']), config).id, config['source_bound_blueprint_id'])
        for ids in ([], ['vehicle.other'], ['vehicle.custom.ebike'] * 2):
            with self.subTest(ids=ids), self.assertRaisesRegex(
                    RuntimeError, 'Source-bound electric blueprint unavailable'):
                source_bound_blueprint(Library(ids), config)

    def test_exact_source_bound_classes_and_rejections(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            source = Path(folder) / 'device.uasset'
            source.write_bytes(b'CPU fixture, not a real electric asset')
            law = Path(folder) / 'source.txt'
            law.write_text('CPU fixture, not legal evidence')
            baseline = json.loads((PACKAGE / 'config.json').read_text())
            plan = json.loads((PACKAGE / 'electric-alternative-plan.json').read_text())
            for device_class in ('electric_bicycle', 'electric_scooter'):
                with self.subTest(device_class=device_class):
                    exact_case = next(item for item in plan['cases']
                                      if item['device_class'] == device_class)
                    config = {**baseline,
                              'case_id': exact_case['case_id'],
                              'target_request': {'pause_requested': True,
                                                 'signal_requested': True},
                              'signal_frame': 80,
                              'pause_window_frames': [80, 110],
                              'device_class': device_class,
                              'device_blueprint_filter': 'vehicle.custom.' + device_class,
                              'source_bound_blueprint_id': 'vehicle.custom.' + device_class,
                              'native_asset_source': str(source),
                              'native_asset_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                              **{prefix + '_source': str(law) for prefix in
                                  ('legal_class', 'device_type', 'motor_power')},
                              **{prefix + '_sha256': hashlib.sha256(law.read_bytes()).hexdigest()
                                 for prefix in ('legal_class', 'device_type', 'motor_power')}}
                    self.assertEqual(check(config)['frames'], 600)
                    with self.assertRaisesRegex(ValueError, 'pedestrian blueprint filter differs'):
                        check({**config, 'pedestrian_blueprint_filter': 'vehicle.*'})
                    for candidate_id, knobs in (
                            ('fallback1', {'rider_target_speed_mps': 1.7}),
                            ('fallback2', {'pedestrian_target_speed_mps': 0.65}),
                            ('fallback3', {'rider_start_x_m': -14})):
                        with self.subTest(candidate_id=candidate_id):
                            self.assertEqual(check({**config, **knobs,
                                                    'candidate_id': candidate_id})['frames'], 600)
                            with self.assertRaisesRegex(ValueError, 'candidate behavior differs'):
                                check({**config, 'candidate_id': candidate_id})
                    with self.assertRaisesRegex(ValueError, 'candidate behavior differs'):
                        check({**config, 'candidate_id': 'unreviewed_variant'})
                    self.assertEqual(RiderPolicy(config).request(120)['forward_speed_mps'], 1.4)
                    self.assertEqual(RiderPolicy({**config, 'rider_target_speed_mps': 1.7})
                                     .request(120)['forward_speed_mps'], 1.7)
                    self.assertEqual(RiderPolicy(config).request(90)['forward_speed_mps'], 0.0)
                    for field, invalid in (('rider_target_speed_mps', 3.5),
                                           ('pedestrian_target_speed_mps', float('nan')),
                                           ('rider_start_x_m', -7),
                                           ('rider_start_x_m', True)):
                        with self.subTest(field=field, invalid=invalid), self.assertRaisesRegex(
                                ValueError, 'Finite bounded ' + field):
                            check({**config, field: invalid})
                    with self.assertRaisesRegex(ValueError, 'exact pending plan'):
                        check({**config, 'case_id': 'another_assignment__case'})
                    with self.assertRaisesRegex(ValueError, 'signal/yield request'):
                        check({**config, 'signal_frame': None})
                    with self.assertRaisesRegex(ValueError, 'signal/yield request'):
                        check({**config, 'pause_window_frames': [0, 0]})
                    with self.assertRaisesRegex(ValueError, 'source/hash'):
                        check({**config, 'native_asset_sha256': '0' * 64})
                    with self.assertRaisesRegex(ValueError, 'source inventory'):
                        check({**config, 'source_bound_blueprint_id': 'vehicle.other'})
                    with self.assertRaisesRegex(ValueError, 'class required'):
                        check({**config, 'device_class': 'ordinary_bicycle'})
                    with self.assertRaisesRegex(ValueError, 'motor_power source/hash'):
                        check({**config, 'motor_power_sha256': '0' * 64})


if __name__ == '__main__':
    unittest.main()
