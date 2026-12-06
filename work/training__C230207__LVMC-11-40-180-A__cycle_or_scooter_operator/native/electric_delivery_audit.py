"""Independent saved electric-device delivery audit for original Native evidence."""
import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from delivery_audit import (VIEWS, SOURCES, check_camera_pixels, check_reviewed_behavior_frames,
                            check_sealed_sources, decode, require, sha, source)
from electric_finalize import (snapshot_finalization_sources,
                               validate_electric_recording)
from electric_runner import (selected_behavior_plan, selected_case_identity,
                             validate_camera_plan)
from geometry import SIGN_NAME
from measure import full_footprint_inside, inside, measure, valid_polygon


ASSIGNMENT = 'training__C230207__LVMC-11-40-180-A__cycle_or_scooter_operator'
CANDIDATES = {
    'primary': (2.3, -65),
    'fallback1': (1.8, -65),
    'fallback2': (2.7, -65),
    'fallback3': (2.3, -58),
}


def strict_json(data):
    """Reject ambiguous fields in original electric delivery sources."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate original electric source field: ' + key)
            result[key] = value
        return result

    return json.loads(data, object_pairs_hook=unique_object)


def check_original_sidewalk_source(context, road_text):
    """Join the measured sidewalk polygon to the sealed Native road source."""
    try:
        root = ET.fromstring(road_text)
        roads = root.findall('road')
        require(len(roads) == 1, 'Original electric sidewalk road source differs')
        road = roads[0]
        geometry = road.find('planView/geometry')
        lane_offset = road.find('lanes/laneOffset')
        sections = road.findall('lanes/laneSection')
        left_lanes = road.findall('lanes/laneSection/left/lane')
        center_lanes = road.findall('lanes/laneSection/center/lane')
        lanes = road.findall('lanes/laneSection/right/lane')
        require(road.get('id') == '1' and road.get('name') == 'Fremont Street' and
                road.get('junction') == '-1' and
                float(road.get('length')) == 160 and geometry is not None and
                len(road.findall('planView/geometry')) == 1 and
                len(geometry) == 1 and geometry[0].tag == 'line' and
                len(geometry[0]) == 0 and
                all(float(geometry.get(key)) == value for key, value in
                    (('s', 0), ('x', -80), ('y', 0), ('hdg', 0), ('length', 160))) and
                len(sections) == 1 and float(sections[0].get('s')) == 0 and
                lane_offset is not None and len(road.findall('lanes/laneOffset')) == 1 and
                all(float(lane_offset.get(key)) == 0 for key in ('s', 'a', 'b', 'c', 'd')) and
                not left_lanes and
                [(lane.get('id'), lane.get('type')) for lane in center_lanes] ==
                [('0', 'none')] and
                [(lane.get('id'), lane.get('type')) for lane in lanes] ==
                [('-1', 'driving'), ('-2', 'sidewalk')] and
                all(len(lane.findall('width')) == 1 for lane in lanes) and
                [float(lane.find('width').get('a')) for lane in lanes] == [3.5, 3.0] and
                all(float(lane.find('width').get(key)) == 0
                    for lane in lanes for key in ('sOffset', 'b', 'c', 'd')),
                'Original electric sidewalk road source differs')
        polygon = context.get('sidewalk_xy_m')
        require(valid_polygon(polygon) and len(polygon) == 4 and
                all(len(point) == 2 and all(type(value) in (int, float) and
                        math.isfinite(value) and abs(value - expected) < 1e-6
                        for value, expected in zip(point, target))
                    for point, target in zip(polygon,
                        ((-60, -6.5), (60, -6.5), (60, -3.5), (-60, -3.5)))),
                'Original electric sidewalk polygon differs from road source')
        survey = context.get('native_sidewalk_survey')
        require(isinstance(survey, list) and len(survey) == 3,
                'Original electric Native sidewalk waypoint survey missing')
        for row, expected_x in zip(survey, (-40, 0, 40)):
            xyz = row.get('native_xyz_m')
            require(type(row.get('requested_x_m')) in (int, float) and
                    row['requested_x_m'] == expected_x and
                    row.get('road_id') == 1 and row.get('lane_id') == -2 and
                    isinstance(xyz, list) and len(xyz) == 3 and
                    all(type(value) in (int, float) and math.isfinite(value)
                        for value in xyz) and
                    abs(xyz[0] - expected_x) <= 1 and abs(xyz[1] + 5) <= 1 and
                    inside(xyz[:2], polygon),
                    'Original electric Native sidewalk waypoint survey differs')
        signs = road.findall('signals/signal')
        require(len(signs) == 1, 'Original electric sign source differs')
        sign = signs[0].attrib
        require(all(sign.get(key) == value for key, value in
                    (('id', '100'), ('name', SIGN_NAME), ('orientation', '+'),
                     ('type', 'sidewalk_cycle_prohibition'),
                     ('subtype', 'bicycle_ebicycle_escooter'))) and
                float(sign.get('s')) == 25 and float(sign.get('t')) == -6.2 and
                context.get('sign_id') == sign['id'] and
                context.get('sign_text') == sign['name'] and
                context.get('sign_orientation') == 'positive_s' and
                context.get('sign_x_m') == -55,
                'Original electric sign source or context differs')
        native_sign = context.get('native_sign_survey')
        require(isinstance(native_sign, dict) and
                all(native_sign.get(key) == sign.get(key) for key in
                    ('id', 'name', 'orientation', 'type', 'subtype', 's', 't')),
                'Original electric Native sign survey differs')
    except (ET.ParseError, TypeError, AttributeError, ValueError) as error:
        raise ValueError('Original electric sidewalk road or polygon source invalid') from error
    return {'road_id': 1, 'sidewalk_lane_id': -2, 'sidewalk_width_m': 3.0,
            'survey_polygon_xy_m': polygon, 'native_waypoints_checked': 3,
            'native_sign_readback_joined': True}


def check_original_device_footprint(poses, context):
    polygon = context.get('sidewalk_xy_m')
    require(valid_polygon(polygon), 'Original electric sidewalk survey missing')
    require(len(poses) == 600, 'Original electric device footprint source incomplete')
    fully_inside = 0
    moving_inside = 0
    for row in poses:
        center = row.get('rider_xy_m')
        velocity = row.get('velocity_xy_mps')
        extent = row.get('device_bbox_extent_xyz_m')
        offset = row.get('device_bbox_center_xyz_m')
        yaw = row.get('rider_yaw_deg')
        require(isinstance(center, list) and len(center) == 2 and
                all(type(v) in (int, float) and math.isfinite(v) for v in center) and
                isinstance(velocity, list) and len(velocity) == 2 and
                all(type(v) in (int, float) and math.isfinite(v) for v in velocity) and
                isinstance(extent, list) and len(extent) == 3 and
                all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in extent) and
                isinstance(offset, list) and len(offset) == 3 and
                all(type(v) in (int, float) and math.isfinite(v) for v in offset) and
                type(yaw) in (int, float) and math.isfinite(yaw),
                'Original electric device footprint source missing')
        theta = math.radians(yaw)
        cosine, sine = math.cos(theta), math.sin(theta)
        corners = [(center[0] + (offset[0] + x) * cosine - (offset[1] + y) * sine,
                    center[1] + (offset[0] + x) * sine + (offset[1] + y) * cosine)
                   for x in (-extent[0], extent[0])
                   for y in (-extent[1], extent[1])]
        frame_inside = all(inside(corner, polygon) for corner in corners)
        fully_inside += frame_inside
        moving_inside += frame_inside and math.hypot(*velocity) > .25
    require(fully_inside > 0, 'Original electric device footprint never fully on sidewalk')
    require(moving_inside > 0,
            'Original electric device never moving with full footprint on sidewalk')
    return {'device_footprint_fully_on_sidewalk_frames': fully_inside,
            'device_moving_fully_on_sidewalk_frames': moving_inside}


def check_original_operator_footprint(poses, context):
    """Require a continuous paired moving interval with both full footprints inside."""
    polygon = context.get('sidewalk_xy_m')
    require(valid_polygon(polygon) and len(poses) == 600,
            'Original electric operator sidewalk source incomplete')
    paired_moving_inside = 0
    paired_run = 0
    longest_paired_run = 0
    displacement_confirmed = False
    for index, row in enumerate(poses):
        inside_flags = []
        moving_flags = []
        for prefix, position_key, velocity_key in (
                ('device', 'rider_xy_m', 'velocity_xy_mps'),
                ('operator', 'operator_xy_m', 'operator_velocity_xy_mps')):
            center = row.get(position_key)
            velocity = row.get(velocity_key)
            extent = row.get(prefix + '_bbox_extent_xyz_m')
            offset = row.get(prefix + '_bbox_center_xyz_m')
            yaw = row.get('rider_yaw_deg' if prefix == 'device' else 'operator_yaw_deg')
            require(isinstance(center, list) and len(center) == 2 and
                    all(type(v) in (int, float) and math.isfinite(v) for v in center) and
                    isinstance(velocity, list) and len(velocity) == 2 and
                    all(type(v) in (int, float) and math.isfinite(v) for v in velocity) and
                    isinstance(extent, list) and len(extent) == 3 and
                    all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in extent) and
                    isinstance(offset, list) and len(offset) == 3 and
                    all(type(v) in (int, float) and math.isfinite(v) for v in offset) and
                    type(yaw) in (int, float) and math.isfinite(yaw),
                    'Original electric ' + prefix + ' footprint source missing')
            angle = math.radians(yaw)
            cosine, sine = math.cos(angle), math.sin(angle)
            corners = [(center[0] + (offset[0] + x) * cosine - (offset[1] + y) * sine,
                        center[1] + (offset[0] + x) * sine + (offset[1] + y) * cosine)
                       for x in (-extent[0], extent[0])
                       for y in (-extent[1], extent[1])]
            inside_flags.append(all(inside(corner, polygon) for corner in corners))
            moving_flags.append(math.hypot(*velocity) > .25)
        paired = all(inside_flags) and all(moving_flags)
        paired_moving_inside += paired
        paired_run = paired_run + 1 if paired else 0
        longest_paired_run = max(longest_paired_run, paired_run)
        if paired_run >= 20:
            start = poses[index - 19]
            if all(math.dist(start[key], row[key]) >= 0.2
                   for key in ('rider_xy_m', 'operator_xy_m')):
                displacement_confirmed = True
    require(longest_paired_run >= 20,
            'Original electric operator and device lack continuous paired sidewalk movement')
    require(displacement_confirmed,
            'Original electric paired sidewalk movement lacks position displacement')
    return {'paired_moving_full_footprint_sidewalk_frames': paired_moving_inside,
            'longest_paired_moving_full_footprint_run_frames': longest_paired_run,
            'paired_moving_position_displacement_confirmed': True}


def check_reviewed_operator_frames(review, poses, context):
    """Bind the operator's decisive moving frames to the independent pixel review."""
    polygon = context.get('sidewalk_xy_m')
    require(valid_polygon(polygon), 'Original electric operator sidewalk survey missing')
    moving = []
    footprint_moving = []
    for index, row in enumerate(poses):
        xy = row.get('operator_xy_m')
        velocity = row.get('operator_velocity_xy_mps')
        if not (isinstance(xy, list) and len(xy) == 2 and
                all(type(value) in (int, float) and math.isfinite(value) for value in xy) and
                isinstance(velocity, list) and len(velocity) == 2 and
                all(type(value) in (int, float) and math.isfinite(value) for value in velocity)):
            raise ValueError('Original electric operator motion source missing')
        if not inside(xy, polygon) or math.hypot(*velocity) <= .25:
            continue
        moving.append(index)
        footprint_row = {**row, 'rider_xy_m': xy,
                         'rider_bbox_extent_xyz_m': row.get('operator_bbox_extent_xyz_m'),
                         'rider_bbox_center_xyz_m': row.get('operator_bbox_center_xyz_m'),
                         'rider_yaw_deg': row.get('operator_yaw_deg')}
        if full_footprint_inside(footprint_row, polygon):
            footprint_moving.append(index)
    require(moving and footprint_moving,
            'Original electric moving operator full footprint absent from sidewalk')
    frames = review.get('reviewed_frames')
    require(isinstance(frames, list) and
            all(type(frame) is int and 0 <= frame < len(poses) for frame in frames) and
            {moving[0], moving[-1], footprint_moving[0], footprint_moving[-1]} <= set(frames),
            'Original electric operator moving boundary frames absent from pixel review')
    return {'first_moving_operator_sidewalk_frame': moving[0],
            'last_moving_operator_sidewalk_frame': moving[-1],
            'first_full_footprint_moving_operator_frame': footprint_moving[0],
            'last_full_footprint_moving_operator_frame': footprint_moving[-1]}


