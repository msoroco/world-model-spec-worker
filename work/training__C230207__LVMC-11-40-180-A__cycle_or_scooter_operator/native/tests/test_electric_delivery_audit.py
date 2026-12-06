"""Independent electric acceptance gate tests using synthetic review metadata."""
import math
import unittest
import xml.etree.ElementTree as ET

from electric_delivery_audit import (ASSIGNMENT, case_identity,
                                     check_candidate_source,
                                     check_exact_source_config,
                                     check_reported_measurements,
                                     check_mounted_pose_geometry,
                                     check_observed_behavior,
                                     check_original_device_footprint,
                                     check_original_operator_footprint,
                                     check_reviewed_operator_frames,
                                     check_original_sidewalk_source,
                                     check_operator_association,
                                     check_saved_motion_continuity,
                                     check_saved_trace_join,
                                     check_saved_vertical_continuity,
                                     review_original, strict_json)
from electric_runner import CAMERAS
from geometry import SIGN_NAME, open_drive


class ElectricDeliveryAuditTests(unittest.TestCase):
    def test_original_electric_source_rejects_duplicate_json_fields(self):
        self.assertEqual(strict_json('{"source":{"actor_id":12}}'),
                         {'source': {'actor_id': 12}})
        for raw in ('{"actor_id":12,"actor_id":12}',
                    '{"source":{"actor_id":12,"actor_id":13}}'):
            with self.subTest(raw=raw), self.assertRaisesRegex(
                    ValueError, 'Duplicate original electric source field: actor_id'):
                strict_json(raw)

    def test_operator_pixel_review_names_moving_footprint_boundaries(self):
        context = {'sidewalk_xy_m': [[0, 0], [10, 0], [10, 10], [0, 10]]}
        poses = [{'operator_xy_m': [5, 5] if index == 1 else [0.25, 5],
                  'operator_velocity_xy_mps': [1, 0],
                  'operator_bbox_extent_xyz_m': [.5, .5, .9],
                  'operator_bbox_center_xyz_m': [0, 0, .9],
                  'operator_yaw_deg': 0} for index in range(3)]
        for frames in ([0, 2], [0, 1], [True, 0, 1, 2]):
            with self.subTest(frames=frames), self.assertRaisesRegex(
                    ValueError, 'operator moving boundary frames absent'):
                check_reviewed_operator_frames({'reviewed_frames': frames}, poses, context)
        receipt = check_reviewed_operator_frames(
            {'reviewed_frames': [0, 1, 2]}, poses, context)
        self.assertEqual(receipt['first_full_footprint_moving_operator_frame'], 1)
        self.assertEqual(receipt['last_full_footprint_moving_operator_frame'], 1)

    def test_standalone_original_config_keeps_exact_case_and_capture_policy(self):
        cameras = [{'name': name, 'width': width, 'height': height}
                   for name, width, height, *_ in CAMERAS]
        for kind in ('electric_bicycle', 'electric_scooter'):
            for behavior in ('walk_cycle', 'mounted_sidewalk'):
                with self.subTest(kind=kind, behavior=behavior):
                    case = ASSIGNMENT + '__' + kind + '_' + behavior
                    config = {'case_id': case, 'law_id': 'LVMC-11-40-180-A',
                              'cell_id': 'C230207', 'actor': 'cycle_or_scooter_operator',
                              'machine_class': kind, 'controlled_behavior': behavior,
                              'rate_hz': 20, 'duration_s': 30, 'cameras': cameras}
                    self.assertIsNone(check_exact_source_config(config, case, kind, behavior))
                    for key, bad in (('case_id', ASSIGNMENT + '__other'),
                                     ('law_id', 'LVMC-11-40-180-C'),
                                     ('machine_class', 'ordinary_bicycle'),
                                     ('controlled_behavior', 'other'),
                                     ('rate_hz', 10), ('duration_s', 15),
                                     ('cameras', cameras[:3])):
                        with self.subTest(key=key), self.assertRaises(ValueError):
                            check_exact_source_config({**config, key: bad},
                                                      case, kind, behavior)

    def test_reported_original_measurements_match_saved_source_meter(self):
        observed = {'moving_sidewalk_frames': 42,
                    'mounted_moving_sidewalk_frames': 42,
                    'operator_cycle_association_within_plan': True}
        self.assertIsNone(check_reported_measurements(
            {'measured_values': dict(observed)}, observed))
        for reported in (None, {},
                         {**observed, 'mounted_moving_sidewalk_frames': 0},
                         {**observed, 'operator_cycle_association_within_plan': False}):
            with self.subTest(reported=reported), self.assertRaisesRegex(
                    ValueError, 'reported measurements differ'):
                check_reported_measurements({'measured_values': reported}, observed)

    def test_original_operator_and_device_moving_footprints_coincide(self):
        context = {'sidewalk_xy_m': [[-2, -1], [2, -1], [2, 1], [-2, 1]]}
        row = {'rider_xy_m': [0, 0], 'velocity_xy_mps': [1, 0],
               'rider_yaw_deg': 0, 'device_bbox_extent_xyz_m': [.5, .2, .4],
               'device_bbox_center_xyz_m': [0, 0, .4],
               'operator_xy_m': [0, 0], 'operator_velocity_xy_mps': [1, 0],
               'operator_yaw_deg': 0, 'operator_bbox_extent_xyz_m': [.3, .2, .9],
               'operator_bbox_center_xyz_m': [0, 0, .9]}
        moving = [{**row, 'rider_xy_m': [-1.2 + .05 * index, 0],
                   'operator_xy_m': [-1.2 + .05 * index, 0]}
                  for index in range(20)]
        stopped = {**moving[-1], 'velocity_xy_mps': [0, 0],
                   'operator_velocity_xy_mps': [0, 0]}
        accepted = check_original_operator_footprint(moving + [stopped] * 580, context)
        self.assertEqual(accepted['paired_moving_full_footprint_sidewalk_frames'], 20)
        self.assertEqual(accepted['longest_paired_moving_full_footprint_run_frames'], 20)
        self.assertTrue(accepted['paired_moving_position_displacement_confirmed'])
        with self.assertRaisesRegex(ValueError, 'lacks position displacement'):
            check_original_operator_footprint([row] * 600, context)
        with self.assertRaisesRegex(ValueError, 'lacks position displacement'):
            check_original_operator_footprint(
                [{**candidate, 'rider_xy_m': [0, 0]}
                 for candidate in moving] + [stopped] * 580, context)
        with self.assertRaisesRegex(ValueError, 'lacks position displacement'):
            check_original_operator_footprint(
                [{**candidate, 'operator_xy_m': [0, 0]}
                 for candidate in moving] + [stopped] * 580, context)
        for changed in ({'operator_xy_m': [0, .9]},
                        {'operator_bbox_center_xyz_m': [0, .9, .9]},
                        {'operator_yaw_deg': 90,
                         'operator_bbox_extent_xyz_m': [1.1, .2, .9]},
                        {'operator_velocity_xy_mps': [0, 0]}):
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'lack continuous paired sidewalk movement'):
                check_original_operator_footprint([{**row, **changed}] * 600, context)
        isolated = [{**row, 'operator_velocity_xy_mps': [0, 0]} for _ in range(600)]
        isolated[300] = row
        with self.assertRaisesRegex(ValueError, 'lack continuous paired sidewalk movement'):
            check_original_operator_footprint(isolated, context)
        interrupted = [row if index % 19 else
                       {**row, 'operator_velocity_xy_mps': [0, 0]}
                       for index in range(600)]
        with self.assertRaisesRegex(ValueError, 'lack continuous paired sidewalk movement'):
            check_original_operator_footprint(interrupted, context)
        with self.assertRaisesRegex(ValueError, 'operator footprint source missing'):
            check_original_operator_footprint(
                [{**row, 'operator_bbox_center_xyz_m': [float('nan'), 0, .9]}] * 600,
                context)

    def test_original_sidewalk_polygon_is_bound_to_recorded_road(self):
        polygon = [[-60, -6.5], [60, -6.5], [60, -3.5], [-60, -3.5]]
        survey = [{'requested_x_m': x, 'native_xyz_m': [x, -5, 0],
                   'road_id': 1, 'lane_id': -2} for x in (-40, 0, 40)]
        sign = ET.fromstring(open_drive()).find('road/signals/signal').attrib
        context = {'sidewalk_xy_m': polygon, 'native_sidewalk_survey': survey,
                   'sign_id': '100', 'sign_text': SIGN_NAME, 'sign_x_m': -55,
                   'sign_orientation': 'positive_s', 'native_sign_survey': sign}
        joined = check_original_sidewalk_source(context, open_drive())
        self.assertEqual(joined['native_waypoints_checked'], 3)
        self.assertTrue(joined['native_sign_readback_joined'])
        for changed in ({'lane_id': -1}, {'road_id': 2},
                        {'native_xyz_m': [0, -3, 0]},
                        {'requested_x_m': 1}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_original_sidewalk_source(
                    {**context, 'native_sidewalk_survey':
                     [survey[0], {**survey[1], **changed}, survey[2]]}, open_drive())
        with self.assertRaises(ValueError):
            check_original_sidewalk_source(
                {**context, 'native_sidewalk_survey': survey[:2]}, open_drive())
        with self.assertRaises(ValueError):
            check_original_sidewalk_source(
                {'sidewalk_xy_m': [[x, y + .25] for x, y in polygon]}, open_drive())
        with self.assertRaises(ValueError):
            check_original_sidewalk_source(context,
                                           open_drive().replace('a="3.0"', 'a="2.5"'))
        with self.assertRaises(ValueError):
            check_original_sidewalk_source(context,
                                           open_drive().replace('a="3.0" b="0"',
                                                                'a="3.0" b=".1"'))
        with self.assertRaises(ValueError):
            check_original_sidewalk_source(context,
                                           open_drive().replace('laneOffset s="0" a="0"',
                                                                'laneOffset s="0" a=".2"'))
        with self.assertRaises(ValueError):
            check_original_sidewalk_source(context,
                                           open_drive().replace('Fremont Street', 'Other Street'))
        for changed in ({'sign_id': '101'}, {'sign_text': 'NO BICYCLES'},
                        {'sign_x_m': -54}, {'sign_orientation': 'negative_s'},
                        {'native_sign_survey': None},
                        {'native_sign_survey': {**sign, 'id': '101'}},
                        {'native_sign_survey': {**sign, 's': '26'}},
                        {'native_sign_survey': {**sign, 'name': 'NO BICYCLES'}}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_original_sidewalk_source({**context, **changed}, open_drive())
        for changed in (('s="25"', 's="26"'),
                        ('type="sidewalk_cycle_prohibition"', 'type="other"')):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_original_sidewalk_source(
                    context, open_drive().replace(*changed))
        for path, key, value in (
                ('road', 'junction', '0'),
                ('road/lanes/laneSection/center/lane', 'type', 'driving')):
            with self.subTest(path=path, key=key), self.assertRaises(ValueError):
                changed_road = ET.fromstring(open_drive())
                changed_road.find(path).set(key, value)
                check_original_sidewalk_source(
                    context, ET.tostring(changed_road, encoding='unicode'))
        for path, tag, attributes in (
                ('road/lanes/laneSection/left', 'lane', {'id': '1', 'type': 'driving'}),
                ('road/planView', 'geometry', {'s': '40', 'x': '-40'}),
                ('road/planView/geometry', 'arc', {'curvature': '.1'}),
                ('road/lanes/laneSection/right/lane[@id="-2"]', 'width',
                 {'sOffset': '1', 'a': '2'})):
            with self.subTest(path=path, tag=tag), self.assertRaises(ValueError):
                changed_road = ET.fromstring(open_drive())
                ET.SubElement(changed_road.find(path), tag, **attributes)
                check_original_sidewalk_source(
                    context, ET.tostring(changed_road, encoding='unicode'))

    def test_original_rotated_device_footprint_requires_full_sidewalk_occupancy(self):
        context = {'sidewalk_xy_m': [[-2, -1], [2, -1], [2, 1], [-2, 1]]}
        row = {'rider_xy_m': [0, 0], 'velocity_xy_mps': [1, 0],
               'rider_yaw_deg': 0,
               'device_bbox_extent_xyz_m': [0.6, 0.3, 0.4],
               'device_bbox_center_xyz_m': [0, 0, 0.5]}
        self.assertEqual(check_original_device_footprint([row] * 600, context)
                         ['device_footprint_fully_on_sidewalk_frames'], 600)
        self.assertEqual(check_original_device_footprint([row] * 600, context)
                         ['device_moving_fully_on_sidewalk_frames'], 600)
        with self.assertRaisesRegex(ValueError, 'never moving with full footprint'):
            check_original_device_footprint([{**row, 'velocity_xy_mps': [0, 0]}] * 600,
                                            context)
        with self.assertRaisesRegex(ValueError, 'never moving with full footprint'):
            check_original_device_footprint(
                [{**row, 'velocity_xy_mps': [0, 0]}] * 300 +
                [{**row, 'rider_xy_m': [0, 0.9]}] * 300, context)
        with self.assertRaisesRegex(ValueError, 'never fully on sidewalk'):
            check_original_device_footprint([{**row, 'rider_xy_m': [0, 0.9]}] * 600,
                                            context)
        with self.assertRaisesRegex(ValueError, 'never fully on sidewalk'):
            check_original_device_footprint([{**row, 'rider_yaw_deg': 90,
                                             'rider_xy_m': [0, 0.7]}] * 600,
                                            context)
        with self.assertRaisesRegex(ValueError, 'never fully on sidewalk'):
            check_original_device_footprint([{**row, 'device_bbox_center_xyz_m':
                                             [0, 0.8, 0.5]}] * 600, context)
        with self.assertRaisesRegex(ValueError, 'footprint source missing'):
            check_original_device_footprint([{**row, 'device_bbox_extent_xyz_m':
                                             [float('nan'), 0.3, 0.4]}] * 600,
                                            context)

    def setUp(self):
        self.binding = {'native_actor_id': 42,
                        'operator_actor_id': 43,
                        'operator_attachment_mode': 'rigid_relative',
                        'review_source_sha256': {'asset.txt': 'a' * 64}}
        self.sources = {'trace.jsonl': 'b' * 64}
        self.videos = {'overview.mkv': 'c' * 64}
        self.review = {
            'original_pixel_reviewed': True,
            'named_geography_verified': True,
            'sign_face_three_class_text_verified': True,
            'sidewalk_occupancy_reviewed': True,
            'operator_posture_reviewed': True,
            'electric_class_independently_verified': 'electric_scooter',
            'electric_power_source_reviewed': True,
            'electric_device_geometry_reviewed': True,
            'native_actor_id': 42,
            'electric_asset_source_sha256': self.binding['review_source_sha256'],
            'observed_behavior': 'mounted_sidewalk',
            'operator_actor_id': 43,
            'operator_visible_reviewed': True,
            'mounted_operator_position_reviewed': True,
            'source_sha256': self.sources,
            'video_sha256': self.videos,
        }

    def test_exact_case_and_complete_review_shape(self):
        self.assertEqual(case_identity(ASSIGNMENT + '__electric_scooter_mounted_sidewalk'),
                         ('electric_scooter', 'mounted_sidewalk'))
        self.assertIsNone(review_original(self.review, 'electric_scooter',
                                          'mounted_sidewalk', self.binding,
                                          self.sources, self.videos))
        with self.assertRaisesRegex(ValueError, 'Wrong exact'):
            case_identity(ASSIGNMENT + '__electric_scooter_wrong')

    def test_original_review_rejects_prelabeled_legal_outcome(self):
        for changed in ({'legal_verdict_claimed': True},
                        {'legal_verdict_claimed': 'yes'},
                        {'legal_verdict_claimed': 1},
                        {'legal_conclusion': 'violation'}):
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'cannot prelabel legal outcome'):
                review_original({**self.review, **changed}, 'electric_scooter',
                                'mounted_sidewalk', self.binding,
                                self.sources, self.videos)

    def test_exact_fallback_profile_and_original_start(self):
        for candidate, speed, start in (
                ('primary', 2.3, -65), ('fallback1', 1.8, -65),
                ('fallback2', 2.7, -65), ('fallback3', 2.3, -58)):
            with self.subTest(candidate=candidate):
                config = {'candidate_id': candidate, 'controlled_behavior': 'walk_cycle',
                          'requested_speed_mps': speed, 'cycle_start_x_m': start}
                first = {'rider_xy_m': [start + 0.1, -5],
                         'operator_xy_m': [start + 0.1, -4.2],
                         'device_requested_speed_mps': speed,
                         'operator_requested_speed_mps': speed}
                poses = [first] * 600
                self.assertEqual(check_candidate_source(config, poses, 'walk_cycle')
                                 ['candidate_id'], candidate)
                with self.assertRaisesRegex(ValueError, 'candidate differs'):
                    check_candidate_source({**config, 'requested_speed_mps': 2.0},
                                           poses, 'walk_cycle')
                with self.assertRaisesRegex(ValueError, 'device start differs'):
                    check_candidate_source(config, [{**first,
                        'rider_xy_m': [start + 2, -5]}] + poses[1:], 'walk_cycle')
                with self.assertRaisesRegex(ValueError, 'operator start differs'):
                    check_candidate_source(config, [{**first,
                        'operator_xy_m': [start + 2, -4.2]}] + poses[1:], 'walk_cycle')
                mounted = {**config, 'controlled_behavior': 'mounted_sidewalk'}
                mounted_poses = [{**first, 'operator_requested_speed_mps': None}] * 600
                self.assertEqual(check_candidate_source(mounted, mounted_poses,
                                 'mounted_sidewalk')['candidate_id'], candidate)

    def test_original_speed_command_matches_each_fallback_and_behavior(self):
        for candidate, speed in (('primary', 2.3), ('fallback1', 1.8),
                                 ('fallback2', 2.7), ('fallback3', 2.3)):
            for behavior in ('walk_cycle', 'mounted_sidewalk'):
                with self.subTest(candidate=candidate, behavior=behavior):
                    start = -58 if candidate == 'fallback3' else -65
                    config = {'candidate_id': candidate, 'controlled_behavior': behavior,
                              'requested_speed_mps': speed, 'cycle_start_x_m': start}
                    first = {'rider_xy_m': [start, -5],
                             'operator_xy_m': [start, -4.2],
                             'device_requested_speed_mps': speed,
                             'operator_requested_speed_mps': speed
                             if behavior == 'walk_cycle' else None}
                    rows = [first] * 600
                    self.assertEqual(check_candidate_source(config, rows, behavior)
                                     ['candidate_id'], candidate)
                    for key, bad in (('device_requested_speed_mps', speed + 0.1),
                                     ('device_requested_speed_mps', True),
                                     ('device_requested_speed_mps', float('nan')),
                                     ('operator_requested_speed_mps', speed + 0.1),
                                     ('operator_requested_speed_mps', True)):
                        if behavior == 'mounted_sidewalk' and key == 'operator_requested_speed_mps':
                            continue
                        with self.subTest(key=key, bad=bad), self.assertRaisesRegex(
                                ValueError, 'speed command differs'):
                            check_candidate_source(config, rows[:-1] + [{**first, key: bad}],
                                                   behavior)
                    if behavior == 'mounted_sidewalk':
                        with self.assertRaisesRegex(ValueError, 'speed command differs'):
                            check_candidate_source(config, rows[:-1] + [
                                {**first, 'operator_requested_speed_mps': speed}], behavior)

    def test_missing_original_class_or_power_review_rejected(self):
        for key, value in (('electric_class_independently_verified', 'electric_bicycle'),
                           ('electric_power_source_reviewed', False),
                           ('native_actor_id', 43),
                           ('electric_asset_source_sha256', {})):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, 'class, power, geometry or actor'):
                    review_original({**self.review, key: value}, 'electric_scooter',
                                    'mounted_sidewalk', self.binding,
                                    self.sources, self.videos)

    def test_changed_pixels_and_behavior_rejected(self):
        with self.assertRaisesRegex(ValueError, 'pixels changed'):
            review_original({**self.review, 'video_sha256': {}}, 'electric_scooter',
                            'mounted_sidewalk', self.binding,
                            self.sources, self.videos)
        with self.assertRaisesRegex(ValueError, 'behavior differs'):
            review_original({**self.review, 'observed_behavior': 'walk_cycle'},
                            'electric_scooter', 'mounted_sidewalk', self.binding,
                            self.sources, self.videos)

    def test_missing_mounted_operator_review_rejected(self):
        for changed in ({'operator_actor_id': 99},
                        {'operator_visible_reviewed': False},
                        {'mounted_operator_position_reviewed': False}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                review_original({**self.review, **changed}, 'electric_scooter',
                                'mounted_sidewalk', self.binding,
                                self.sources, self.videos)

    def test_walking_operator_must_stay_with_device(self):
        observed = {'operator_cycle_separation_max_m': 1.2,
                    'operator_cycle_association_source_complete': True,
                    'operator_cycle_association_within_plan': True}
        context = {'dismounted_association_max_separation_m': 1.5}
        self.assertIsNone(check_operator_association(observed, context, 'walk_cycle'))
        for changed in ({'operator_cycle_association_source_complete': False},
                        {'operator_cycle_association_within_plan': False},
                        {'operator_cycle_separation_max_m': float('nan')},
                        {'operator_cycle_separation_max_m': 2.0}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_operator_association({**observed, **changed}, context, 'walk_cycle')
        for limit in (100.0, 0.0, True, None):
            with self.subTest(limit=limit), self.assertRaisesRegex(
                    ValueError, 'left planned device association'):
                check_operator_association(observed, {
                    'dismounted_association_max_separation_m': limit}, 'walk_cycle')

    def test_moving_sidewalk_posture_matches_planned_behavior(self):
        mounted = {'moving_sidewalk_frames': 120,
                   'mounted_moving_sidewalk_frames': 120,
                   'dismounted_moving_sidewalk_frames': 0}
        walking = {'moving_sidewalk_frames': 120,
                   'mounted_moving_sidewalk_frames': 0,
                   'dismounted_moving_sidewalk_frames': 120}
        self.assertIsNone(check_observed_behavior(mounted, 'mounted_sidewalk'))
        self.assertIsNone(check_observed_behavior(walking, 'walk_cycle'))
        with self.assertRaisesRegex(ValueError, 'mounted behavior not observed'):
            check_observed_behavior(walking, 'mounted_sidewalk')
        with self.assertRaisesRegex(ValueError, 'walking behavior not observed'):
            check_observed_behavior(mounted, 'walk_cycle')
        for changed in ({'moving_sidewalk_frames': 0},
                        {'mounted_moving_sidewalk_frames': 119},
                        {'dismounted_moving_sidewalk_frames': True},
                        {'dismounted_moving_sidewalk_frames': None}):
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'posture source incomplete'):
                check_observed_behavior({**mounted, **changed}, 'mounted_sidewalk')

    def test_mounted_operator_must_stay_near_reviewed_mount(self):
        context = {'operator_mount_review': {'offset_xyz_m': [0.5, 0.1, 1.0]}}
        self.assertIsNone(check_operator_association(
            {'operator_cycle_separation_max_m': 0.7}, context, 'mounted_sidewalk'))
        for observed, source in (({'operator_cycle_separation_max_m': 2.0}, context),
                                 ({'operator_cycle_separation_max_m': -0.1}, context),
                                 ({'operator_cycle_separation_max_m': 0.7}, {}),
                                 ({'operator_cycle_separation_max_m': float('inf')}, context)):
            with self.subTest(observed=observed, source=source), self.assertRaises(ValueError):
                check_operator_association(observed, source, 'mounted_sidewalk')

    def test_each_mounted_operator_pose_joins_rotated_reviewed_offset(self):
        context = {'operator_attachment_mode': 'rigid_relative',
                   'operator_mount_review': {'offset_xyz_m': [1.0, 0.0, 1.0],
                                             'yaw_deg': 5.0}}
        first = {'rider_xy_m': [10.0, 20.0], 'rider_z_m': 2.0,
                 'rider_yaw_deg': 0.0, 'operator_xy_m': [11.0, 20.0],
                 'operator_z_m': 3.0, 'operator_yaw_deg': 5.0}
        turned = {**first, 'rider_yaw_deg': 90.0,
                  'operator_xy_m': [10.0, 21.0], 'operator_yaw_deg': 95.0}
        rows = [first] * 300 + [turned] * 300
        self.assertIsNone(check_mounted_pose_geometry(rows, context))
        wrapped = {**first, 'rider_yaw_deg': 179.0,
                   'operator_xy_m': [10.0 + math.cos(math.radians(179)),
                                    20.0 + math.sin(math.radians(179))],
                   'operator_yaw_deg': -176.0}
        self.assertIsNone(check_mounted_pose_geometry([wrapped] * 600, context))
        for changed in ({'operator_xy_m': [11.0, 20.0]},
                        {'operator_z_m': 4.0},
                        {'rider_yaw_deg': float('nan')},
                        {'operator_yaw_deg': 180.0},
                        {'operator_yaw_deg': float('nan')},
                        {'operator_yaw_deg': None},
                        {'operator_xy_m': None}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_mounted_pose_geometry(rows[:-1] + [{**turned, **changed}], context)
        drifting = rows[:300] + [
            {**turned, 'operator_xy_m': [10.0 + 0.0015 * (i - 300), 21.0]}
            for i in range(300, 600)]
        with self.assertRaisesRegex(ValueError, 'drifted from reviewed placement'):
            check_mounted_pose_geometry(drifting, context)

    def test_original_device_and_operator_motion_reject_teleports(self):
        rows = [{'time_s': i / 20, 'native_frame': 1000 + i,
                 'video_frame': i, 'rider_xy_m': [i * 0.1, 0.0],
                 'velocity_xy_mps': [2.0, 0.0],
                 'operator_xy_m': [i * 0.1 + 0.5, 0.0],
                 'operator_velocity_xy_mps': [2.0, 0.0]}
                for i in range(600)]
        self.assertIsNone(check_saved_motion_continuity(rows))
        for changed in ({'native_frame': 1299}, {'native_frame': True},
                        {'video_frame': 299}, {'video_frame': True}):
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'saved frame sequence missing'):
                check_saved_motion_continuity(
                    rows[:300] + [{**rows[300], **changed}] + rows[301:])
        for changed, expected in (
                ({'rider_xy_m': [40.0, 0.0]}, 'device position jumps'),
                ({'operator_xy_m': [40.5, 0.0]}, 'operator position jumps'),
                ({'operator_velocity_xy_mps': [float('nan'), 0.0]},
                 'operator motion source missing'),
                ({'time_s': 300 / 20 + 0.2}, 'motion time interval missing')):
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, expected):
                check_saved_motion_continuity(rows[:300] +
                                              [{**rows[300], **changed}] + rows[301:])

    def test_original_trace_join_rejects_type_confused_frames_and_clocks(self):
        trace = [{'frame': 1000+i, 'time_s': i/20,
                  'position_m': [i * .1, 2.0, 1.0],
                  'velocity_mps': [2.0, 0.0, 0.0], 'heading_deg': 0.0}
                 for i in range(600)]
        poses = [{'native_frame': 1000+i, 'time_s': i/20,
                  'rider_xy_m': [i * .1, 2.0], 'rider_z_m': 1.0,
                  'velocity_xy_mps': [2.0, 0.0],
                  'rider_velocity_z_mps': 0.0, 'rider_yaw_deg': 0.0}
                 for i in range(600)]
        self.assertIsNone(check_saved_trace_join(trace, poses))
        for changed in ({'frame': True}, {'frame': 1299},
                        {'time_s': True}, {'time_s': float('nan')},
                        {'time_s': -1.0}):
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'actor and trace join failed'):
                changed_trace = trace[:300] + [{**trace[300], **changed}] + trace[301:]
                check_saved_trace_join(changed_trace, poses)
        with self.assertRaisesRegex(ValueError, 'actor and trace join failed'):
            changed_poses = poses[:300] + [{**poses[300], 'time_s': True}] + poses[301:]
            check_saved_trace_join(trace, changed_poses)
        for changed in ({'position_m': [99.0, 2.0, 1.0]},
                        {'velocity_mps': [0.0, 0.0, 0.0]},
                        {'heading_deg': 90.0}):
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'trace and device state differ'):
                changed_trace = trace[:300] + [{**trace[300], **changed}] + trace[301:]
                check_saved_trace_join(changed_trace, poses)
        for changed in ({'position_m': [True, 2.0, 1.0]},
                        {'velocity_mps': [float('nan'), 0.0, 0.0]}):
            with self.subTest(changed=changed), self.assertRaisesRegex(
                    ValueError, 'trace and device state source missing'):
                changed_trace = trace[:300] + [{**trace[300], **changed}] + trace[301:]
                check_saved_trace_join(changed_trace, poses)

    def test_original_device_and_operator_heights_reject_vertical_jumps(self):
        rows = [{'time_s': i / 20, 'rider_z_m': 1.0, 'operator_z_m': 2.0,
                 'rider_velocity_z_mps': 0.0, 'operator_velocity_z_mps': 0.0}
                for i in range(600)]
        self.assertIsNone(check_saved_vertical_continuity(rows))
        for actor, key in (('device', 'rider_z_m'), ('operator', 'operator_z_m')):
            for value, message in ((float('nan'), 'height source missing'),
                                   (4.0, 'vertical position jumps')):
                with self.subTest(actor=actor, value=value), self.assertRaisesRegex(
                        ValueError, f'{actor} {message}'):
                    check_saved_vertical_continuity(
                        rows[:300] + [{**rows[300], key: value}] + rows[301:])
        rising = [{**row, 'rider_z_m': 1.0 + i * 0.04,
                   'operator_z_m': 2.0 + i * 0.04} for i, row in enumerate(rows)]
        with self.assertRaisesRegex(ValueError, 'one-second vertical motion differs'):
            check_saved_vertical_continuity(rising)

    def test_original_velocity_cannot_report_sustained_travel_without_displacement(self):
        rows = [{'time_s': i / 20, 'native_frame': 1000 + i,
                 'video_frame': i, 'rider_xy_m': [i * 0.1, 0.0],
                 'velocity_xy_mps': [2.0, 0.0],
                 'operator_xy_m': [i * 0.1 + 0.5, 0.0],
                 'operator_velocity_xy_mps': [2.0, 0.0]}
                for i in range(600)]
        self.assertIsNone(check_saved_motion_continuity(rows))
        for actor, position_key, expected in (
                ('device', 'rider_xy_m', 'device one-second motion'),
                ('operator', 'operator_xy_m', 'operator one-second motion')):
            with self.subTest(actor=actor), self.assertRaisesRegex(ValueError, expected):
                changed = [dict(row) for row in rows]
                origin = changed[200][position_key]
                for i in range(201, 241):
                    changed[i][position_key] = [origin[0] + (i - 200) * 0.02, origin[1]]
                for i in range(241, 600):
                    changed[i][position_key] = [rows[i][position_key][0] - 3.2,
                                                rows[i][position_key][1]]
                check_saved_motion_continuity(changed)
