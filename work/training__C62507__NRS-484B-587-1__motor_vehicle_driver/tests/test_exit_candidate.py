import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'native'))
from exit_candidate import CAMERAS, FRAMES, ROUTE_ROADS, measure, target
import exit_geometry
from exit_geometry import check as geometry_check, open_drive
from exit_finalize import (AUTHORITY, CAPTURED, _original_device_profile,
                           _review_frame_rgb_evidence, _reviewed_device_frame,
                           _verify_original_device_trace,
                           _verify_original_capture,
                           _verify_motion_trace, observation)
from exit_comparison import compare_facts
from finalize import report as exit_report
from exit_runner import (check as runner_check, config_sha256, control as exit_control,
                         survey_exit_path, survey_native_connectivity,
                         validate_camera_image)


def make_sources(mode):
    road = b'<OpenDRIVE>exit candidate only</OpenDRIVE>\n'
    context = {'source_kind': 'synthetic_cpu',
               'road_source_sha256': hashlib.sha256(road).hexdigest(),
               'controlled_access_highway': True, 'device_official': True,
               'device_erected': True, 'device_indicates_exit': True,
               'highway_edge_y_m': -3.5,
               'indicated_exit_x_interval_m': [-1, 1]}
    for name in ('controlled_access_designation_sha256',
                 'official_device_authority_sha256', 'device_content_sha256',
                 'device_erection_sha256', 'exit_extent_source_sha256'):
        context[name] = hashlib.sha256(name.encode()).hexdigest()
    poses, frames = [], []
    for index in range(FRAMES):
        native = index + 100
        request = target(mode, index)
        cameras = {name: native for name in CAMERAS}
        poses.append({'video_frame': index, 'native_frame': native,
                      'time_s': index / 20, 'vehicle_id': 77,
                      'center_xy_m': [request['x_m'], request['y_m']],
                      'footprint_half_width_m': 1,
                      'footprint_half_length_m': 2,
                      'footprint_m': {'min_x': request['x_m'] - 2,
                                      'max_x': request['x_m'] + 2,
                                      'min_y': request['y_m'] - 1,
                                      'max_y': request['y_m'] + 1},
                      'camera_native_frames': cameras})
        frames.append({'video_frame': index, 'native_frame': native,
                       'time_s': index / 20, 'camera_native_frames': cameras})
    encode = lambda values: ''.join(json.dumps(row) + '\n' for row in values).encode()
    return encode(poses), encode(frames), json.dumps(context).encode(), road