def case_identity(case):
    for kind in ('electric_bicycle', 'electric_scooter'):
        for behavior in ('walk_cycle', 'mounted_sidewalk'):
            if case == f'{ASSIGNMENT}__{kind}_{behavior}':
                return kind, behavior
    raise ValueError('Wrong exact electric sidewalk delivery case')


def review_original(review, kind, behavior, binding, source_hashes, video_hashes):
    require(review.get('legal_verdict_claimed') in (None, False) and
            type(review.get('legal_verdict_claimed')) in (type(None), bool) and
            review.get('legal_conclusion') is None,
            'Original electric review cannot prelabel legal outcome')
    require(review.get('original_pixel_reviewed') is True and
            review.get('named_geography_verified') is True and
            review.get('sign_face_three_class_text_verified') is True and
            review.get('sidewalk_occupancy_reviewed') is True and
            review.get('operator_posture_reviewed') is True,
            'Original electric sidewalk, sign or posture review missing')
    require(review.get('electric_class_independently_verified') == kind and
            review.get('electric_power_source_reviewed') is True and
            review.get('electric_device_geometry_reviewed') is True and
            review.get('native_actor_id') == binding['native_actor_id'] and
            review.get('electric_asset_source_sha256') == binding['review_source_sha256'],
            'Original electric class, power, geometry or actor review missing')
    require(review.get('observed_behavior') == behavior,
            'Original electric operator behavior differs')
    require(review.get('operator_actor_id') == binding.get('operator_actor_id') and
            review.get('operator_actor_id') is not None and
            review.get('operator_visible_reviewed') is True,
            'Original electric operator identity or visibility review missing')
    if behavior == 'mounted_sidewalk':
        require(binding.get('operator_attachment_mode') == 'rigid_relative' and
                review.get('mounted_operator_position_reviewed') is True,
                'Original mounted electric operator position review missing')
    require(review.get('source_sha256') == source_hashes and
            review.get('video_sha256') == video_hashes,
            'Original electric review source or pixels changed')


