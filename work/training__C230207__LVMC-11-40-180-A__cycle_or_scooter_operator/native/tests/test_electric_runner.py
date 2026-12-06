"""CPU acquisition gates for an electric asset, without CARLA connection."""
import hashlib
import json
import subprocess
import unittest
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from electric_runner import (CAMERAS, behavior_plan, selected_behavior_plan, selected_case_identity,
                             check, electric_config, validate_camera_plan,
                             execute,
                             read_capture_config, verify_capture_config,
                             electric_context, mounted_operator_plan,
                             spawn_mounted_operator, verify_spawned_operator,
                             verify_spawned_device,
                             verify_capture_start, verify_capture_end,
                             verify_camera_image, verify_native_tick,
                             verify_encoded_camera,
                             operator_posture_from_readback,
                             cleanup_native_attempt)
from electric_runner import (actor_extent_readback, device_bbox_center_readback,
                             operator_extent_readback)


class Actor:
    def __init__(self, actor_id, type_id):
        self.id = actor_id
        self.type_id = type_id


class ElectricRunnerTests(unittest.TestCase):
    def test_capture_config_identity_rejects_content_and_same_byte_replacement(self):
        root = Path(__file__).resolve().parents[4] / '.runtime-work'
        with tempfile.TemporaryDirectory(dir=root) as folder:
            path = Path(folder) / 'config.json'
            path.write_text('{"machine_class":"electric_bicycle"}\n')
            config, identity = read_capture_config(path)
            self.assertEqual(config['machine_class'], 'electric_bicycle')
            verify_capture_config(path, identity)
            replacement = path.with_suffix('.replacement')
            replacement.write_bytes(path.read_bytes())
            replacement.replace(path)
            with self.assertRaisesRegex(RuntimeError, 'configuration changed'):
                verify_capture_config(path, identity)
            path.write_text('{"machine_class":"electric_scooter"}\n')
            with self.assertRaisesRegex(RuntimeError, 'configuration changed'):
                verify_capture_config(path, identity)

    def test_original_posture_uses_native_parent_readback(self):
        bicycle = Actor(17, 'vehicle.bicycle')
        operator = Actor(18, 'walker.pedestrian.0001')
        operator.parent = bicycle
        self.assertEqual(operator_posture_from_readback(operator, bicycle),
                         ('mounted', 17))
        operator.parent = None
        self.assertEqual(operator_posture_from_readback(operator, bicycle),
                         ('dismounted', None))
        operator.parent = Actor(19, 'vehicle.other')
        with self.assertRaisesRegex(RuntimeError, 'attachment readback differs'):
            operator_posture_from_readback(operator, bicycle)
        with self.assertRaisesRegex(RuntimeError, 'attachment readback missing'):
            operator_posture_from_readback(None, bicycle)

    def test_original_native_clock_requires_contiguous_20hz_frames(self):
        first_frame, first_elapsed, relative = verify_native_tick(
            100, 85.0, 0, None, None)
        self.assertEqual((first_frame, first_elapsed, relative), (100, 85.0, 0.0))
        for index in range(1, 600):
            frame, elapsed, relative = verify_native_tick(
                100 + index, 85.0 + index / 20, index, first_frame, first_elapsed)
            self.assertEqual(frame, first_frame)
            self.assertAlmostEqual(relative, index / 20)
        for frame, elapsed, index in ((102, 85.05, 1), (101, 85.1, 1),
                                      (101, float('nan'), 1), (True, 85.05, 1),
                                      (101, -1, 1)):
            with self.subTest(frame=frame, elapsed=elapsed, index=index):
                with self.assertRaisesRegex(RuntimeError, 'Native frame clock'):
                    verify_native_tick(frame, elapsed, index, first_frame, first_elapsed)

    def test_original_operator_extent_readback_rejects_degenerate_actor(self):
        actor = SimpleNamespace(bounding_box=SimpleNamespace(
            extent=SimpleNamespace(x=0.3, y=0.25, z=0.9)))
        self.assertEqual(operator_extent_readback(actor), [0.3, 0.25, 0.9])
        self.assertEqual(actor_extent_readback(actor, 'device'), [0.3, 0.25, 0.9])
        for value in (0, -1, float('nan'), float('inf'), True):
            with self.subTest(value=value):
                actor.bounding_box.extent.x = value
                with self.assertRaisesRegex(ValueError, 'operator bounding box extent invalid'):
                    operator_extent_readback(actor)
                with self.assertRaisesRegex(ValueError, 'device bounding box extent invalid'):
                    actor_extent_readback(actor, 'device')

    def test_original_device_bbox_center_readback_rejects_nonfinite_offset(self):
        actor = SimpleNamespace(bounding_box=SimpleNamespace(
            location=SimpleNamespace(x=0.2, y=-0.1, z=0.5)))
        self.assertEqual(device_bbox_center_readback(actor), [0.2, -0.1, 0.5])
        actor.bounding_box.location.y = float('nan')
        with self.assertRaisesRegex(ValueError, 'device bounding box center invalid'):
            device_bbox_center_readback(actor)

    def test_encoded_original_camera_requires_complete_ffv1_profile(self):
        root = Path(__file__).resolve().parents[4] / '.runtime-work'
        with tempfile.TemporaryDirectory(dir=root) as folder:
            video = Path(folder) / 'source.mkv'
            subprocess.run([
                'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                '-f', 'lavfi', '-i', 'color=c=black:s=32x24:r=20',
                '-frames:v', '3', '-c:v', 'ffv1', str(video)],
                check=True, timeout=30)
            receipt = verify_encoded_camera(video, 32, 24, frames=3)
            self.assertEqual(receipt['nb_read_frames'], '3')
            with self.assertRaisesRegex(RuntimeError, 'frame count differs'):
                verify_encoded_camera(video, 32, 24, frames=4)
            with self.assertRaisesRegex(RuntimeError, 'profile or frame count differs'):
                verify_encoded_camera(video, 33, 24, frames=3)
            corrupt = Path(folder) / 'corrupt.mkv'
            corrupt.write_bytes(b'not encoded video')
            with self.assertRaisesRegex(RuntimeError, 'camera probe failed'):
                verify_encoded_camera(corrupt, 32, 24, frames=3)

    def test_original_camera_plan_rejects_changed_profile(self):
        cameras = [{'name': name, 'width': width, 'height': height}
                   for name, width, height, *_ in CAMERAS]
        self.assertEqual(validate_camera_plan({'cameras': cameras}), cameras)
        for altered in (cameras[:-1],
                        [{**cameras[0], 'width': 1280}, *cameras[1:]],
                        [{**cameras[0], 'name': 'wrong'}, *cameras[1:]],
                        [{**cameras[0], 'extra': True}, *cameras[1:]],
                        [cameras[1], cameras[0], *cameras[2:]],
                        None):
            with self.subTest(altered=altered), self.assertRaisesRegex(
                    ValueError, 'camera profile differs'):
                validate_camera_plan({'cameras': altered})

    def test_original_camera_sample_rejects_wrong_frame_shape_and_payload(self):
        image = SimpleNamespace(frame=41, width=4, height=2,
                                raw_data=bytes(4 * 2 * 4))
        self.assertEqual(verify_camera_image(image, 41, 4, 2), image.raw_data)
        for changes in ({'frame': 42}, {'width': 3}, {'height': 3},
                        {'raw_data': bytes(31)}, {'raw_data': bytes(33)}):
            with self.subTest(changes=changes), self.assertRaisesRegex(
                    RuntimeError, 'frame dimensions or BGRA payload differ'):
                verify_camera_image(SimpleNamespace(**{**vars(image), **changes}), 41, 4, 2)

    def test_cleanup_restores_world_after_capture_close_failure(self):
        events = []

        class FailedCapture:
            def close(self, confirmed):
                events.append(('close', confirmed))
                raise RuntimeError('capture close failed')

        class Encoder:
            def poll(self):
                return None

            def kill(self):
                events.append('kill encoder')

            def wait(self):
                events.append('wait encoder')

        class Camera:
            def stop(self):
                events.append('stop camera')

            def destroy(self):
                events.append('destroy camera')

        def restore(client, saved):
            events.append('restore world')
            return {'restored': True}

        def seal(*args, **kwargs):
            events.append('seal')

        with self.assertRaisesRegex(RuntimeError, 'attempt cleanup failed'):
            cleanup_native_attempt(FailedCapture(), {'overview': Encoder()},
                                   [Camera()], True, object(), {}, False, {},
                                   Path('/unused'), 'case', 'walk_cycle', restore, seal)
        self.assertEqual(events, [('close', False), 'kill encoder', 'wait encoder',
                                  'stop camera', 'destroy camera', 'restore world'])
        events.clear()
        cleanup_native_attempt(None, {}, [], True, object(), {}, True,
                               {name: 0 for name in ('overview', 'approach',
                                                      'reference_corner', 'driver_reference')},
                               Path('/unused'), 'case', 'walk_cycle', restore, seal)
        self.assertEqual(events, ['restore world', 'seal'])

    def test_capture_start_rechecks_source_binding_and_actor_readbacks(self):
        bicycle = Actor(17, 'vehicle.reviewed.escooter')
        bicycle.attributes = {'role_name': 'c230207_reviewed_electric_subject'}
        operator = Actor(18, 'walker.pedestrian.0001')
        operator.attributes = {'role_name': 'c230207_dismounted_operator'}
        operator.parent = None
        current = {'machine_class': 'electric_scooter',
                   'blueprint_id': bicycle.type_id,
                   'review_source_sha256': {'asset.py': 'a' * 64},
                   'review_sha256': 'b' * 64,
                   'live_blueprint_verified': True}
        spawned = {**current, 'native_actor_id': bicycle.id}
        args = (object(), 'electric_scooter', {}, Path('/unused'), spawned,
                bicycle, operator, 'c230207_dismounted_operator', 'walk_cycle', {})
        with patch('electric_runner.bind_asset', return_value=current) as bind:
            self.assertEqual(verify_capture_start(*args), current)
            bind.assert_called_once()
        with patch('electric_runner.bind_asset', return_value=current), patch(
                'electric_runner._source_identities',
                return_value={'asset.py': ('replacement',)}):
            with self.assertRaisesRegex(RuntimeError, 'source identity changed before capture'):
                verify_capture_start(*args, {'asset.py': ('spawned',)})
        with patch('electric_runner.bind_asset', return_value={
                **current, 'review_source_sha256': {'asset.py': 'c' * 64}}):
            with self.assertRaisesRegex(RuntimeError, 'binding changed before capture'):
                verify_capture_start(*args)
        bicycle.attributes['role_name'] = 'wrong'
        with patch('electric_runner.bind_asset', return_value=current):
            with self.assertRaisesRegex(RuntimeError, 'binding changed before capture'):
                verify_capture_start(*args)
        bicycle.attributes['role_name'] = 'c230207_reviewed_electric_subject'
        bicycle.parent = Actor(99, 'vehicle.other')
        with patch('electric_runner.bind_asset', return_value=current):
            with self.assertRaisesRegex(RuntimeError, 'binding changed before capture'):
                verify_capture_start(*args)
        bicycle.parent = None
        operator.attributes['role_name'] = 'wrong'
        with patch('electric_runner.bind_asset', return_value=current):
            with self.assertRaisesRegex(RuntimeError, 'operator type, role or attachment'):
                verify_capture_start(*args)
        operator.attributes['role_name'] = 'c230207_mounted_operator'
        operator.parent = bicycle
        mounted_args = (*args[:7], 'c230207_mounted_operator', 'mounted_sidewalk',
                        {'operator_mount_review': {'source_path': 'mount.json'}})
        with patch('electric_runner.bind_asset', return_value=current), patch(
                'electric_runner.mounted_operator_plan',
                return_value={'source_path': 'mount.json'}):
            self.assertEqual(verify_capture_start(*mounted_args), current)
        spawned_identity = {'asset.py': ('spawned',)}
        with patch('electric_runner.bind_asset', return_value=current), patch(
                'electric_runner.mounted_operator_plan',
                return_value={'source_path': 'mount.json'}), patch(
                'electric_runner._source_identities',
                side_effect=[spawned_identity, {'asset.py': ('swapped',)}]):
            with self.assertRaisesRegex(RuntimeError,
                                        'source identity changed during capture readback'):
                verify_capture_start(*mounted_args, spawned_identity)
        with patch('electric_runner.bind_asset', return_value=current), patch(
                'electric_runner.mounted_operator_plan',
                return_value={'source_path': 'changed.json'}):
            with self.assertRaisesRegex(RuntimeError, 'rider mount changed before capture'):
                verify_capture_start(*mounted_args)

    def test_capture_end_rechecks_source_and_mount_before_seal(self):
        bicycle = Actor(17, 'vehicle.reviewed.ebike')
        bicycle.attributes = {'role_name': 'c230207_reviewed_electric_subject'}
        bicycle.parent = None
        operator = Actor(18, 'walker.pedestrian.0001')
        operator.attributes = {'role_name': 'c230207_mounted_operator'}
        operator.parent = bicycle
        bound = {'machine_class': 'electric_bicycle',
                 'blueprint_id': bicycle.type_id,
                 'review_source_sha256': {'asset.py': 'a' * 64},
                 'review_sha256': 'b' * 64,
                 'live_blueprint_verified': True}
        spawned = {**bound, 'native_actor_id': bicycle.id}
        mount = {'source_path': 'mount.json'}
        args = (object(), 'electric_bicycle', {}, Path('/unused'), spawned,
                bicycle, operator, 'c230207_mounted_operator',
                'mounted_sidewalk', {'operator_mount_review': mount})
        with patch('electric_runner.bind_asset', return_value=bound), patch(
                'electric_runner.mounted_operator_plan', return_value=mount):
            self.assertEqual(verify_capture_end(*args, 600), bound)
            with self.assertRaisesRegex(RuntimeError, 'before all source frames'):
                verify_capture_end(*args, 599)
        with patch('electric_runner.bind_asset', return_value=bound), patch(
                'electric_runner._source_identities',
                return_value={'asset.py': ('replacement',)}):
            with self.assertRaisesRegex(RuntimeError, 'binding changed at capture end'):
                verify_capture_end(*args, 600, {'asset.py': ('spawned',)})
        with patch('electric_runner.bind_asset', return_value={
                **bound, 'review_source_sha256': {'asset.py': 'c' * 64}}), patch(
                'electric_runner.mounted_operator_plan', return_value=mount):
            with self.assertRaisesRegex(RuntimeError, 'binding changed at capture end'):
                verify_capture_end(*args, 600)
        with patch('electric_runner.bind_asset', return_value=bound), patch(
                'electric_runner.mounted_operator_plan',
                return_value={'source_path': 'changed.json'}):
            with self.assertRaisesRegex(RuntimeError, 'binding changed at capture end'):
                verify_capture_end(*args, 600)

    def test_spawned_device_type_role_and_attachment_readback(self):
        device = Actor(17, 'vehicle.reviewed.escooter')
        device.attributes = {'role_name': 'c230207_reviewed_electric_subject'}
        device.parent = None
        self.assertIs(verify_spawned_device(device, device.type_id), device)
        for type_id, role, parent in (
                ('vehicle.other', 'c230207_reviewed_electric_subject', None),
                (device.type_id, 'wrong', None),
                (device.type_id, 'c230207_reviewed_electric_subject', Actor(99, 'vehicle.other'))):
            with self.subTest(type_id=type_id, role=role, parent=parent):
                device.type_id = type_id
                device.attributes['role_name'] = role
                device.parent = parent
                with self.assertRaisesRegex(RuntimeError, 'device type, role or attachment'):
                    verify_spawned_device(device, 'vehicle.reviewed.escooter')

    def test_spawned_operator_type_role_and_attachment_readback(self):
        machine = Actor(17, 'vehicle.reviewed.escooter')
        for behavior, role, parent in (
                ('mounted_sidewalk', 'c230207_mounted_operator', machine),
                ('walk_cycle', 'c230207_dismounted_operator', None)):
            with self.subTest(behavior=behavior):
                operator = Actor(18, 'walker.pedestrian.0001')
                operator.attributes = {'role_name': role}
                operator.parent = parent
                self.assertIs(verify_spawned_operator(operator, role, behavior, machine), operator)
                for changed in ('type', 'role', 'parent'):
                    candidate = Actor(18, operator.type_id)
                    candidate.attributes = dict(operator.attributes)
                    candidate.parent = operator.parent
                    if changed == 'type':
                        candidate.type_id = 'walker.pedestrian.0002'
                    elif changed == 'role':
                        candidate.attributes['role_name'] = 'wrong'
                    else:
                        candidate.parent = machine if parent is None else None
                    with self.subTest(changed=changed), self.assertRaisesRegex(
                            RuntimeError, 'operator type, role or attachment'):
                        verify_spawned_operator(candidate, role, behavior, machine)

    def test_exact_case_identity_bound_before_native_world_access(self):
        base = {'law_id': 'LVMC-11-40-180-A', 'cell_id': 'C230207',
                'actor': 'cycle_or_scooter_operator'}
        for kind in ('electric_bicycle', 'electric_scooter'):
            for behavior in ('walk_cycle', 'mounted_sidewalk'):
                case = ('training__C230207__LVMC-11-40-180-A__cycle_or_scooter_operator'
                        f'__{kind}_{behavior}')
                config = {**base, 'case_id': case}
                self.assertEqual(selected_case_identity(config, behavior, kind), case)
                for field, wrong in [('case_id', case + '_other'),
                                     ('law_id', 'LVMC-11-40-180-C'),
                                     ('cell_id', 'C230266'),
                                     ('actor', 'motor_vehicle_driver')]:
                    with self.subTest(kind=kind, behavior=behavior, field=field):
                        with self.assertRaisesRegex(ValueError, 'case identity differs'):
                            selected_case_identity({**config, field: wrong}, behavior, kind)

    def test_class_specific_config_and_capture_plan(self):
        for kind in ('electric_bicycle', 'electric_scooter'):
            config = {'machine_class': kind,
                      'electric_asset_review': {'machine_class': kind},
                      'electric_asset_source_root': '/external/reviewed-assets'}
            self.assertEqual(electric_config(config)[0], kind)
        self.assertEqual(check()['frames'], 600)
        self.assertEqual(len(check()['cameras']), 4)
        self.assertEqual(behavior_plan('mounted_sidewalk')['target_speed_mps'],
                         behavior_plan('walk_cycle')['target_speed_mps'])
        self.assertEqual(behavior_plan('walk_cycle', 1.8)['operator_start_xy_m'],
                         [-65, -4.2])
        self.assertEqual(behavior_plan('mounted_sidewalk', 2.7)['target_speed_mps'],
                         2.7)
        self.assertEqual(behavior_plan('walk_cycle', 2.3, -58)['cycle_start_xy_m'],
                         [-58, -5])
        self.assertEqual(behavior_plan('walk_cycle', 2.3, -58)['operator_start_xy_m'],
                         [-58, -4.2])
        for speed, start in ((float('nan'), -65), (4.1, -65), (2.3, float('inf')),
                             (2.3, -56), (True, -65)):
            with self.subTest(speed=speed, start=start), self.assertRaises(ValueError):
                behavior_plan('walk_cycle', speed, start)
        config = {'controlled_behavior': 'walk_cycle', 'candidate_id': 'fallback1',
                  'requested_speed_mps': 1.8, 'cycle_start_x_m': -65}
        self.assertEqual(selected_behavior_plan(config, 'walk_cycle')['target_speed_mps'], 1.8)
        self.assertEqual(selected_behavior_plan(config, 'walk_cycle')['operator_start_xy_m'],
                         [-65, -4.2])
        with self.assertRaisesRegex(ValueError, 'selected construction behavior differs'):
            selected_behavior_plan(config, 'mounted_sidewalk')

    def test_native_candidate_profile_rejected_before_carla_import(self):
        scratch = Path(__file__).resolve().parents[4] / '.runtime-work'
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            root = Path(folder)
            config = {'controlled_behavior': 'walk_cycle', 'candidate_id': 'fallback1',
                      'requested_speed_mps': 2.3, 'cycle_start_x_m': -65,
                      'cameras': [{'name': name, 'width': width, 'height': height}
                                  for name, width, height, *_ in CAMERAS]}
            (root / 'config.json').write_text(json.dumps(config) + '\n')
            with self.assertRaisesRegex(ValueError, 'Native candidate profile differs'):
                execute(root, 'localhost', 2000, 'walk_cycle')
            for candidate, speed, start in (
                    ('primary', 2.3, -65), ('fallback1', 1.8, -65),
                    ('fallback2', 2.7, -65), ('fallback3', 2.3, -58)):
                with self.subTest(candidate=candidate):
                    selected = {**config, 'candidate_id': candidate,
                                'requested_speed_mps': speed, 'cycle_start_x_m': start}
                    self.assertEqual(selected_behavior_plan(selected, 'walk_cycle')
                                     ['cycle_start_xy_m'][0], start)
                    with self.assertRaisesRegex(ValueError, 'Native candidate profile differs'):
                        selected_behavior_plan({**selected, 'requested_speed_mps': speed + .1},
                                               'walk_cycle')

    def test_unbound_or_relative_source_rejected(self):
        base = {'machine_class': 'electric_scooter',
                'electric_asset_review': {'machine_class': 'electric_scooter'},
                'electric_asset_source_root': '/external/reviewed-assets'}
        with self.assertRaisesRegex(ValueError, 'Absolute original'):
            electric_config({**base, 'electric_asset_source_root': 'reviewed-assets'})
        with self.assertRaisesRegex(ValueError, 'Exact electric asset review'):
            electric_config({**base, 'electric_asset_review': {'machine_class': 'electric_bicycle'}})
        with self.assertRaisesRegex(ValueError, 'Exact electric machine'):
            electric_config({**base, 'machine_class': 'human_propelled_bicycle'})

    def test_portable_original_asset_root_uses_explicit_local_environment(self):
        config = {'machine_class': 'electric_scooter',
                  'electric_asset_review': {'machine_class': 'electric_scooter'},
                  'electric_asset_source_root': None}
        with patch.dict('os.environ', {'CARLA_ELECTRIC_ASSET_SOURCE_ROOT': '/local/reviewed-assets'}):
            self.assertEqual(electric_config(config)[2].as_posix(), '/local/reviewed-assets')
        with patch.dict('os.environ', {'CARLA_ELECTRIC_ASSET_SOURCE_ROOT': 'relative-assets'}):
            with self.assertRaisesRegex(ValueError, 'Absolute original'):
                electric_config(config)
        with patch.dict('os.environ', {'CARLA_ELECTRIC_ASSET_SOURCE_ROOT': '/local/reviewed-assets'}):
            with self.assertRaisesRegex(ValueError, 'Exact electric asset review'):
                electric_config({**config, 'electric_asset_review': None})

    def test_recorded_context_joins_original_actor_and_review_sources(self):
        actor = Actor(17, 'vehicle.reviewed.escooter')
        bound = {'machine_class': 'electric_scooter',
                 'blueprint_id': actor.type_id, 'native_actor_id': actor.id,
                 'review_source_sha256': {'review.txt': 'a' * 64},
                 'review_sha256': 'b' * 64}
        readback = {'sign': {'id': '100'}, 'sidewalk': [{'lane_id': -2}]}
        plan = behavior_plan('walk_cycle')
        context = electric_context('electric_scooter', bound, actor, readback,
                                   'walk_cycle', Actor(18, 'walker.pedestrian.0001'), plan)
        self.assertEqual(context['rider_class'], 'electric_scooter')
        self.assertEqual(context['electric_asset_binding']['native_actor_id'], 17)
        self.assertEqual(context['operator_actor_id'], 18)
        self.assertFalse(context['geographic_identity_verified'])
        self.assertFalse(context['physical_sign_pixels_verified'])
        with self.assertRaisesRegex(ValueError, 'does not join'):
            electric_context('electric_scooter', {**bound, 'native_actor_id': 19},
                             actor, readback, 'walk_cycle', None, plan)
        with self.assertRaisesRegex(ValueError, 'does not join'):
            electric_context('electric_scooter', {**bound, 'review_source_sha256': {}},
                             actor, readback, 'walk_cycle', None, plan)

    def test_mounted_operator_requires_source_bound_placement(self):
        scratch = Path(__file__).resolve().parents[4] / '.runtime-work' / 'c230207-electric-tests'
        scratch.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        source = root / 'asset_geometry.json'
        source.write_text('{"mount": "mounting diagram figure 2"}\n'
                          'rider_mount_geometry: {"locator":"mounting diagram figure 2",'
                          '"offset_xyz_m":[0,0,1.1],"yaw_deg":0}\n')
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        bound = {'review_source_sha256': {'asset_geometry.json': digest}}
        mount = {'source_path': 'asset_geometry.json', 'source_sha256': digest,
                 'locator': 'mounting diagram figure 2',
                 'offset_xyz_m': [0.0, 0.0, 1.1], 'yaw_deg': 0.0}
        self.assertEqual(mounted_operator_plan({'rider_mount': mount}, bound, root), mount)
        with self.assertRaisesRegex(ValueError, 'differs from reviewed source'):
            mounted_operator_plan({'rider_mount': {**mount, 'yaw_deg': 15}}, bound, root)
        with self.assertRaisesRegex(ValueError, 'differs from reviewed source'):
            mounted_operator_plan({'rider_mount': {**mount, 'offset_xyz_m': [0, 0, 1.2]}},
                                  bound, root)
        original = source.read_bytes()
        for replacement in (b'{"mount":"mounting diagram figure 2"}\n',
                            original + original.splitlines()[-1] + b'\n'):
            with self.subTest(replacement=replacement):
                source.write_bytes(replacement)
                replacement_hash = hashlib.sha256(replacement).hexdigest()
                changed_mount = {**mount, 'source_sha256': replacement_hash}
                changed_bound = {'review_source_sha256': {'asset_geometry.json': replacement_hash}}
                with self.assertRaisesRegex(ValueError, 'One reviewed electric rider mount geometry'):
                    mounted_operator_plan({'rider_mount': changed_mount}, changed_bound, root)
        duplicate = original.replace(b'"yaw_deg":0}', b'"yaw_deg":15,"yaw_deg":0}')
        source.write_bytes(duplicate)
        duplicate_hash = hashlib.sha256(duplicate).hexdigest()
        with self.assertRaisesRegex(ValueError, 'duplicate key'):
            mounted_operator_plan(
                {'rider_mount': {**mount, 'source_sha256': duplicate_hash}},
                {'review_source_sha256': {'asset_geometry.json': duplicate_hash}}, root)
        source.write_bytes(original)
        for changed in ({**mount, 'source_sha256': 'b' * 64},
                        {**mount, 'locator': ''},
                        {**mount, 'locator': 'unreviewed mounting figure'},
                        {**mount, 'offset_xyz_m': [float('nan'), 0, 1]},
                        {**mount, 'offset_xyz_m': [0, 0, 4]}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                mounted_operator_plan({'rider_mount': changed}, bound, root)
        with self.assertRaisesRegex(ValueError, 'mount plan required'):
            mounted_operator_plan({}, bound, root)
        source.write_text('{"mount": "mounting diagram figure 2", "changed": true}\n')
        with self.assertRaisesRegex(ValueError, 'source changed after asset binding'):
            mounted_operator_plan({'rider_mount': mount}, bound, root)
        actor = Actor(17, 'vehicle.reviewed.escooter')
        joined = {**bound, 'machine_class': 'electric_scooter',
                  'blueprint_id': actor.type_id, 'native_actor_id': actor.id,
                  'review_sha256': 'b' * 64}
        plan = {**behavior_plan('mounted_sidewalk'), 'operator_mount_review': mount}
        context = electric_context('electric_scooter', joined, actor,
                                   {'sign': {}, 'sidewalk': []},
                                   'mounted_sidewalk', Actor(18, 'walker.pedestrian.0001'), plan)
        self.assertEqual(context['operator_actor_id'], 18)
        self.assertEqual(context['operator_attachment_mode'], 'rigid_relative')
        with self.assertRaisesRegex(ValueError, 'operator construction missing'):
            electric_context('electric_scooter', joined, actor,
                             {'sign': {}, 'sidewalk': []},
                             'mounted_sidewalk', None, plan)

    def test_mounted_operator_is_spawned_rigidly_on_reviewed_device(self):
        class World:
            def __init__(self, parent_id=17):
                self.parent_id = parent_id

            def spawn_actor(self, blueprint, transform, **kwargs):
                self.call = blueprint, transform, kwargs
                actor = Actor(19, 'walker.pedestrian.0001')
                actor.parent = Actor(self.parent_id, 'vehicle.reviewed.escooter')
                actor.destroy = lambda: setattr(actor, 'destroyed', True)
                self.actor = actor
                return actor

        carla = SimpleNamespace(
            Location=lambda **kw: kw, Rotation=lambda **kw: kw,
            Transform=lambda location, rotation: (location, rotation),
            AttachmentType=SimpleNamespace(Rigid='rigid'))
        world = World()
        machine = Actor(17, 'vehicle.reviewed.escooter')
        walker = object()
        mount = {'offset_xyz_m': [0.1, 0.0, 1.2], 'yaw_deg': 5}
        operator = spawn_mounted_operator(world, carla, walker, machine, mount)
        self.assertEqual(operator.id, 19)
        self.assertIs(world.call[0], walker)
        self.assertEqual(world.call[1], ({'x': 0.1, 'y': 0.0, 'z': 1.2}, {'yaw': 5}))
        self.assertIs(world.call[2]['attach_to'], machine)
        self.assertEqual(world.call[2]['attachment_type'], 'rigid')
        wrong_world = World(parent_id=99)
        with self.assertRaisesRegex(RuntimeError, 'attachment readback failed'):
            spawn_mounted_operator(wrong_world, carla, walker, machine, mount)
        self.assertTrue(wrong_world.actor.destroyed)