class ExitCandidate(unittest.TestCase):
    def test_original_reviewed_frame_binds_captured_sign_actor(self):
        _, frames_raw, _, _ = make_sources('indicated_exit')
        frame_rows = [json.loads(line) for line in frames_raw.splitlines()]
        poses = [{'video_frame': frame['video_frame'],
                  'native_frame': frame['native_frame'],
                  'time_s': frame['time_s'], 'device_actor_id': 99}
                 for frame in frame_rows]
        encode = lambda rows: ''.join(json.dumps(row) + '\n' for row in rows).encode()
        review = {'video_frame': 100, 'native_frame': 200, 'time_s': 5,
                  'device_actor_id': 99, 'device_visible': True,
                  'exit_indication_visible': True}
        device = {'overview_sha256': 'a' * 64, 'visual_observation': review}
        inventory = {'device_actor_id': 99}
        event = {'video_frame': 172}
        facts = _reviewed_device_frame(device, frames_raw, event,
                                       inventory, encode(poses))
        self.assertEqual(facts['device_actor_id'], 99)
        self.assertEqual(facts['device_pose_sha256'], hashlib.sha256(encode(poses)).hexdigest())
        damaged = json.loads(json.dumps(device))
        damaged['visual_observation']['device_actor_id'] = 101
        with self.assertRaisesRegex(ValueError, 'actor/frame source differs'):
            _reviewed_device_frame(damaged, frames_raw, event, inventory, encode(poses))
        damaged_poses = json.loads(json.dumps(poses))
        damaged_poses[100]['device_actor_id'] = 101
        with self.assertRaisesRegex(ValueError, 'actor/frame source differs'):
            _reviewed_device_frame(device, frames_raw, event, inventory, encode(damaged_poses))
        damaged_poses = json.loads(json.dumps(poses))
        damaged_poses[100]['native_frame'] += 1
        with self.assertRaisesRegex(ValueError, 'actor/frame source differs'):
            _reviewed_device_frame(device, frames_raw, event, inventory, encode(damaged_poses))

    def test_original_device_trace_joins_all_native_frames_and_inventory(self):
        _, frames_raw, _, _ = make_sources('indicated_exit')
        frames = [json.loads(line) for line in frames_raw.splitlines()]
        inventory = {'device_actor_id': 99,
                     'device_blueprint_id': 'static.prop.traffic_sign',
                     'device_location_m': [0.0, -5.0, 1.0],
                     'device_yaw_deg': 30.0,
                     'device_pitch_deg': 2.0, 'device_roll_deg': -3.0}
        records = [{'native_frame': frame['native_frame'],
                    'video_frame': frame['video_frame'],
                    'time_s': frame['time_s'], 'device_actor_id': 99,
                    'device_blueprint_id': inventory['device_blueprint_id'],
                    'location_m': inventory['device_location_m'],
                    'yaw_deg': inventory['device_yaw_deg'],
                    'pitch_deg': inventory['device_pitch_deg'],
                    'roll_deg': inventory['device_roll_deg']}
                   for frame in frames]
        encode = lambda rows: ''.join(json.dumps(row) + '\n' for row in rows).encode()
        joined = _verify_original_device_trace(encode(records), frames_raw, inventory)
        self.assertEqual(joined['joined_frames'], 600)
        for change in ({'native_frame': 777}, {'device_actor_id': 100},
                       {'device_blueprint_id': 'static.prop.other'},
                       {'location_m': [1, -5, 1]}, {'yaw_deg': 120},
                       {'pitch_deg': 12}, {'roll_deg': 10},
                       {'time_s': 99}):
            damaged = json.loads(json.dumps(records))
            damaged[300].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(
                    ValueError, 'device pose/frame join differs'):
                _verify_original_device_trace(encode(damaged), frames_raw, inventory)
        with self.assertRaisesRegex(ValueError, 'device pose trace coverage missing'):
            _verify_original_device_trace(encode(records[:-1]), frames_raw, inventory)

    def test_original_reviewed_sign_region_uses_decoded_rgb_pixels(self):
        rgb = bytes(range(36))
        decoded = SimpleNamespace(returncode=0, stdout=rgb, stderr=b'')
        with patch('exit_finalize.subprocess.run', return_value=decoded):
            evidence = _review_frame_rgb_evidence('overview.mkv', 100, (4, 3),
                                                  [1, 1, 3, 3])
            expected = rgb[15:21] + rgb[27:33]
            self.assertEqual(evidence['frame_rgb_sha256'], hashlib.sha256(rgb).hexdigest())
            self.assertEqual(evidence['region_rgb_sha256'], hashlib.sha256(expected).hexdigest())
            self.assertEqual(evidence['bbox_xyxy_px'], [1, 1, 3, 3])
            for bbox in ([1, 1, 5, 3], [2, 1, 2, 3], [1.0, 1, 3, 3]):
                with self.subTest(bbox=bbox), self.assertRaisesRegex(
                        ValueError, 'pixel region invalid'):
                    _review_frame_rgb_evidence('overview.mkv', 100, (4, 3), bbox)
            self.assertNotIn('region_rgb_sha256', _review_frame_rgb_evidence(
                'overview.mkv', 100, (4, 3)))

    def test_original_device_profile_binds_prop_to_reviewed_exit(self):
        inventory = {'device_blueprint_id': 'static.prop.trafficwarning',
                     'device_location_m': [0.0, -5.0, 1.0],
                     'device_yaw_deg': 30.0,
                     'device_pitch_deg': 2.0, 'device_roll_deg': -3.0}
        self.assertEqual(_original_device_profile(inventory, [-1, 1]), {
            'blueprint_id': inventory['device_blueprint_id'],
            'location_m': inventory['device_location_m'],
            'yaw_deg': inventory['device_yaw_deg'],
            'pitch_deg': inventory['device_pitch_deg'],
            'roll_deg': inventory['device_roll_deg']})
        for damaged in ({'device_blueprint_id': 'vehicle.tesla.model3'},
                        {'device_location_m': [4.0, -5.0, 1.0]},
                        {'device_location_m': [float('nan'), -5.0, 1.0]},
                        {'device_location_m': [0.0, -5.0]},
                        {'device_yaw_deg': float('nan')},
                        {'device_pitch_deg': float('nan')},
                        {'device_roll_deg': None}):
            with self.subTest(damaged=damaged), self.assertRaisesRegex(
                    ValueError, 'device prop/placement differs'):
                _original_device_profile({**inventory, **damaged}, [-1, 1])

    def test_original_camera_packet_matches_frame_time_and_bgra_contract(self):
        spec = {'width': 2, 'height': 3}
        image = SimpleNamespace(frame=101, width=2, height=3,
                                timestamp=12.05, raw_data=b'\x00' * 24)
        self.assertTrue(validate_camera_image(image, 'overview', spec, 101, 12.05))
        for changed, error in (({'frame': 102}, 'frame mismatch'),
                               ({'width': 3}, 'dimensions mismatch'),
                               ({'height': 2}, 'dimensions mismatch'),
                               ({'raw_data': b'\x00' * 23}, 'BGRA payload mismatch'),
                               ({'timestamp': 12.10}, 'timestamp mismatch'),
                               ({'timestamp': float('nan')}, 'timestamp mismatch')):
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(RuntimeError, error):
                    validate_camera_image(SimpleNamespace(**{**image.__dict__, **changed}),
                                          'overview', spec, 101, 12.05)

    def test_original_vehicle_road_occupancy_uses_measured_poses(self):
        for mode, branch_road in (('indicated_exit', 4), ('outside_exit', 5)):
            with self.subTest(mode=mode):
                poses_raw, frames_raw, context_raw, road_raw = make_sources(mode)
                poses = [json.loads(line) for line in poses_raw.splitlines()]
                context = json.loads(context_raw)
                context.update(source_kind='original_native', exit_mode=mode)
                context_raw = json.dumps(context).encode()
                for index, pose in enumerate(poses):
                    highway_road, _, frontage_road = ROUTE_ROADS[mode]
                    road_id = (highway_road if index < 100 else
                               frontage_road if index >= 500 else branch_road)
                    pose['road_waypoint'] = {'road_id': road_id, 'lane_id': -1,
                                             'distance_m': 0.2}
                encode = lambda rows: ''.join(json.dumps(row) + '\n' for row in rows).encode()
                facts = measure(encode(poses), frames_raw, context_raw, road_raw)
                self.assertEqual(facts['road_occupancy']['branch_road_id'], branch_road)
                self.assertEqual(facts['road_occupancy']['frames'], FRAMES)
                self.assertEqual(facts['road_occupancy']['transition_frames'], [100, 500])
                damaged = json.loads(json.dumps(poses))
                del damaged[300]['road_waypoint']
                with self.assertRaisesRegex(ValueError, 'road projection missing'):
                    measure(encode(damaged), frames_raw, context_raw, road_raw)
                damaged = json.loads(json.dumps(poses))
                for pose in damaged[100:500]:
                    pose['road_waypoint']['road_id'] = highway_road
                with self.assertRaisesRegex(ValueError, 'road sequence missing'):
                    measure(encode(damaged), frames_raw, context_raw, road_raw)
                damaged = json.loads(json.dumps(poses))
                for pose in damaged[500:]:
                    pose['road_waypoint']['road_id'] = branch_road
                with self.assertRaisesRegex(ValueError, 'road sequence missing'):
                    measure(encode(damaged), frames_raw, context_raw, road_raw)
                for index, wrong in ((200, highway_road), (400, frontage_road),
                                     (550, highway_road), (250, 99)):
                    damaged = json.loads(json.dumps(poses))
                    damaged[index]['road_waypoint']['road_id'] = wrong
                    with self.assertRaisesRegex(ValueError, 'road sequence missing'):
                        measure(encode(damaged), frames_raw, context_raw, road_raw)
                damaged = json.loads(json.dumps(poses))
                for pose in damaged[150:]:
                    pose['road_waypoint']['road_id'] = frontage_road
                with self.assertRaisesRegex(ValueError, 'road sequence missing'):
                    measure(encode(damaged), frames_raw, context_raw, road_raw)

    def test_original_capture_seal_binds_saved_sources(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work' / 'c62507-exit-tests'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as temp:
            root = Path(temp)
            for name in CAPTURED:
                (root / name).write_bytes(('original ' + name).encode())
            hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                      for name in CAPTURED}
            config = json.loads((Path(__file__).resolve().parents[1] /
                'exit-candidate' / 'indicated_exit.json').read_text())
            (root / 'config.json').write_text(json.dumps(config) + '\n')
            binding = {'case_id': config['case_id'], 'candidate_id': config['candidate_id'],
                       'exit_mode': config['exit_mode'], 'config_sha256': config_sha256(config),
                       'authored_road_sha256': hashlib.sha256(open_drive().encode()).hexdigest()}
            provenance = {'provenance_kind': 'native', 'diagnostic_fixture': False,
                          **binding}
            (root / 'acquisition-provenance.json').write_text(json.dumps(provenance) + '\n')
            (root / 'acquisition-context.json').write_text(json.dumps(binding) + '\n')
            sources = dict(hashes)
            sources['acquisition-provenance.json'] = hashlib.sha256(
                (root / 'acquisition-provenance.json').read_bytes()).hexdigest()
            sources['acquisition-context.json'] = hashlib.sha256(
                (root / 'acquisition-context.json').read_bytes()).hexdigest()
            seal = {'format': 'worker-sealed-capture', 'provenance_kind': 'native',
                    'diagnostic_fixture': False, 'frames': 600,
                    'restoration': {'restored': True},
                    'encoder_exit_codes': {name: 0 for name in CAMERAS},
                    'sources': sources}
            with self.assertRaisesRegex(ValueError, 'Missing original exit source'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            (root / 'capture-seal.json').write_text(json.dumps(seal) + '\n')
            capture_binding = _verify_original_capture(root, hashes, 'indicated_exit')
            self.assertEqual(len(capture_binding['capture_seal_sha256']), 64)
            self.assertEqual(capture_binding['authored_road_sha256'],
                             binding['authored_road_sha256'])
            (root / 'acquisition-context.json').write_text(json.dumps({
                **binding, 'authored_road_sha256': '0' * 64}) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture/config binding differs'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            (root / 'acquisition-context.json').write_text(json.dumps(binding) + '\n')
            (root / 'acquisition-provenance.json').write_text(json.dumps({
                **provenance, 'authored_road_sha256': '0' * 64}) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture/config binding differs'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            (root / 'acquisition-provenance.json').write_text(json.dumps(provenance) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture/config binding differs'):
                _verify_original_capture(root, hashes, 'outside_exit')
            altered = json.loads(json.dumps(seal))
            (root / 'acquisition-context.json').write_text(json.dumps({
                **binding, 'config_sha256': '0' * 64}) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture/config binding differs'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            (root / 'acquisition-context.json').write_text(json.dumps(binding) + '\n')
            altered_provenance = {**provenance, 'exit_mode': 'outside_exit'}
            (root / 'acquisition-provenance.json').write_text(json.dumps(altered_provenance) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture/config binding differs'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            (root / 'acquisition-provenance.json').write_text(json.dumps(provenance) + '\n')
            altered = json.loads(json.dumps(seal))
            altered['sources']['acquisition-context.json'] = '0' * 64
            (root / 'capture-seal.json').write_text(json.dumps(altered) + '\n')
            with self.assertRaisesRegex(ValueError, 'acquisition context differs'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            (root / 'capture-seal.json').write_text(json.dumps(seal) + '\n')
            altered = json.loads(json.dumps(seal))
            altered['sources']['overview.mkv'] = '0' * 64
            (root / 'capture-seal.json').write_text(json.dumps(altered) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture source differs: overview.mkv'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            altered['sources']['overview.mkv'] = hashes['overview.mkv']
            altered['sources']['trace.jsonl'] = '0' * 64
            (root / 'capture-seal.json').write_text(json.dumps(altered) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture source differs: trace.jsonl'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            altered = json.loads(json.dumps(seal))
            altered['restoration']['restored'] = False
            (root / 'capture-seal.json').write_text(json.dumps(altered) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture seal incomplete'):
                _verify_original_capture(root, hashes, 'indicated_exit')
            (root / 'capture-seal.json').write_text(json.dumps(seal) + '\n')
            provenance['diagnostic_fixture'] = True
            (root / 'acquisition-provenance.json').write_text(json.dumps(provenance) + '\n')
            with self.assertRaisesRegex(ValueError, 'capture seal incomplete'):
                _verify_original_capture(root, hashes, 'indicated_exit')

    def test_original_motion_trace_joins_pose_frame_and_saved_speed(self):
        poses_raw, frames_raw, _, _ = make_sources('indicated_exit')
        poses = [json.loads(line) for line in poses_raw.splitlines()]
        trace = []
        for index, pose in enumerate(poses):
            xy = pose['center_xy_m']
            previous = poses[max(0, index - 1)]['center_xy_m']
            speed = 0 if index == 0 else 20 * sum(
                (xy[axis] - previous[axis]) ** 2 for axis in (0, 1)) ** .5
            trace.append({'frame': pose['native_frame'], 'time_s': pose['time_s'],
                          'position_m': [*xy, 1.0], 'speed_mps': speed})
        encode = lambda rows: ''.join(json.dumps(row) + '\n' for row in rows).encode()
        joined = _verify_motion_trace(encode(trace), poses_raw, frames_raw)
        self.assertEqual(joined['joined_frames'], 600)
        self.assertEqual(joined['trace_sha256'], hashlib.sha256(encode(trace)).hexdigest())
        changed = json.loads(json.dumps(trace))
        changed[300]['position_m'][0] += 5
        with self.assertRaisesRegex(ValueError, 'trace/pose join differs'):
            _verify_motion_trace(encode(changed), poses_raw, frames_raw)
        changed = json.loads(json.dumps(trace))
        changed[300]['speed_mps'] += 5
        with self.assertRaisesRegex(ValueError, 'trace speed differs'):
            _verify_motion_trace(encode(changed), poses_raw, frames_raw)
        changed = json.loads(json.dumps(trace))
        changed[300]['frame'] += 1
        with self.assertRaisesRegex(ValueError, 'trace/pose join differs'):
            _verify_motion_trace(encode(changed), poses_raw, frames_raw)
        with self.assertRaisesRegex(ValueError, 'trace coverage missing'):
            _verify_motion_trace(encode(trace[:-1]), poses_raw, frames_raw)

    def test_native_survey_tracks_both_authored_exit_centerlines(self):
        carla = SimpleNamespace(
            Location=lambda **values: SimpleNamespace(**values),
            LaneType=SimpleNamespace(Driving='driving'))

        class Map:
            def __init__(self, middle_road, offset=0):
                self.middle_road = middle_road
                self.offset = offset
                self.calls = []

            def get_waypoint(self, point, **kwargs):
                self.calls.append((point.x, point.y, kwargs))
                road_id = (self.middle_road if len(self.calls) == 2 else
                           ROUTE_ROADS[mode][0] if len(self.calls) == 1 else
                           ROUTE_ROADS[mode][2])
                return SimpleNamespace(
                    road_id=road_id, lane_id=-1,
                    transform=SimpleNamespace(location=SimpleNamespace(
                        x=point.x + self.offset, y=point.y)))

        for mode, road_id in (('indicated_exit', 4), ('outside_exit', 5)):
            with self.subTest(mode=mode):
                mapping = Map(road_id)
                survey = survey_exit_path(mapping, carla, mode)
                self.assertEqual([row['frame'] for row in survey], [0, 300, 599])
                self.assertEqual(survey[1]['road_id'], road_id)
                self.assertAlmostEqual(survey[1]['x_m'], target(mode, 300)['x_m'])
                self.assertAlmostEqual(survey[1]['y_m'], target(mode, 300)['y_m'])
                self.assertEqual(mapping.calls[1][2]['lane_type'], 'driving')
                with self.assertRaisesRegex(RuntimeError, 'wrong paved road'):
                    survey_exit_path(Map(5 if road_id == 4 else 4), carla, mode)
                with self.assertRaisesRegex(RuntimeError, 'projected too far'):
                    survey_exit_path(Map(road_id, offset=4), carla, mode)

    def test_native_connectivity_requires_ordered_drivable_lane_graph(self):
        class Waypoint:
            def __init__(self, road_id, s):
                self.road_id, self.lane_id, self.section_id, self.s = road_id, -1, 0, s
                self.following = []

            def next(self, distance):
                self.assert_distance = distance
                return self.following

        class Map:
            def __init__(self, chain):
                self.waypoints = [Waypoint(road, i * 2) for i, road in enumerate(chain)]
                for current, following in zip(self.waypoints, self.waypoints[1:]):
                    current.following = [following]

            def get_waypoint_xodr(self, road_id, lane_id, s):
                return self.waypoints[0] if (road_id, lane_id) == (
                    self.waypoints[0].road_id, -1) else None

        for mode, branch in (('indicated_exit', 4), ('outside_exit', 5)):
            with self.subTest(mode=mode):
                highway, _, frontage = ROUTE_ROADS[mode]
                receipt = survey_native_connectivity(Map([highway, highway, branch, branch, frontage]), mode)
                self.assertTrue(receipt['verified'])
                self.assertEqual(receipt['road_sequence'], [highway, branch, frontage])
                for chain in ([highway, highway], [highway, branch],
                              [highway, frontage],
                              [highway, 5 if branch == 4 else 4, frontage],
                              [highway, branch, highway, frontage]):
                    with self.assertRaisesRegex(RuntimeError, 'connectivity missing'):
                        survey_native_connectivity(Map(chain), mode)
                broken = Map([highway, branch, frontage])
                broken.waypoints[1].following = []
                with self.assertRaisesRegex(RuntimeError, 'connectivity missing'):
                    survey_native_connectivity(broken, mode)
        with self.assertRaisesRegex(RuntimeError, 'anchor missing'):
            survey_native_connectivity(Map([2, 4, 2]), 'indicated_exit')

    def test_shared_authored_junctions_connect_both_exit_branches(self):
        raw = open_drive()
        plan = geometry_check()
        self.assertEqual(plan['authored_junction_ids'], [100, 101, 102, 103])
        self.assertEqual(plan['authored_lane_connections'], 8)
        self.assertEqual(plan['road_ids'], [1, 2, 4, 5, 6, 7, 8, 9])
        self.assertFalse(plan['native_lane_connectivity_verified'])
        for mode in ROUTE_ROADS:
            self.assertEqual(open_drive(), raw)
            self.assertEqual(runner_check(json.loads((Path(__file__).resolve().parents[1] /
                'exit-candidate' / (mode + '.json')).read_text()))['frames'], 600)
        broken = ET.fromstring(raw)
        broken.find("junction[@id='101']/connection/laneLink").set('to', '-2')
        with patch.object(exit_geometry, 'open_drive', return_value=ET.tostring(broken, encoding='unicode')):
            with self.assertRaisesRegex(ValueError, 'junction lane links differ'):
                geometry_check()
        broken = ET.fromstring(raw)
        broken.find("road[@id='5']/planView/geometry").set('x', '999')
        with patch.object(exit_geometry, 'open_drive', return_value=ET.tostring(broken, encoding='unicode')):
            with self.assertRaisesRegex(ValueError, 'junction endpoints differ'):
                geometry_check()

    def test_original_shaped_comparison_requires_each_mode_road_chain(self):
        def shaped(mode):
            facts = measure(*make_sources(mode))
            facts['source_kind'] = 'original_native'
            facts['access_review_status'] = 'independently_reviewed'
            facts['device_review_status'] = 'independently_reviewed'
            fixed = ('road.xodr', *AUTHORITY)
            facts['source_sha256'] = {name: hashlib.sha256(name.encode()).hexdigest()
                                      for name in fixed}
            facts['source_sha256'].update({name + '.mkv': hashlib.sha256(
                (mode + name).encode()).hexdigest() for name in CAMERAS})
            facts['source_sha256']['trace.jsonl'] = hashlib.sha256(
                (mode + 'trace').encode()).hexdigest()
            facts['source_sha256']['device-poses.jsonl'] = hashlib.sha256(
                (mode + 'device').encode()).hexdigest()
            facts['device_actor_id'] = 99
            facts['original_device_pose_join'] = {
                'device_pose_sha256': facts['source_sha256']['device-poses.jsonl'],
                'joined_frames': 600, 'device_actor_id': 99}
            facts['device_visual_review'] = {
                'video_frame': 100, 'native_frame': 200, 'time_s': 5,
                'overview_sha256': facts['source_sha256']['overview.mkv'],
                'device_actor_id': 99,
                'device_pose_sha256': facts['source_sha256']['device-poses.jsonl'],
                'frame_rgb_sha256': 'c' * 64,
                'region_rgb_sha256': 'd' * 64,
                'bbox_xyxy_px': [10, 10, 20, 20],
                'device_visible': True, 'exit_indication_visible': True}
            facts['original_capture_binding'] = {
                'capture_seal_sha256': 'a' * 64,
                'acquisition_provenance_sha256': 'b' * 64,
                'acquisition_context_sha256': 'c' * 64,
                'authored_road_sha256': hashlib.sha256(open_drive().encode()).hexdigest(),
                'candidate_config_sha256': config_sha256(json.loads(
                    (Path(__file__).resolve().parents[1] / 'exit-candidate' /
                     (mode + '.json')).read_text()))}
            facts['original_device_pixels_verified'] = True
            facts['original_device_profile'] = {
                'blueprint_id': 'static.prop.trafficwarning',
                'location_m': [0.0, -5.0, 1.0], 'yaw_deg': 30.0,
                'pitch_deg': 2.0, 'roll_deg': -3.0}
            facts['video_decode_verified'] = True
            facts['source_decode_receipts'] = {name: {
                'frames': 600, 'video_sha256': facts['source_sha256'][name + '.mkv'],
                'rgb_sequence_sha256': 'a' * 64, 'auditor_sha256': 'b' * 64,
                'dimensions': [1920, 1080] if name == 'overview' else [1280, 720]}
                for name in CAMERAS}
            facts['motion_trace_join'] = {
                'trace_sha256': facts['source_sha256']['trace.jsonl'],
                'joined_frames': 600}
            highway, branch, frontage = ROUTE_ROADS[mode]
            facts['road_occupancy'] = {
                'frames': 600, 'exit_mode': mode,
                'highway_road_id': highway, 'branch_road_id': branch,
                'frontage_road_id': frontage, 'transition_frames': [100, 500],
                'road_ids_sha256': 'e' * 64}
            return facts

        indicated = shaped('indicated_exit')
        outside = shaped('outside_exit')
        self.assertEqual(compare_facts(indicated, outside)['source_kind'], 'original_native')
        altered = json.loads(json.dumps(outside))
        del altered['device_visual_review']['region_rgb_sha256']
        with self.assertRaisesRegex(ValueError, 'reviewed pixels missing'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['original_device_pose_join']['device_pose_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'device pose join missing'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['device_visual_review']['device_actor_id'] = 100
        with self.assertRaisesRegex(ValueError, 'reviewed actor/frame source missing'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['device_visual_review']['device_pose_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'reviewed actor/frame source missing'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['device_visual_review']['bbox_xyxy_px'] = [1.5, 1, 2, 2]
        with self.assertRaisesRegex(ValueError, 'reviewed pixels missing'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['device_visual_review']['bbox_xyxy_px'] = [1900, 1, 1930, 2]
        with self.assertRaisesRegex(ValueError, 'region outside decoded frame'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['original_device_profile']['location_m'][0] = .5
        with self.assertRaisesRegex(ValueError, 'fixed device prop/placement differs'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['original_device_profile']['yaw_deg'] = 120.0
        with self.assertRaisesRegex(ValueError, 'fixed device prop/placement differs'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['original_device_profile']['pitch_deg'] = 12.0
        with self.assertRaisesRegex(ValueError, 'fixed device prop/placement differs'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['original_device_profile']['roll_deg'] = -10.0
        with self.assertRaisesRegex(ValueError, 'fixed device prop/placement differs'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['original_device_profile']['location_m'][0] = 5
        with self.assertRaisesRegex(ValueError, 'device profile missing'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['original_capture_binding']['candidate_config_sha256'] = (
            indicated['original_capture_binding']['candidate_config_sha256'])
        with self.assertRaisesRegex(ValueError, 'capture binding missing'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['original_capture_binding']['authored_road_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'capture binding missing'):
            compare_facts(indicated, altered)
        for field in ('highway_road_id', 'branch_road_id', 'frontage_road_id'):
            altered = json.loads(json.dumps(outside))
            altered['road_occupancy'][field] = indicated['road_occupancy'][field]
            with self.assertRaisesRegex(ValueError, 'road occupancy missing'):
                compare_facts(indicated, altered)
        for transitions in ([100, 100], [200, 500], [100, 550], [100, 500.0]):
            altered = json.loads(json.dumps(outside))
            altered['road_occupancy']['transition_frames'] = transitions
            with self.assertRaisesRegex(ValueError, 'road occupancy missing'):
                compare_facts(indicated, altered)

    def test_unselected_exit_comparison_checks_fixed_sources_and_contrast(self):
        indicated = measure(*make_sources('indicated_exit'))
        outside = measure(*make_sources('outside_exit'))
        fixed = ('road.xodr', *AUTHORITY)
        for facts in (indicated, outside):
            facts['source_sha256'] = {name: hashlib.sha256(name.encode()).hexdigest()
                                      for name in fixed}
            facts['source_sha256']['overview.mkv'] = hashlib.sha256(b'overview').hexdigest()
            facts['access_review_status'] = 'synthetic_diagnostic'
            facts['device_review_status'] = 'synthetic_diagnostic'
            facts['device_visual_review'] = {
                'video_frame': 100, 'native_frame': 200, 'time_s': 5,
                'overview_sha256': facts['source_sha256']['overview.mkv'],
                'device_visible': True, 'exit_indication_visible': True}
        comparison = compare_facts(indicated, outside)
        self.assertFalse(comparison['selected_for_delivery'])
        self.assertEqual(comparison['fixed_source_paths'], list(fixed))
        for changed in ({'highway_edge_y_m': -4.0},
                        {'indicated_exit_x_interval_m': [-2, 2]}):
            altered = json.loads(json.dumps(outside))
            altered['fixed_exit_geometry'].update(changed)
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'fixed highway edge or indicated extent differs'):
                compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['exit_events'][0]['within_indicated_exit'] = True
        with self.assertRaisesRegex(ValueError, 'classification differs from measured source'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['source_sha256']['device-content.txt'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'fixed source differs'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['device_visual_review']['video_frame'] = altered['exit_events'][0]['video_frame']
        with self.assertRaisesRegex(ValueError, 'device visual review missing'):
            compare_facts(indicated, altered)
        altered = json.loads(json.dumps(outside))
        altered['device_visual_review']['overview_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'device visual review missing'):
            compare_facts(indicated, altered)
        with self.assertRaisesRegex(ValueError, 'lacks indicated/outside contrast'):
            compare_facts(outside, indicated)
        altered = json.loads(json.dumps(outside))
        altered['source_kind'] = 'original_native'
        with self.assertRaisesRegex(ValueError, 'mixes original and diagnostic'):
            compare_facts(indicated, altered)
        original_shaped = json.loads(json.dumps(indicated))
        original_shaped['source_kind'] = 'original_native'
        original_shaped['original_device_profile'] = {
            'blueprint_id': 'static.prop.trafficwarning',
            'location_m': [0.0, -5.0, 1.0], 'yaw_deg': 30.0,
            'pitch_deg': 2.0, 'roll_deg': -3.0}
        original_shaped['source_sha256']['device-poses.jsonl'] = 'f' * 64
        original_shaped['device_actor_id'] = 99
        original_shaped['original_device_pose_join'] = {
            'device_pose_sha256': 'f' * 64, 'joined_frames': 600,
            'device_actor_id': 99}
        original_shaped['device_visual_review']['device_actor_id'] = 99
        original_shaped['device_visual_review']['device_pose_sha256'] = 'f' * 64
        with self.assertRaisesRegex(ValueError, 'capture binding missing'):
            compare_facts(original_shaped, original_shaped)
        original_shaped['original_capture_binding'] = {
            'capture_seal_sha256': 'a' * 64,
            'acquisition_provenance_sha256': 'b' * 64,
            'acquisition_context_sha256': 'c' * 64,
            'authored_road_sha256': hashlib.sha256(open_drive().encode()).hexdigest(),
            'candidate_config_sha256': config_sha256(json.loads(
                (Path(__file__).resolve().parents[1] / 'exit-candidate' /
                 'indicated_exit.json').read_text()))}
        with self.assertRaisesRegex(ValueError, 'reviewed pixels missing'):
            compare_facts(original_shaped, original_shaped)
        original_shaped['original_device_pixels_verified'] = True
        original_shaped['device_visual_review']['frame_rgb_sha256'] = 'c' * 64
        original_shaped['device_visual_review']['region_rgb_sha256'] = 'd' * 64
        original_shaped['device_visual_review']['bbox_xyxy_px'] = [10, 10, 20, 20]
        with self.assertRaisesRegex(ValueError, 'original exit source decodes missing'):
            compare_facts(original_shaped, original_shaped)
        original_shaped['video_decode_verified'] = True
        original_shaped['source_decode_receipts'] = {
            name: {'frames': 600, 'video_sha256': hashlib.sha256(name.encode()).hexdigest(),
                   'rgb_sequence_sha256': 'a' * 64, 'auditor_sha256': 'b' * 64,
                   'dimensions': [1920, 1080] if name == 'overview' else [1280, 720]}
            for name in CAMERAS}
        original_shaped['source_sha256'].update({
            name + '.mkv': hashlib.sha256(name.encode()).hexdigest() for name in CAMERAS})
        original_shaped['source_sha256']['trace.jsonl'] = 'd' * 64
        outside_shaped = json.loads(json.dumps(original_shaped))
        outside_shaped['original_capture_binding']['candidate_config_sha256'] = (
            config_sha256(json.loads((Path(__file__).resolve().parents[1] /
                'exit-candidate' / 'outside_exit.json').read_text())))
        with self.assertRaisesRegex(ValueError, 'motion trace join missing'):
            compare_facts(original_shaped, outside_shaped)
        original_shaped['motion_trace_join'] = {
            'trace_sha256': 'd' * 64, 'joined_frames': 600}
        outside_shaped['motion_trace_join'] = dict(original_shaped['motion_trace_join'])
        with self.assertRaisesRegex(ValueError, 'road occupancy missing'):
            compare_facts(original_shaped, outside_shaped)
        original_shaped['road_occupancy'] = {
            'frames': 600, 'exit_mode': 'indicated_exit',
            'highway_road_id': 1, 'branch_road_id': 4,
            'frontage_road_id': 2, 'transition_frames': [100, 500],
            'road_ids_sha256': 'e' * 64}
        outside_shaped['road_occupancy'] = {
            **original_shaped['road_occupancy'], 'exit_mode': 'outside_exit',
            'highway_road_id': 6, 'branch_road_id': 5, 'frontage_road_id': 9}
        outside_shaped['exit_events'][0]['within_indicated_exit'] = False
        outside_shaped['exit_events'][0]['measured_center_x_m'] += 60
        altered = json.loads(json.dumps(outside_shaped))
        altered['motion_trace_join']['trace_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'motion trace join missing'):
            compare_facts(original_shaped, altered)
        altered = json.loads(json.dumps(outside_shaped))
        altered['source_decode_receipts']['overview']['video_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'original exit source decode differs'):
            compare_facts(original_shaped, altered)

    def test_unselected_native_runner_plan_and_controller(self):
        package = Path(__file__).resolve().parents[1]
        for mode in ('indicated_exit', 'outside_exit'):
            materialized = json.loads((package / 'exit-candidate' /
                                       (mode + '.json')).read_text())
            self.assertEqual(materialized['status'],
                             'unselected_candidate_not_dispatchable')
            self.assertEqual(runner_check(materialized)['frames'], FRAMES)
        cameras = [{'name': name, 'width': 1920 if name == 'overview' else 1280,
                    'height': 1080 if name == 'overview' else 720, 'fov_deg': 90}
                   for name in CAMERAS]
        base = {'law_id': 'NRS-484B-587-1', 'cell_id': 'C62507',
                'actor': 'motor_vehicle_driver', 'rate_hz': 20,
                'duration_s': 30, 'steer_gain': 0.1, 'cameras': cameras}
        for mode in ('indicated_exit', 'outside_exit'):
            with self.subTest(mode=mode):
                config = {**base, 'case_id': 'candidate__' + mode,
                          'exit_mode': mode}
                plan = runner_check(config)
                self.assertEqual(plan['frames'], 600)
                self.assertEqual(plan['source_cameras'], CAMERAS)
                self.assertFalse(plan['original_physical_or_legal_status_verified'])
                first = target(mode, 0)
                subject = SimpleNamespace(
                    get_transform=lambda: SimpleNamespace(
                        location=SimpleNamespace(x=first['x_m'], y=first['y_m']),
                        rotation=SimpleNamespace(yaw=0)),
                    get_velocity=lambda: SimpleNamespace(x=0, y=0))
                request = exit_control(config, 0, subject)
                self.assertEqual(request['requested_x_m'], first['x_m'])
                self.assertEqual(request['requested_y_m'], first['y_m'])
                self.assertGreater(request['throttle'], 0)
                self.assertLessEqual(abs(request['steer']), 0.35)
        with self.assertRaisesRegex(ValueError, 'identity differs'):
            runner_check({**base, 'cell_id': 'C228131',
                          'case_id': 'candidate__indicated_exit',
                          'exit_mode': 'indicated_exit'})
        with self.assertRaisesRegex(ValueError, 'case'):
            runner_check({**base, 'case_id': 'candidate__indicated_exit',
                          'exit_mode': 'outside_exit'})
        for changed in ({'width': 640}, {'height': 480}, {'fov_deg': 0},
                        {'fov_deg': float('nan')}):
            damaged = [dict(camera) for camera in cameras]
            damaged[0].update(changed)
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'four-camera capture profile differs'):
                runner_check({**base, 'cameras': damaged,
                              'case_id': 'candidate__indicated_exit',
                              'exit_mode': 'indicated_exit'})

    def test_mirrored_indicated_and_outside_exit(self):
        geometry = geometry_check()
        self.assertTrue(geometry['exit_paving_crosses_edge'])
        self.assertTrue(geometry['outside_paving_crosses_edge'])
        self.assertAlmostEqual(geometry['indicated_exit_footprint_crossing_x_m'], 0)
        self.assertAlmostEqual(geometry['outside_exit_footprint_crossing_x_m'], 60)
        self.assertFalse(geometry['native_lane_connectivity_verified'])
        for mode, expected in (('indicated_exit', True), ('outside_exit', False)):
            with self.subTest(mode=mode):
                sources = make_sources(mode)
                receipt = measure(*sources)
                self.assertEqual(receipt['frame_count'], 600)
                self.assertEqual(receipt['four_camera_joins'], 2400)
                self.assertEqual(len(receipt['exit_events']), 1)
                self.assertEqual(receipt['exit_events'][0]['within_indicated_exit'], expected)
                self.assertFalse(receipt['physical_completion_verified'])
                self.assertIsNone(receipt['legal_result'])

    def test_missing_original_source_and_frame_join_rejected(self):
        pose, frame, context, road = make_sources('indicated_exit')
        damaged = json.loads(context)
        damaged.pop('exit_extent_source_sha256')
        with self.assertRaisesRegex(ValueError, 'exit_extent_source_sha256 missing'):
            measure(pose, frame, json.dumps(damaged).encode(), road)
        with self.assertRaisesRegex(ValueError, 'road source hash differs'):
            measure(pose, frame, context, b'other road')
        changed = [json.loads(line) for line in frame.splitlines()]
        changed[300]['camera_native_frames']['driver_reference'] = -1
        altered = ''.join(json.dumps(row) + '\n' for row in changed).encode()
        with self.assertRaisesRegex(ValueError, 'camera joins missing'):
            measure(pose, altered, context, road)

    def test_reverse_direction_and_multiple_exits_rejected(self):
        pose, frame, context, road = make_sources('indicated_exit')
        values = [json.loads(line) for line in pose.splitlines()]
        for value in values:
            value['center_xy_m'][1] = -9 - value['center_xy_m'][1]
            value['footprint_m']['min_y'] = value['center_xy_m'][1] - 1
            value['footprint_m']['max_y'] = value['center_xy_m'][1] + 1
        reversed_pose = ''.join(json.dumps(row) + '\n' for row in values).encode()
        with self.assertRaisesRegex(ValueError, 'Exactly one measured exit event'):
            measure(reversed_pose, frame, context, road)
        values = [json.loads(line) for line in pose.splitlines()]
        for value in values[400:]:
            frame_index = value['video_frame']
            if frame_index < 450:
                value['center_xy_m'][1] = -7.5 + 7.5 * (frame_index - 400) / 50
            elif frame_index < 500:
                value['center_xy_m'][1] = 0
            elif frame_index < 550:
                value['center_xy_m'][1] = -9 * (frame_index - 500) / 50
            else:
                value['center_xy_m'][1] = -9
            value['footprint_m']['min_y'] = value['center_xy_m'][1] - 1
            value['footprint_m']['max_y'] = value['center_xy_m'][1] + 1
        repeated = ''.join(json.dumps(row) + '\n' for row in values).encode()
        with self.assertRaisesRegex(ValueError, 'Exactly one measured exit event'):
            measure(repeated, frame, context, road)

    def test_teleported_pose_and_skipped_native_tick_rejected(self):
        pose, frame, context, road = make_sources('indicated_exit')
        values = [json.loads(line) for line in pose.splitlines()]
        values[300]['center_xy_m'][0] += 60
        values[300]['footprint_m']['min_x'] += 60
        values[300]['footprint_m']['max_x'] += 60
        altered = ''.join(json.dumps(row) + '\n' for row in values).encode()
        with self.assertRaisesRegex(ValueError, 'pose discontinuity'):
            measure(altered, frame, context, road)
        frames = [json.loads(line) for line in frame.splitlines()]
        for row in values[300:]:
            row['native_frame'] += 1
            row['camera_native_frames'] = {name: row['native_frame'] for name in CAMERAS}
        for row in frames[300:]:
            row['native_frame'] += 1
            row['camera_native_frames'] = {name: row['native_frame'] for name in CAMERAS}
        values[300]['center_xy_m'][0] -= 60
        values[300]['footprint_m']['min_x'] -= 60
        values[300]['footprint_m']['max_x'] -= 60
        altered_pose = ''.join(json.dumps(row) + '\n' for row in values).encode()
        altered_frames = ''.join(json.dumps(row) + '\n' for row in frames).encode()
        with self.assertRaisesRegex(ValueError, 'pose/frame join differs'):
            measure(altered_pose, altered_frames, context, road)

    def test_original_footprint_geometry_rejects_false_crossing(self):
        pose, frame, context, road = make_sources('indicated_exit')
        values = [json.loads(line) for line in pose.splitlines()]
        values[200]['footprint_half_width_m'] = 0.01
        altered = ''.join(json.dumps(row) + '\n' for row in values).encode()
        with self.assertRaisesRegex(ValueError, 'footprint dimensions differ'):
            measure(altered, frame, context, road)
        values[200]['footprint_half_width_m'] = 1
        values[200]['footprint_m']['min_y'] = values[200]['center_xy_m'][1] - 4
        altered = ''.join(json.dumps(row) + '\n' for row in values).encode()
        with self.assertRaisesRegex(ValueError, 'footprint dimensions differ'):
            measure(altered, frame, context, road)

    def test_separately_reviewed_exit_source_joins(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work' / 'c62507-exit-tests'
        scratch.mkdir(parents=True, exist_ok=True)
        for mode, indicated in (('indicated_exit', True), ('outside_exit', False)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(dir=scratch) as temp:
                root = Path(temp)
                poses, frames, _, road = make_sources(mode)
                data = {'actor-poses.jsonl': poses, 'video_frames.jsonl': frames,
                        'road.xodr': road,
                        'access-inventory.json': json.dumps({
                            'cell_id': 'C62507', 'exit_mode': mode,
                            'subject_id': 77,
                            'device_actor_id': 88}).encode()}
                data.update({name: name.encode() for name in AUTHORITY})
                for name, raw in data.items():
                    (root / name).write_bytes(raw)
                for name in CAMERAS:
                    camera = name + '.mkv'
                    data[camera] = ('diagnostic ' + name).encode()
                    (root / camera).write_bytes(data[camera])
                (root / 'fixture-provenance.json').write_text('{}\n')
                digest = lambda name: hashlib.sha256(data[name]).hexdigest()
                access = {'review_status': 'synthetic_diagnostic', 'reviewer': 'diagnostic-access',
                          'source': 'diagnostic-access-source', 'road_sha256': digest('road.xodr'),
                          'pose_sha256': digest('actor-poses.jsonl'),
                          'inventory_sha256': digest('access-inventory.json'),
                          'subject_id': 77,
                          'source_sha256': {'access-authority.txt': digest('access-authority.txt')},
                          'controlled_access_highway': True, 'highway_edge_y_m': -3.5}
                device = {'review_status': 'synthetic_diagnostic', 'reviewer': 'diagnostic-device',
                          'source': 'diagnostic-device-source', 'road_sha256': digest('road.xodr'),
                          'frame_map_sha256': digest('video_frames.jsonl'),
                          'overview_sha256': digest('overview.mkv'),
                          'inventory_sha256': digest('access-inventory.json'),
                          'device_actor_id': 88,
                          'source_sha256': {name: digest(name) for name in AUTHORITY[1:]},
                          'device_official': True, 'device_erected': True,
                          'device_indicates_exit': True, 'indicated_exit_x_interval_m': [-1, 1],
                          'visual_observation': {'video_frame': 100, 'native_frame': 200,
                                                 'time_s': 5, 'device_visible': True,
                                                 'exit_indication_visible': True}}
                (root / 'access-review.json').write_text(json.dumps(access) + '\n')
                (root / 'device-review.json').write_text(json.dumps(device) + '\n')
                config = json.loads((Path(__file__).resolve().parents[1] /
                    'exit-candidate' / f'{mode}-primary.json').read_text())
                (root / 'config.json').write_text(json.dumps(config) + '\n')
                facts = observation(root)
                reported = exit_report(root)
                self.assertEqual(set(reported['measurements']), {
                    'exit_position', 'controlled_access_context',
                    'official_device_context', 'vehicle_context'})
                self.assertEqual(reported['measurements']['exit_position']['value']['event'],
                                 facts['exit_events'][0])
                (root / 'device-authority.txt').unlink()
                with self.assertRaisesRegex(ValueError,
                                            'Missing required source: device-authority.txt'):
                    exit_report(root)
                (root / 'device-authority.txt').write_bytes(data['device-authority.txt'])
                self.assertEqual(facts['exit_events'][0]['within_indicated_exit'], indicated)
                self.assertFalse(facts['video_decode_verified'])
                self.assertFalse(facts['original_device_pixels_verified'])
                self.assertEqual(facts['source_sha256']['overview.mkv'], digest('overview.mkv'))
                self.assertEqual(facts['subject_actor_id'], 77)
                self.assertEqual(facts['device_actor_id'], 88)
                self.assertEqual(facts['device_visual_review']['video_frame'], 100)
                damaged = json.loads(json.dumps(device))
                damaged['device_actor_id'] = 99
                (root / 'device-review.json').write_text(json.dumps(damaged) + '\n')
                with self.assertRaisesRegex(ValueError, 'acquisition inventory differs'):
                    observation(root)
                (root / 'device-review.json').write_text(json.dumps(device) + '\n')
                (root / 'access-inventory.json').write_text(json.dumps({
                    'cell_id': 'C62507', 'exit_mode': mode,
                    'subject_id': 78,
                    'device_actor_id': 88}) + '\n')
                with self.assertRaisesRegex(ValueError, 'acquisition inventory differs'):
                    observation(root)
                (root / 'access-inventory.json').write_bytes(data['access-inventory.json'])
                damaged = json.loads(json.dumps(device))
                damaged['visual_observation']['video_frame'] = facts['exit_events'][0]['video_frame']
                (root / 'device-review.json').write_text(json.dumps(damaged) + '\n')
                with self.assertRaisesRegex(ValueError, 'must precede exit'):
                    observation(root)
                damaged = json.loads(json.dumps(device))
                damaged['visual_observation']['native_frame'] = 999
                (root / 'device-review.json').write_text(json.dumps(damaged) + '\n')
                with self.assertRaisesRegex(ValueError, 'source frame differs'):
                    observation(root)
                (root / 'device-review.json').write_text(json.dumps(device) + '\n')
                (root / 'overview.mkv').write_bytes(b'altered diagnostic camera')
                with self.assertRaisesRegex(ValueError, 'pixel source differs'):
                    observation(root)
                (root / 'overview.mkv').write_bytes(data['overview.mkv'])
                (root / 'exit-extent.txt').write_text('altered source\n')
                with self.assertRaisesRegex(ValueError, 'Exit authority source differs'):
                    observation(root)
                (root / 'exit-extent.txt').write_bytes(data['exit-extent.txt'])
                (root / 'device-review.json').unlink()
                with self.assertRaisesRegex(ValueError, 'Missing original exit source'):
                    observation(root)


if __name__ == '__main__':
    unittest.main()