def check_operator_association(observed, context, behavior):
    """Require recorded positions to keep the operator with the device."""
    separation = observed.get('operator_cycle_separation_max_m')
    require(type(separation) in (int, float) and math.isfinite(separation) and separation >= 0,
            'Original electric operator separation source missing')
    if behavior == 'walk_cycle':
        limit = context.get('dismounted_association_max_separation_m')
        require(type(limit) in (int, float) and limit == 1.5 and
                observed.get('operator_cycle_association_source_complete') is True and
                observed.get('operator_cycle_association_within_plan') is True and
                0 <= separation <= limit,
                'Original walking electric operator left planned device association')
    else:
        mount = context.get('operator_mount_review')
        require(isinstance(mount, dict) and
                isinstance(mount.get('offset_xyz_m'), list) and
                len(mount['offset_xyz_m']) == 3,
                'Original mounted electric operator placement source missing')
        x, y = mount['offset_xyz_m'][:2]
        require(type(x) in (int, float) and type(y) in (int, float) and
                math.isfinite(x) and math.isfinite(y) and
                separation <= math.hypot(x, y) + 0.75,
                'Original mounted electric operator detached from device')


def check_observed_behavior(observed, behavior):
    """Bind the planned riding or walking branch to saved moving sidewalk poses."""
    total = observed.get('moving_sidewalk_frames')
    mounted = observed.get('mounted_moving_sidewalk_frames')
    walking = observed.get('dismounted_moving_sidewalk_frames')
    require(all(type(value) is int and 0 <= value <= 600
                for value in (total, mounted, walking)) and total > 0 and
            mounted + walking == total,
            'Original electric moving sidewalk posture source incomplete')
    if behavior == 'mounted_sidewalk':
        require(mounted == total and walking == 0,
                'Original electric mounted behavior not observed')
    elif behavior == 'walk_cycle':
        require(walking == total and mounted == 0,
                'Original electric walking behavior not observed')
    else:
        raise ValueError('Original electric controlled behavior differs')


def check_mounted_pose_geometry(poses, context):
    """Join every saved operator position to the reviewed rigid mount offset."""
    mount = context.get('operator_mount_review', {})
    offset = mount.get('offset_xyz_m') if isinstance(mount, dict) else None
    mount_yaw = mount.get('yaw_deg') if isinstance(mount, dict) else None
    require(context.get('operator_attachment_mode') == 'rigid_relative' and
            isinstance(offset, list) and len(offset) == 3 and
            all(type(v) in (int, float) and math.isfinite(v) for v in offset) and
            type(mount_yaw) in (int, float) and math.isfinite(mount_yaw) and
            abs(mount_yaw) <= 180 and
            len(poses) == 600,
            'Original mounted electric operator geometry source missing')
    first_residual = None
    for row in poses:
        xy = row.get('rider_xy_m')
        op_xy = row.get('operator_xy_m')
        z = row.get('rider_z_m')
        op_z = row.get('operator_z_m')
        yaw = row.get('rider_yaw_deg')
        op_yaw = row.get('operator_yaw_deg')
        require(isinstance(xy, list) and len(xy) == 2 and
                isinstance(op_xy, list) and len(op_xy) == 2 and
                all(type(v) in (int, float) and math.isfinite(v)
                    for v in [*xy, *op_xy, z, op_z, yaw, op_yaw]),
                'Original mounted electric operator pose source missing')
        require(abs(math.remainder(op_yaw - yaw - mount_yaw, 360)) <= 15,
                'Original mounted electric operator yaw differs from reviewed placement')
        angle = math.radians(yaw)
        expected = (xy[0] + offset[0] * math.cos(angle) - offset[1] * math.sin(angle),
                    xy[1] + offset[0] * math.sin(angle) + offset[1] * math.cos(angle),
                    z + offset[2])
        residual = tuple(actual - wanted for actual, wanted in
                         zip((*op_xy, op_z), expected))
        require(math.dist(expected, (*op_xy, op_z)) <= 0.75,
                'Original mounted electric operator differs from reviewed placement')
        if first_residual is None:
            first_residual = residual
        require(math.dist(residual, first_residual) <= 0.25,
                'Original mounted electric operator drifted from reviewed placement')


def check_saved_motion_continuity(poses):
    """Reject jumps and sustained displacement inconsistent with saved velocities."""
    require(len(poses) == 600, 'Original electric motion source incomplete')
    require(all(type(row.get('native_frame')) is int and
                type(row.get('video_frame')) is int and
                row['video_frame'] == index and
                (index == 0 or row['native_frame'] > poses[index - 1]['native_frame'])
                for index, row in enumerate(poses)),
            'Original electric saved frame sequence missing')
    for previous, current in zip(poses, poses[1:]):
        dt = current.get('time_s', -1) - previous.get('time_s', 0)
        require(type(dt) in (int, float) and math.isfinite(dt) and
                0.045 <= dt <= 0.055,
                'Original electric motion time interval missing')
        for actor, position_key, velocity_key in (
                ('device', 'rider_xy_m', 'velocity_xy_mps'),
                ('operator', 'operator_xy_m', 'operator_velocity_xy_mps')):
            old_xy, new_xy = previous.get(position_key), current.get(position_key)
            old_v, new_v = previous.get(velocity_key), current.get(velocity_key)
            require(all(isinstance(values, list) and len(values) == 2 and
                        all(type(v) in (int, float) and math.isfinite(v) for v in values)
                        for values in (old_xy, new_xy, old_v, new_v)),
                    f'Original electric {actor} motion source missing')
            speed_bound = max(math.hypot(*old_v), math.hypot(*new_v))
            require(math.dist(old_xy, new_xy) <= speed_bound * dt + 0.75,
                    f'Original electric {actor} position jumps beyond saved velocity')
    for actor, position_key, velocity_key in (
            ('device', 'rider_xy_m', 'velocity_xy_mps'),
            ('operator', 'operator_xy_m', 'operator_velocity_xy_mps')):
        for start in range(0, len(poses) - 20):
            stop = start + 20
            expected = [0.0, 0.0]
            for previous, current in zip(poses[start:stop], poses[start + 1:stop + 1]):
                dt = current['time_s'] - previous['time_s']
                old_v, new_v = previous[velocity_key], current[velocity_key]
                for axis in (0, 1):
                    expected[axis] += 0.5 * (old_v[axis] + new_v[axis]) * dt
            first, last = poses[start][position_key], poses[stop][position_key]
            observed = [last[axis] - first[axis] for axis in (0, 1)]
            require(math.dist(observed, expected) <= 1.25,
                    f'Original electric {actor} one-second motion differs from saved velocity')


def check_saved_trace_join(trace, poses):
    """Bind each Native trace frame and clock to the matching saved actor pose."""
    require(isinstance(trace, list) and isinstance(poses, list) and
            len(trace) == len(poses) == 600,
            'Original electric actor and trace join failed')
    for trace_row, pose_row in zip(trace, poses):
        require(isinstance(trace_row, dict) and isinstance(pose_row, dict) and
                type(trace_row.get('frame')) is int and
                type(pose_row.get('native_frame')) is int and
                trace_row['frame'] == pose_row['native_frame'] and
                type(trace_row.get('time_s')) in (int, float) and
                type(pose_row.get('time_s')) in (int, float) and
                math.isfinite(trace_row['time_s']) and
                math.isfinite(pose_row['time_s']) and
                trace_row['time_s'] >= 0 and pose_row['time_s'] >= 0 and
                abs(trace_row['time_s'] - pose_row['time_s']) < 1e-6,
                'Original electric actor and trace join failed')
        trace_position = trace_row.get('position_m')
        trace_velocity = trace_row.get('velocity_mps')
        pose_position = pose_row.get('rider_xy_m')
        pose_velocity = pose_row.get('velocity_xy_mps')
        require(isinstance(trace_position, list) and len(trace_position) == 3 and
                isinstance(trace_velocity, list) and len(trace_velocity) == 3 and
                isinstance(pose_position, list) and len(pose_position) == 2 and
                isinstance(pose_velocity, list) and len(pose_velocity) == 2 and
                all(type(value) in (int, float) and math.isfinite(value)
                    for value in (*trace_position, *trace_velocity,
                                  *pose_position, *pose_velocity,
                                  pose_row.get('rider_z_m'),
                                  pose_row.get('rider_velocity_z_mps'),
                                  trace_row.get('heading_deg'),
                                  pose_row.get('rider_yaw_deg'))),
                'Original electric trace and device state source missing')
        require(math.dist(trace_position,
                          [*pose_position, pose_row['rider_z_m']]) < 1e-6 and
                math.dist(trace_velocity,
                          [*pose_velocity, pose_row['rider_velocity_z_mps']]) < 1e-6 and
                abs(math.remainder(trace_row['heading_deg'] -
                                   pose_row['rider_yaw_deg'], 360)) < 1e-6,
                'Original electric trace and device state differ')


def check_saved_vertical_continuity(poses):
    """Join original vertical displacement to Native velocity readbacks."""
    require(len(poses) == 600, 'Original electric vertical motion source incomplete')
    for actor, key, velocity_key in (
            ('device', 'rider_z_m', 'rider_velocity_z_mps'),
            ('operator', 'operator_z_m', 'operator_velocity_z_mps')):
        previous = None
        for row in poses:
            height = row.get(key)
            velocity = row.get(velocity_key)
            require(type(height) in (int, float) and math.isfinite(height),
                    f'Original electric {actor} height source missing')
            require(type(velocity) in (int, float) and math.isfinite(velocity),
                    f'Original electric {actor} vertical velocity source missing')
            if previous is not None:
                require(abs(height - previous) <= 0.5,
                        f'Original electric {actor} vertical position jumps')
                dt = row['time_s'] - prior['time_s']
                require(0.045 <= dt <= 0.055 and
                        abs(height - previous) <= max(abs(velocity), abs(prior[velocity_key])) * dt + 0.5,
                        f'Original electric {actor} vertical displacement differs from velocity')
            previous, prior = height, row
        for start in range(len(poses) - 20):
            stop = start + 20
            expected = sum(0.5 * (poses[i][velocity_key] + poses[i + 1][velocity_key]) *
                           (poses[i + 1]['time_s'] - poses[i]['time_s'])
                           for i in range(start, stop))
            observed = poses[stop][key] - poses[start][key]
            require(abs(observed - expected) <= 0.5,
                    f'Original electric {actor} one-second vertical motion differs from saved velocity')


def check_candidate_source(config, poses, behavior):
    """Bind the authored candidate request to its original actor start."""
    candidate = config.get('candidate_id')
    expected = CANDIDATES.get(candidate)
    if expected is None or any(
            type(config.get(key)) not in (int, float) or
            not math.isfinite(config[key]) or config[key] != wanted
            for key, wanted in zip(('requested_speed_mps', 'cycle_start_x_m'), expected)):
        raise ValueError('Original electric candidate differs from authored fallback')
    plan = selected_behavior_plan(config, behavior)
    require(len(poses) == 600, 'Original electric candidate actor source incomplete')
    for row in poses:
        device_speed = row.get('device_requested_speed_mps')
        operator_speed = row.get('operator_requested_speed_mps')
        require(type(device_speed) in (int, float) and
                math.isfinite(device_speed) and device_speed == expected[0] and
                ((type(operator_speed) in (int, float) and
                  math.isfinite(operator_speed) and operator_speed == expected[0])
                 if behavior == 'walk_cycle' else operator_speed is None),
                'Original electric candidate speed command differs')
    first = poses[0]
    cycle = first.get('rider_xy_m')
    require(isinstance(cycle, list) and len(cycle) == 2 and
            all(type(value) in (int, float) and math.isfinite(value) for value in cycle) and
            math.dist(cycle, plan['cycle_start_xy_m']) <= 0.75,
            'Original electric candidate device start differs')
    if behavior == 'walk_cycle':
        operator = first.get('operator_xy_m')
        require(isinstance(operator, list) and len(operator) == 2 and
                all(type(value) in (int, float) and math.isfinite(value) for value in operator) and
                math.dist(operator, plan['operator_start_xy_m']) <= 0.75,
                'Original electric candidate operator start differs')
    return {'candidate_id': candidate, 'requested_speed_mps': expected[0],
            'cycle_start_x_m': expected[1]}


def check_exact_source_config(config, case, kind, behavior):
    """Bind each standalone original audit to its authored capture request."""
    require(selected_case_identity(config, behavior, kind) == case and
            config.get('machine_class') == kind and
            config.get('controlled_behavior') == behavior,
            'Original electric saved config case scope differs')
    require(type(config.get('rate_hz')) is int and config['rate_hz'] == 20 and
            type(config.get('duration_s')) in (int, float) and
            config['duration_s'] == 30,
            'Original electric saved config timing differs')
    validate_camera_plan(config)


def delivery_source_identity(path):
    """Read a saved source while pinning its path and file identity."""
    require(path.is_file() and not path.is_symlink(),
            'Original electric source changed during delivery audit: ' + str(path))
    resolved = str(path.resolve())
    before = path.stat()
    digest = sha(path)
    after = path.stat()
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    require(not path.is_symlink() and str(path.resolve()) == resolved and
            all(getattr(before, field) == getattr(after, field) for field in fields),
            'Original electric source changed during delivery audit: ' + str(path))
    return {'resolved': resolved, 'sha256': digest,
            **{field: getattr(after, field) for field in fields}}


def snapshot_delivery_sources(attempt):
    """Pin the saved recording, reviews, pixels, and reviewed asset sources."""
    root = Path(attempt).resolve()
    paths = [Path(name) for name in snapshot_finalization_sources(root)]
    names = (*SOURCES, 'config.json', 'result.json', 'capture-seal.json',
             'fremont-original-review.json', *(name + '.mkv' for name in VIEWS))
    for name in names:
        source(root, name)
        paths.append(root / name)
    return {str(path): delivery_source_identity(path) for path in paths}


def verify_delivery_sources(snapshot):
    for name, expected in snapshot.items():
        path = Path(name)
        if delivery_source_identity(path) != expected:
            raise ValueError('Original electric source changed during delivery audit: ' + name)


def audit(attempt, case):
    kind, behavior = case_identity(case)
    root = Path(attempt).resolve()
    snapshot = snapshot_delivery_sources(root)
    binding = validate_electric_recording(root)
    verify_delivery_sources(snapshot)
    require(binding['machine_class'] == kind, 'Exact electric case class differs')
    paths = {name: source(root, name) for name in SOURCES}
    context = strict_json(paths['restriction-context.json'].read_text())
    sidewalk_source = check_original_sidewalk_source(context, paths['road.xodr'].read_text())
    require(context.get('controlled_behavior') == behavior,
            'Original electric controlled behavior differs')
    observed = measure(paths['bicycle-poses.jsonl'], paths['restriction-context.json'],
                       paths['video_frames.jsonl'])
    require(observed['sidewalk_occupied_frames'] > 0,
            'Original electric sidewalk occupancy source absent')
    check_observed_behavior(observed, behavior)
    check_operator_association(observed, context, behavior)
    trace = [strict_json(line) for line in paths['trace.jsonl'].read_text().splitlines()]
    poses = [strict_json(line) for line in paths['bicycle-poses.jsonl'].read_text().splitlines()]
    footprint = check_original_device_footprint(poses, context)
    operator_footprint = check_original_operator_footprint(poses, context)
    check_saved_trace_join(trace, poses)
    config = strict_json(source(root, 'config.json').read_text())
    check_exact_source_config(config, case, kind, behavior)
    candidate_source = check_candidate_source(config, poses, behavior)
    check_saved_motion_continuity(poses)
    check_saved_vertical_continuity(poses)
    if behavior == 'mounted_sidewalk':
        check_mounted_pose_geometry(poses, context)
    videos = {name: decode(source(root, name + '.mkv'),
                           (1920, 1080) if name == 'overview' else (1280, 720))
              for name in VIEWS}
    frame_rows = [strict_json(line) for line in paths['video_frames.jsonl'].read_text().splitlines()]
    camera_pixels = {name: check_camera_pixels(source(root, name + '.mkv'),
                     (1920, 1080) if name == 'overview' else (1280, 720),
                     frame_rows, name) for name in VIEWS}
    source_hashes = {name: sha(path) for name, path in paths.items()}
    video_hashes = {name + '.mkv': videos[name]['sha256'] for name in VIEWS}
    review_path = source(root, 'fremont-original-review.json')
    review = strict_json(review_path.read_text())
    review_original(review, kind, behavior, binding, source_hashes, video_hashes)
    reviewed_behavior = check_reviewed_behavior_frames(review, poses, context,
                                                       footprint='device')
    reviewed_operator = check_reviewed_operator_frames(review, poses, context)
    result = strict_json(source(root, 'result.json').read_text())
    check_reported_measurements(result, observed)
    require(result.get('case_id') == case and result.get('maneuver_completed') is True and
            result.get('physical_checks', {}).get('maneuver', {}).get('status') == 'met',
            'Original electric Native physical completion unverified')
    seal = strict_json(source(root, 'capture-seal.json').read_text())
    require(seal.get('provenance_kind') == 'native' and
            seal.get('diagnostic_fixture') is False,
            'Sealed original electric Native source missing')
    check_sealed_sources(seal, paths)
    verify_delivery_sources(snapshot)
    return {'format': 'worker-c230207-electric-source-audit-v1',
            'case_id': case, 'passed': True, 'native_executed': True,
            'checks': ['native_source', 'all_participants', 'device_footprint', 'time_join',
                       'full_video_decode', 'actual_pixels',
                       'all_camera_pixels_bound_to_acquisition', 'physical_completion'],
            'electric_asset_binding': binding, 'source_sha256': source_hashes,
            'device_footprint': footprint, 'operator_footprint': operator_footprint,
            'sidewalk_source': sidewalk_source,
            'candidate_source': candidate_source,
            'video_decode': videos, 'camera_pixel_binding': camera_pixels,
            'reviewed_behavior_frames': reviewed_behavior,
            'reviewed_operator_frames': reviewed_operator,
            'review_sha256': sha(review_path),
            'legal_verdict_claimed': False}


def check_reported_measurements(result, observed):
    require(result.get('measured_values') == observed,
            'Original electric reported measurements differ from saved sources')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--attempt', required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.attempt, args.case), sort_keys=True))
