"""Conditional original electric sidewalk delivery audit.

The six electric cases remain unselected until separately sourced Native assets
are available. This auditor extends the bicycle original-source audit without
changing its selected proof binding.
"""
import argparse
from bisect import bisect_left
import json
import math
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

from delivery_audit import audit as base_audit, sha, source
from original_comparison_audit import verify_measured_values
from native.audio_source import RATE, load_pcm, validate_source as validate_microphone_source

HERE = Path(__file__).resolve().parent
PREFIX = HERE.name + '__'
SOURCES = ('native_asset', 'legal_class', 'device_type', 'motor_power')
CANDIDATE_BEHAVIOR = {
    'primary': (1.4, 0.8, -10),
    'fallback1': (1.7, 0.8, -10),
    'fallback2': (1.4, 0.65, -10),
    'fallback3': (1.4, 0.8, -14),
}
CAMERA_PLAN = [
    {'name': name, 'width': width, 'height': height,
     'pose_strategy': 'fixed_sidewalk_wide' if name == 'overview' else 'fixed_sidewalk_detail',
     'fov_deg': 75}
    for name, width, height in (('overview', 1920, 1080),
                                ('approach', 1280, 720),
                                ('reference_corner', 1280, 720),
                                ('driver_reference', 1280, 720))
]


def strict_json(data):
    """Reject ambiguous fields in original electric sources and reviews."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate original electric source field: ' + key)
            result[key] = value
        return result

    return json.loads(data, object_pairs_hook=unique_object)


def check_exact_capture_plan(config, case):
    if (config.get('case_id') != case or config.get('selected_case_id') != case or
            (config.get('cell_id'), config.get('law_id'), config.get('actor')) !=
            ('C230266', 'LVMC-11-40-180-C', 'cycle_or_scooter_operator') or
            type(config.get('rate_hz')) is not int or config['rate_hz'] != 20 or
            type(config.get('duration_s')) is not int or config['duration_s'] != 30 or
            config.get('cameras') != CAMERA_PLAN):
        raise ValueError('Original electric saved capture plan differs from authored case')


def check_candidate_behavior(config):
    expected = CANDIDATE_BEHAVIOR.get(config.get('candidate_id'))
    actual = tuple(config.get(key) for key in (
        'rider_target_speed_mps', 'pedestrian_target_speed_mps', 'rider_start_x_m'))
    if expected is None or any(type(value) not in (int, float) or
                               not math.isfinite(value) or value != wanted
                               for value, wanted in zip(actual, expected)):
        raise ValueError('Original electric candidate behavior differs from authored fallback')
    return expected


def check_original_motion(rows):
    """Reject broken Native timing and implausible saved actor teleports.

    The displacement tolerance is a source-integrity guard, not a legal speed,
    right-of-way, or physical-completion threshold.
    """
    previous = None
    observed_pause = None
    pause_run = 0
    for index, row in enumerate(rows):
        frame, time_s = row.get('native_frame'), row.get('time_s')
        if type(row.get('video_frame')) is not int or row['video_frame'] != index:
            raise ValueError('Original electric video frame source differs')
        if type(frame) is not int or type(time_s) not in (int, float) or not math.isfinite(time_s):
            raise ValueError('Original electric Native frame/time source missing')
        if index and abs(time_s - rows[0]['time_s'] - index / 20) > 0.001:
            raise ValueError('Original electric Native frame/time discontinuity at ' + str(index))
        vectors = {}
        for actor in ('rider', 'pedestrian'):
            for suffix in ('xyz_m', 'velocity_xyz_mps'):
                key = actor + '_' + suffix
                value = row.get(key)
                if (not isinstance(value, list) or len(value) != 3 or
                        any(type(v) not in (int, float) or not math.isfinite(v) for v in value)):
                    raise ValueError('Original electric actor motion source missing: ' + key)
                vectors[key] = value
        if previous is not None:
            prior_row, prior_vectors = previous
            elapsed = time_s - prior_row['time_s']
            if frame != prior_row['native_frame'] + 1 or not 0.049 <= elapsed <= 0.051:
                raise ValueError('Original electric Native frame/time discontinuity at ' + str(index))
            for actor in ('rider', 'pedestrian'):
                key = actor + '_xyz_m'
                velocity_key = actor + '_velocity_xyz_mps'
                displacement = math.dist(vectors[key], prior_vectors[key])
                speed_bound = max(math.dist(vectors[velocity_key], [0, 0, 0]),
                                  math.dist(prior_vectors[velocity_key], [0, 0, 0]))
                if displacement > speed_bound * elapsed + 0.5:
                    raise ValueError('Original electric actor displacement inconsistent: ' + actor)
            rider_speed = math.dist(vectors['rider_velocity_xyz_mps'], [0, 0, 0])
            if rider_speed <= 0.05:
                if math.dist(vectors['rider_xyz_m'], prior_vectors['rider_xyz_m']) > 0.03:
                    raise ValueError('Original electric rider moves during observed pause')
                pause_run += 1
                if pause_run >= 3 and observed_pause is None:
                    observed_pause = index - 2
            else:
                pause_run = 0
        previous = row, vectors
    for actor in ('rider', 'pedestrian'):
        position_key = actor + '_xyz_m'
        velocity_key = actor + '_velocity_xyz_mps'
        for start in range(len(rows) - 20):
            stop = start + 20
            integrated = [0.0, 0.0, 0.0]
            for previous, current in zip(rows[start:stop], rows[start + 1:stop + 1]):
                elapsed = current['time_s'] - previous['time_s']
                for axis in range(3):
                    integrated[axis] += 0.5 * (
                        previous[velocity_key][axis] + current[velocity_key][axis]) * elapsed
            observed = [rows[stop][position_key][axis] - rows[start][position_key][axis]
                        for axis in range(3)]
            if math.dist(integrated, observed) > 0.5:
                raise ValueError('Original electric ' + actor +
                                 ' one-second motion differs from saved velocity')
    return observed_pause


def check_original_pass(rows, measured):
    """Recompute footprint overlap and full pass from original actor boxes."""
    overlap = ahead = None
    for index, row in enumerate(rows):
        longitudinal = []
        for actor in ('rider', 'pedestrian'):
            value = row.get(actor + '_bbox_extent_xyz_m')
            offset = row.get(actor + '_bbox_center_xyz_m')
            yaw = row.get(actor + '_yaw_deg')
            if (not isinstance(value, list) or len(value) != 3 or
                    any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0
                        for v in value) or
                    not isinstance(offset, list) or len(offset) != 3 or
                    any(type(v) not in (int, float) or not math.isfinite(v)
                        for v in offset) or
                    type(yaw) not in (int, float) or not math.isfinite(yaw)):
                raise ValueError('Original electric participant footprint missing: ' + actor)
            angle = math.radians(yaw)
            longitudinal.append(abs(math.cos(angle)) * value[0] +
                                abs(math.sin(angle)) * value[1])
        rider, pedestrian = row['rider_xyz_m'], row['pedestrian_xyz_m']
        rider_center_x = (rider[0] + row['rider_bbox_center_xyz_m'][0] *
                          math.cos(math.radians(row['rider_yaw_deg'])) -
                          row['rider_bbox_center_xyz_m'][1] *
                          math.sin(math.radians(row['rider_yaw_deg'])))
        pedestrian_center_x = (pedestrian[0] + row['pedestrian_bbox_center_xyz_m'][0] *
                               math.cos(math.radians(row['pedestrian_yaw_deg'])) -
                               row['pedestrian_bbox_center_xyz_m'][1] *
                               math.sin(math.radians(row['pedestrian_yaw_deg'])))
        rlo, rhi = rider_center_x - longitudinal[0], rider_center_x + longitudinal[0]
        plo, phi = pedestrian_center_x - longitudinal[1], pedestrian_center_x + longitudinal[1]
        if overlap is None and rhi >= plo and rlo <= phi:
            overlap = index
        if overlap is not None and ahead is None and rlo > phi:
            ahead = index
    if overlap is None or ahead is None or ahead <= overlap:
        raise ValueError('Original electric pedestrian overtaking not observed')
    if (measured.get('first_footprint_overlap_frame') != overlap or
            measured.get('first_full_ahead_frame') != ahead):
        raise ValueError('Saved electric pass differs from original Native footprints')
    return overlap, ahead


def original_sidewalk_bounds(attempt):
    """Bind the recorded map geometry and Native lane readback to this road."""
    readback = strict_json(source(attempt, 'sidewalk-map-readback.json').read_text())
    if (readback.get('source_kind') != 'original_native_map_readback' or
            readback.get('road_id') != 1 or readback.get('lane_id') != -2 or
            'sidewalk' not in str(readback.get('lane_type', '')).casefold() or
            readback.get('rider_device_class_verified') is not False or
            readback.get('municipal_applicability_verified') is not False):
        raise ValueError('Original electric Native sidewalk lane readback differs')

    def geometry(path):
        try:
            roads = ET.parse(path).getroot().findall('road')
            if len(roads) != 1 or roads[0].get('id') != '1':
                raise ValueError('Original electric road identity differs')
            road = roads[0]
            section = road.find('./lanes/laneSection')
            line = road.find('./planView/geometry')
            lane_offset = road.find('./lanes/laneOffset')
            left_lanes = section.findall('./left/lane')
            center_lanes = section.findall('./center/lane')
            right_lanes = section.findall('./right/lane')
            left = section.find('./left/lane[@id="1"]')
            drive = section.find('./right/lane[@id="-1"]')
            sidewalk = section.find('./right/lane[@id="-2"]')
            if (road.get('name') != 'C230266_road' or
                    float(road.get('length', 'nan')) != 70 or
                    road.get('junction') != '-1' or
                    len(road.findall('./planView/geometry')) != 1 or
                    len(road.findall('./lanes/laneSection')) != 1 or
                    len(road.findall('./lanes/laneOffset')) != 1 or
                    float(line.get('s', 'nan')) != 0 or
                    float(section.get('s', 'nan')) != 0 or
                    float(lane_offset.get('s', 'nan')) != 0 or
                    line.find('./line') is None or
                    [(lane.get('id'), lane.get('type')) for lane in left_lanes] !=
                    [('1', 'driving')] or
                    [(lane.get('id'), lane.get('type')) for lane in center_lanes] !=
                    [('0', 'none')] or
                    [(lane.get('id'), lane.get('type')) for lane in right_lanes] !=
                    [('-1', 'driving'), ('-2', 'sidewalk')] or
                    drive.get('type') != 'driving' or
                    sidewalk.get('type') != 'sidewalk' or
                    lane_offset is None or
                    any(float(lane_offset.get(key, 'nan')) != 0
                        for key in ('a', 'b', 'c', 'd'))):
                raise ValueError('Unexpected road or sidewalk geometry')
            widths = []
            for lane in (left, drive, sidewalk):
                width = lane.find('./width')
                if (len(lane.findall('./width')) != 1 or
                        float(width.get('sOffset', 'nan')) != 0 or
                        any(float(width.get(key, 'nan')) != 0
                            for key in ('b', 'c', 'd'))):
                    raise ValueError('Variable sidewalk lane width')
                widths.append(float(width.get('a', 'nan')))
            values = [float(line.get(key, 'nan')) for key in ('x', 'y', 'hdg', 'length')]
            values += widths
            if (any(not math.isfinite(value) for value in values) or
                    values[3] <= 0 or any(value <= 0 for value in widths)):
                raise ValueError('Invalid sidewalk geometry')
            return values
        except (AttributeError, TypeError, ValueError, ET.ParseError) as error:
            raise ValueError('Original electric sidewalk road source invalid') from error

    authored = geometry(HERE / 'native/authored-road.xodr')
    recorded = geometry(source(attempt, 'road.xodr'))
    if any(abs(a - b) > 0.05 for a, b in zip(authored, recorded)):
        raise ValueError('Original electric sidewalk road differs from authored geometry')
    x, y, heading, length, left_width, driving_width, sidewalk_width = recorded
    if abs(y) > 0.05 or abs(heading) > 0.001:
        raise ValueError('Original electric sidewalk road orientation differs')
    waypoint = readback.get('waypoint_xyz_m')
    if (not isinstance(waypoint, list) or len(waypoint) != 3 or
            any(type(value) not in (int, float) or not math.isfinite(value)
                for value in waypoint) or
            abs(waypoint[0]) > 1 or abs(waypoint[1] + 5) > 1 or
            not x <= waypoint[0] <= x + length or
            not -driving_width - sidewalk_width <= waypoint[1] <= -driving_width):
        raise ValueError('Original electric Native sidewalk waypoint differs from road')
    return x, x + length, -driving_width - sidewalk_width, -driving_width


def check_original_sidewalk_footprints(rows, attempt):
    """Require original device, operator and pedestrian footprints in lane -2.

    The authored straight road has a 3.5 m right driving lane and a 3.0 m
    sidewalk to its right. Original bounding-box center offsets are recorded,
    so the footprint check uses the source geometry without an origin allowance.
    """
    road_start_x, road_end_x, sidewalk_far_y, sidewalk_near_y = original_sidewalk_bounds(attempt)
    for index, row in enumerate(rows):
        for actor in ('rider', 'operator', 'pedestrian'):
            position = row.get(actor + '_xyz_m')
            extent = row.get(actor + '_bbox_extent_xyz_m')
            offset = row.get(actor + '_bbox_center_xyz_m')
            yaw = row.get(actor + '_yaw_deg')
            if (not isinstance(position, list) or len(position) != 3 or
                    not isinstance(extent, list) or len(extent) != 3 or
                    not isinstance(offset, list) or len(offset) != 3 or
                    type(yaw) not in (int, float) or not math.isfinite(yaw) or
                    any(type(v) not in (int, float) or not math.isfinite(v)
                        for v in position) or
                    any(type(v) not in (int, float) or not math.isfinite(v)
                        for v in offset) or
                    any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0
                        for v in extent)):
                raise ValueError('Original electric sidewalk footprint source missing: ' + actor)
            angle = math.radians(yaw)
            half_x = abs(math.cos(angle)) * extent[0] + abs(math.sin(angle)) * extent[1]
            half_y = abs(math.sin(angle)) * extent[0] + abs(math.cos(angle)) * extent[1]
            center_x = position[0] + offset[0] * math.cos(angle) - offset[1] * math.sin(angle)
            center_y = position[1] + offset[0] * math.sin(angle) + offset[1] * math.cos(angle)
            if (center_x - half_x < road_start_x or
                    center_x + half_x > road_end_x or
                    center_y - half_y < sidewalk_far_y or
                    center_y + half_y > sidewalk_near_y):
                raise ValueError('Original electric ' + actor +
                                 ' footprint leaves authored sidewalk at ' + str(index))


def reviewed_mount_offset(config, evidence):
    """Read the mount offset from the pinned independent electric source review."""
    documents = {}
    for name in ('electric_source_inventory', 'electric_source_review'):
        path = config.get(name + '_path')
        digest = config.get(name + '_sha256')
        if (not isinstance(path, str) or not Path(path).is_file() or
                not isinstance(digest, str) or sha(path) != digest):
            raise ValueError('Original electric mounted operator review source missing')
        documents[name] = strict_json(Path(path).read_text())
    inventory, review = documents.values()
    if review.get('inventory_sha256') != config['electric_source_inventory_sha256']:
        raise ValueError('Original electric mounted operator review inventory differs')
    kind = config.get('device_class')
    assets = [row for row in inventory.get('assets', []) if row.get('device_class') == kind]
    classes = [row for row in review.get('classes', []) if row.get('device_class') == kind]
    if len(assets) != 1 or len(classes) != 1:
        raise ValueError('Original electric mounted operator class review missing')
    mount = classes[0].get('rider_mount')
    asset = assets[0]
    if (not isinstance(mount, dict) or
            mount.get('source_path') != asset.get('rider_mount_source') or
            mount.get('source_sha256') != asset.get('rider_mount_sha256') or
            mount.get('source_sha256') != evidence.get('rider_mount_source_sha256') or
            classes[0].get('source_sha256', {}).get('rider_mount') != mount.get('source_sha256') or
            not isinstance(mount.get('locator'), str) or
            not isinstance(mount.get('source_path'), str) or
            not Path(mount['source_path']).is_file() or
            sha(mount['source_path']) != mount['source_sha256'] or
            mount['locator'] not in Path(mount['source_path']).read_text()):
        raise ValueError('Original electric mounted operator source binding differs')
    offset = mount.get('offset_xyz_m')
    if (not isinstance(offset, list) or len(offset) != 3 or
            any(type(value) not in (int, float) or not math.isfinite(value) or
                abs(value) > 3 for value in offset)):
        raise ValueError('Original electric mounted operator reviewed offset missing')
    return offset


def check_mounted_operator_geometry(rows, offset):
    """Reject broken rigid-mount position and footprint readbacks."""
    reference = None
    previous = None
    for index, row in enumerate(rows):
        operator = row.get('operator_xyz_m')
        rider = row.get('rider_xyz_m')
        extent = row.get('operator_bbox_extent_xyz_m')
        yaw = row.get('rider_yaw_deg')
        if (not isinstance(operator, list) or len(operator) != 3 or
                not isinstance(rider, list) or len(rider) != 3 or
                not isinstance(extent, list) or len(extent) != 3 or
                type(yaw) not in (int, float) or not math.isfinite(yaw) or
                any(type(value) not in (int, float) or not math.isfinite(value)
                    for value in operator + rider) or
                any(type(value) not in (int, float) or not math.isfinite(value) or
                    value <= 0 for value in extent)):
            raise ValueError('Original electric mounted operator geometry missing')
        relative = [operator[axis] - rider[axis] for axis in range(3)]
        distance = math.dist(operator, rider)
        if reference is None:
            reference = distance
        elif (abs(distance - reference) > 0.25 or
              math.dist(relative, previous) > 0.5):
            raise ValueError('Original electric mounted operator pose differs at ' + str(index))
        angle = math.radians(yaw)
        expected = [offset[0] * math.cos(angle) - offset[1] * math.sin(angle),
                    offset[0] * math.sin(angle) + offset[1] * math.cos(angle),
                    offset[2]]
        if math.dist(relative, expected) > 0.25:
            raise ValueError('Original electric mounted operator drift differs at ' + str(index))
        previous = relative
    return reference


def check_original_operator_motion(rows):
    """Join saved mounted-operator displacement to its Native velocity readback."""
    if len(rows) != 600:
        raise ValueError('Original electric operator motion source incomplete')
    for index, row in enumerate(rows):
        for key in ('operator_xyz_m', 'operator_velocity_xyz_mps'):
            values = row.get(key)
            if (not isinstance(values, list) or len(values) != 3 or
                    any(type(value) not in (int, float) or not math.isfinite(value)
                        for value in values)):
                raise ValueError('Original electric operator motion source missing: ' + key)
        if index:
            prior = rows[index - 1]
            elapsed = row['time_s'] - prior['time_s']
            speed = max(math.dist(row['operator_velocity_xyz_mps'], [0, 0, 0]),
                        math.dist(prior['operator_velocity_xyz_mps'], [0, 0, 0]))
            if math.dist(row['operator_xyz_m'], prior['operator_xyz_m']) > speed * elapsed + 0.5:
                raise ValueError('Original electric operator displacement inconsistent')
    for start in range(len(rows) - 20):
        stop = start + 20
        integrated = [0.0, 0.0, 0.0]
        for previous, current in zip(rows[start:stop], rows[start + 1:stop + 1]):
            elapsed = current['time_s'] - previous['time_s']
            for axis in range(3):
                integrated[axis] += 0.5 * (
                    previous['operator_velocity_xyz_mps'][axis] +
                    current['operator_velocity_xyz_mps'][axis]) * elapsed
        observed = [rows[stop]['operator_xyz_m'][axis] -
                    rows[start]['operator_xyz_m'][axis] for axis in range(3)]
        if math.dist(integrated, observed) > 0.5:
            raise ValueError('Original electric operator one-second motion differs from saved velocity')


def check_observed_signal(result, planned, overlap):
    """Require the microphone pulse before original footprint overlap."""
    measured = result.get('measured_values', {})
    pulse = measured.get('first_microphone_pulse_video_frame_approx')
    passed = measured.get('first_full_ahead_frame')
    if type(passed) is not int or not overlap < passed < 600:
        raise ValueError('Original electric pedestrian pass frame missing')
    if planned['requested_signal']:
        # The saved meter declares one second as the conservative microphone
        # onset uncertainty. This is an engineering ordering guard, not a law threshold.
        if type(pulse) is not int or not 0 <= pulse or pulse + 20 >= overlap:
            raise ValueError('Original electric audible signal not observed before overtaking')
    elif pulse is not None:
        raise ValueError('Original electric no-signal contrast includes microphone pulse')
    checks = result.get('target_checks', [])
    request = {'signal_requested': planned['requested_signal'],
               'pause_requested': planned['requested_yield_pause']}
    if (len(checks) != 1 or checks[0].get('requested') != request or
            checks[0].get('matched') is not True or
            checks[0].get('measured') != {
                'pause_observed': planned['requested_yield_pause'],
                'audio_pulse_observed': planned['requested_signal'],
                'full_pass_frame': passed}):
        raise ValueError('Saved electric signal/yield target check differs')
    return pulse


def check_original_playback(attempt, actors, planned, evidence, review):
    """Join the live output command to the original rider and requested frame."""
    path = source(attempt, 'rider-signal-playback.jsonl')
    if (review.get('rider_signal_playback_sha256') != sha(path) or
            review.get('rider_signal_playback_reviewed') is not True):
        raise ValueError('Independent original rider signal playback review missing')
    rows = [strict_json(line) for line in path.read_text().splitlines()]
    if len(rows) != (1 if planned['requested_signal'] else 0):
        raise ValueError('Original rider signal playback count differs')
    if not rows:
        return {'requested': False, 'playback_rows': 0, 'source_sha256': sha(path)}
    row = rows[0]
    start, finish = row.get('playback_started_monotonic_ns'), row.get(
        'playback_finished_monotonic_ns')
    if (row.get('source_kind') != 'live_alsa_rider_signal_playback' or
            type(row.get('video_frame')) is not int or row['video_frame'] != 80 or
            type(row.get('native_frame')) is not int or
            row['native_frame'] != actors[80]['native_frame'] or
            type(row.get('rider_id')) is not int or
            row['rider_id'] != evidence['actor_id'] or
            row.get('blueprint_id') != evidence['blueprint_id'] or
            row.get('waveform') != 'sine_1000_hz_0.25_s' or
            type(row.get('ffmpeg_exit_code')) is not int or
            row['ffmpeg_exit_code'] != 0 or
            not isinstance(row.get('speaker_device_sha256'), str) or
            not re.fullmatch(r'[0-9a-f]{64}', row['speaker_device_sha256']) or
            type(start) is not int or type(finish) is not int or
            not 0 < start < finish <= start + 10_000_000_000):
        raise ValueError('Original rider signal playback source differs')
    if (review.get('rider_speaker_placement_reviewed') is not True or
            review.get('rider_speaker_device_sha256') != row['speaker_device_sha256']):
        raise ValueError('Independent rider speaker placement or device review differs')
    microphone_frames = [strict_json(line) for line in source(
        attempt, 'pedestrian-microphone-frames.jsonl').read_text().splitlines()]
    if len(microphone_frames) != 600:
        raise ValueError('Original rider signal playback clock source incomplete')
    before, after = microphone_frames[79], microphone_frames[80]
    before_ns, after_ns = before.get('monotonic_ns'), after.get('monotonic_ns')
    if (before.get('video_frame') != 79 or after.get('video_frame') != 80 or
            before.get('native_frame') != actors[79]['native_frame'] or
            after.get('native_frame') != actors[80]['native_frame'] or
            type(before_ns) is not int or type(after_ns) is not int or
            not 0 < before_ns < start < finish < after_ns):
        raise ValueError('Original rider signal playback clock differs from Native microphone frames')
    return {'requested': True, 'playback_rows': 1, 'source_sha256': sha(path),
            'video_frame': 80, 'native_frame': actors[80]['native_frame'],
            'speaker_device_sha256': row['speaker_device_sha256'],
            'playback_started_monotonic_ns': start,
            'playback_finished_monotonic_ns': finish,
            'microphone_frame_before_ns': before_ns,
            'microphone_frame_after_ns': after_ns}


def check_original_microphone(attempt, result, actors):
    """Bind the saved participant to original raw PCM and its Native clock map."""
    metadata = strict_json(source(attempt, 'pedestrian-microphone.json').read_text())
    if metadata.get('source_kind') != 'live_external_microphone' or not isinstance(
            metadata.get('pcm_path'), str):
        raise ValueError('Original electric microphone source is not live raw PCM')
    source(attempt, metadata['pcm_path'])
    receipt = validate_microphone_source(attempt)
    if receipt['pcm_bytes'] < 600 * 400 * 2:
        raise ValueError('Original electric microphone PCM is shorter than 600 frames')
    if (metadata.get('pedestrian_id') != result.get('measured_values', {}).get('pedestrian_id') or
            metadata.get('pcm_encoding') not in (None, 'raw_s16le')):
        raise ValueError('Original electric microphone participant or encoding differs')
    frames = [strict_json(line) for line in source(
        attempt, 'pedestrian-microphone-frames.jsonl').read_text().splitlines()]
    if (len(frames) != len(actors) or
            any(type(row.get('pedestrian_id')) is not int or
                row['pedestrian_id'] != metadata['pedestrian_id'] or
                row.get('native_frame') != actor['native_frame']
                for row, actor in zip(frames, actors))):
        raise ValueError('Original electric microphone frame participant or Native clock differs')
    raw = load_pcm(attempt, metadata)
    samples = struct.unpack('<' + 'h' * (len(raw) // 2), raw)
    # The first chunk timestamp is recorded when its 8192-byte read completes.
    # Allow one chunk of clock uncertainty when joining the final Native frame.
    chunk_ns = 8192 * 1_000_000_000 // (RATE * 2)
    last_sample_ns = (metadata['first_chunk_monotonic_ns'] - chunk_ns +
                      len(samples) * 1_000_000_000 // RATE)
    if frames[-1]['monotonic_ns'] > last_sample_ns + chunk_ns:
        raise ValueError('Original electric microphone samples do not cover final Native frame')
    window = RATE // 20
    first_window = None
    for offset in range(0, len(samples) - window + 1, window):
        piece = samples[offset:offset + window]
        rms = math.sqrt(sum(value * value for value in piece) / window) / 32768
        if rms >= .15:
            first_window = offset // window
            break
    if first_window is None:
        pulse_frame = None
        pulse_time_ns = None
        tone_ratio = None
    else:
        piece = samples[first_window * window:(first_window + 1) * window]
        mean = sum(piece) / window
        centered = [value - mean for value in piece]
        energy = sum(value * value for value in centered)
        real = sum(value * math.cos(2 * math.pi * index / 8)
                   for index, value in enumerate(centered))
        imaginary = sum(value * math.sin(2 * math.pi * index / 8)
                        for index, value in enumerate(centered))
        tone_ratio = 2 * (real * real + imaginary * imaginary) / (window * energy) if energy else 0.0
        copied_chunk_duration_ns = 8192 * 1_000_000_000 // (RATE * 2)
        pulse_time_ns = (metadata['first_chunk_monotonic_ns'] - copied_chunk_duration_ns +
                         first_window * window * 1_000_000_000 // RATE)
        pulse_frame = bisect_left([row['monotonic_ns'] for row in frames], pulse_time_ns)
    if result.get('measured_values', {}).get('first_microphone_pulse_window') != first_window or (
            result.get('measured_values', {}).get('first_microphone_pulse_video_frame_approx') != pulse_frame):
        raise ValueError('Saved electric microphone pulse differs from original PCM and clock')
    return {**receipt, 'first_pulse_window': first_window,
            'first_pulse_video_frame_approx': pulse_frame,
            'first_pulse_monotonic_ns_approx': pulse_time_ns,
            'first_pulse_1000_hz_energy_ratio': tone_ratio}


def validate(attempt, case, review_name):
    attempt = Path(attempt).resolve()
    config = strict_json(source(attempt, 'config.json').read_text())
    check_exact_capture_plan(config, case)
    result = strict_json(source(attempt, 'result.json').read_text())
    evidence_path = source(attempt, 'electric-device-evidence.json')
    evidence = strict_json(evidence_path.read_text())
    review = strict_json(source(attempt, review_name).read_text())
    plan = strict_json((HERE / 'electric-alternative-plan.json').read_text())
    selected = [row for row in plan['cases'] if row['case_id'] == case]
    if len(selected) != 1 or config.get('case_id') != case or not case.startswith(PREFIX):
        raise ValueError('Exact electric case absent from pending plan')
    planned = selected[0]
    if (config.get('target_request') != {
            'signal_requested': planned['requested_signal'],
            'pause_requested': planned['requested_yield_pause']} or
            config.get('signal_frame') != (80 if planned['requested_signal'] else None) or
            config.get('pause_window_frames') != (
                [80, 110] if planned['requested_yield_pause'] else [0, 0])):
        raise ValueError('Electric source request differs from exact pending plan')
    rider_target_speed, pedestrian_target_speed, rider_start_x = check_candidate_behavior(config)
    if (config.get('device_class') != selected[0]['device_class'] or
            evidence.get('device_class_requested') != config['device_class'] or
            evidence.get('source_kind') != 'original_native_electric_device_binding' or
            evidence.get('blueprint_id') != config.get('source_bound_blueprint_id')):
        raise ValueError('Original electric class or blueprint binding differs')
    measured = result.get('measured_values', {})
    if (evidence.get('actor_id') != measured.get('rider_id') or
            result.get('electric_device_evidence', {}).get('blueprint_id') != evidence['blueprint_id'] or
            result.get('electric_device_evidence', {}).get('source_hashes') != evidence.get('source_hashes')):
        raise ValueError('Saved electric result differs from original actor binding')
    if type(evidence.get('actor_id')) is not int or evidence['actor_id'] <= 0:
        raise ValueError('Original electric rider Native actor ID missing')
    pedestrian_id = measured.get('pedestrian_id')
    if type(pedestrian_id) is not int or pedestrian_id <= 0:
        raise ValueError('Saved electric pedestrian actor ID missing')
    actors = [strict_json(line) for line in source(attempt, 'sidewalk-actors.jsonl').read_text().splitlines()]
    if len(actors) != 600 or any(type(row.get('rider_id')) is not int or
            row['rider_id'] != evidence['actor_id'] or
            row.get('rider_device_blueprint') != evidence['blueprint_id'] for row in actors):
        raise ValueError('Original electric actor readback incomplete or changed')
    operator_id = evidence.get('operator_actor_id')
    operator_blueprint = evidence.get('operator_blueprint_id')
    mount_sha = evidence.get('rider_mount_source_sha256')
    if (type(operator_id) is not int or operator_id <= 0 or
            operator_id in (evidence['actor_id'], pedestrian_id) or
            not isinstance(operator_blueprint, str) or
            not operator_blueprint.startswith('walker.pedestrian.') or
            type(evidence.get('operator_parent_actor_id')) is not int or
            evidence['operator_parent_actor_id'] != evidence['actor_id'] or
            not isinstance(mount_sha, str) or
            not re.fullmatch(r'[0-9a-f]{64}', mount_sha)):
        raise ValueError('Original electric mounted operator evidence missing')
    if any(type(row.get('operator_actor_id')) is not int or
           row['operator_actor_id'] != operator_id or
           row.get('operator_blueprint_id') != operator_blueprint or
           row.get('operator_role_name') != 'c230266_mounted_operator' or
           type(row.get('operator_parent_actor_id')) is not int or
           row['operator_parent_actor_id'] != evidence['actor_id'] or
           row.get('operator_mount_source_sha256') != mount_sha or
           not isinstance(row.get('operator_xyz_m'), list) or
           len(row['operator_xyz_m']) != 3 or
           any(type(value) not in (int, float) or not math.isfinite(value)
               for value in row['operator_xyz_m']) or
           not isinstance(row.get('operator_velocity_xyz_mps'), list) or
           len(row['operator_velocity_xyz_mps']) != 3 or
           any(type(value) not in (int, float) or not math.isfinite(value)
               for value in row['operator_velocity_xyz_mps']) for row in actors):
        raise ValueError('Original electric mounted operator frame readback differs')
    if any(type(row.get('pedestrian_id')) is not int or
           row['pedestrian_id'] != pedestrian_id for row in actors):
        raise ValueError('Original electric pedestrian actor differs from saved microphone participant')
    rider_start = actors[0].get('rider_xyz_m')
    pedestrian_start = actors[0].get('pedestrian_xyz_m')
    if (not isinstance(rider_start, list) or len(rider_start) != 3 or
            any(type(value) not in (int, float) or not math.isfinite(value)
                for value in rider_start) or
            abs(rider_start[0] - rider_start_x) > 0.25 or
            abs(rider_start[1] + 4.5) > 0.25):
        raise ValueError('Original electric rider start differs from selected candidate')
    if (not isinstance(pedestrian_start, list) or len(pedestrian_start) != 3 or
            any(type(value) not in (int, float) or not math.isfinite(value)
                for value in pedestrian_start) or
            abs(pedestrian_start[0]) > 0.25 or
            abs(pedestrian_start[1] + 5.7) > 0.25):
        raise ValueError('Original electric pedestrian start differs from authored sidewalk')
    observed_pause = check_original_motion(actors)
    overlap, full_ahead = check_original_pass(actors, measured)
    check_original_sidewalk_footprints(actors, attempt)
    saved_pause = measured.get('first_rider_pause_frame')
    if saved_pause != observed_pause:
        raise ValueError('Saved electric pause differs from original Native motion')
    if planned['requested_yield_pause']:
        if observed_pause is None or not 80 <= observed_pause < 110:
            raise ValueError('Original electric requested yield pause was not realized')
    elif observed_pause is not None:
        raise ValueError('Original electric no-yield contrast includes rider pause')
    observed_pulse = check_observed_signal(result, planned, overlap)
    playback = check_original_playback(attempt, actors, planned, evidence, review)
    microphone = check_original_microphone(attempt, result, actors)
    if planned['requested_signal']:
        # The first copied 8192-byte chunk has an upper-bound timestamp.
        # Allow one chunk of uncertainty on either side of live playback.
        chunk_uncertainty_ns = 8192 * 1_000_000_000 // (RATE * 2)
        pulse_ns = microphone['first_pulse_monotonic_ns_approx']
        if (pulse_ns is None or
                pulse_ns < playback['playback_started_monotonic_ns'] - chunk_uncertainty_ns or
                pulse_ns > playback['playback_finished_monotonic_ns'] + chunk_uncertainty_ns):
            raise ValueError('Original electric microphone pulse differs from live rider playback clock')
        if microphone['first_pulse_1000_hz_energy_ratio'] < 0.3:
            raise ValueError('Original electric microphone pulse lacks rider 1000 Hz tone')
    for index, row in enumerate(actors):
        speed = row.get('requested_speed_mps')
        pedestrian_speed = row.get('pedestrian_requested_speed_mps')
        expected_speed = 0.0 if planned['requested_yield_pause'] and 80 <= index < 110 else rider_target_speed
        if (row.get('video_frame') != index or
                row.get('signal_request') is not (planned['requested_signal'] and index == 80) or
                type(speed) not in (int, float) or not math.isfinite(speed) or
                abs(speed - expected_speed) > 1e-6):
            raise ValueError('Original electric signal/yield source request differs at ' + str(index))
        if (type(pedestrian_speed) not in (int, float) or
                not math.isfinite(pedestrian_speed) or
                abs(pedestrian_speed - pedestrian_target_speed) > 1e-6):
            raise ValueError('Original electric pedestrian speed request differs at ' + str(index))
    for prefix in SOURCES:
        path = Path(config.get(prefix + '_source', ''))
        expected = config.get(prefix + '_sha256')
        if (not path.is_file() or sha(path) != expected or
                evidence.get('source_hashes', {}).get(prefix) != expected):
            raise ValueError('Original electric source differs: ' + prefix)
    if (review.get('electric_device_evidence_sha256') != sha(evidence_path) or
            review.get('electric_asset_class_reviewed') is not True or
            review.get('electric_type_reviewed') is not True or
            review.get('electric_motor_power_reviewed') is not True):
        raise ValueError('Independent electric class/type/power review incomplete')
    if review.get('legal_verdict_claimed') is True:
        raise ValueError('Electric review cannot prelabel legal outcome')
    check_mounted_operator_geometry(actors, reviewed_mount_offset(config, evidence))
    check_original_operator_motion(actors)
    return {'case_id': case, 'electric_evidence_sha256': sha(evidence_path),
            'device_class': config['device_class'], 'blueprint_id': evidence['blueprint_id'],
            'pedestrian_actor_id': pedestrian_id,
            'source_hashes': evidence['source_hashes'],
            'observed_microphone_pulse_frame': observed_pulse,
            'original_footprint_overlap_frame': overlap,
            'original_full_ahead_frame': full_ahead,
            'original_microphone_pcm_sha256': microphone['pcm_sha256'],
            'original_rider_signal_playback': playback}


def electric_source_identity(path):
    """Read one source while pinning its path entry and underlying file."""
    path = Path(path)
    if not path.is_file():
        raise ValueError('Original electric source changed during delivery audit: ' + str(path))
    resolved = str(path.resolve())
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    before_link, before_file = path.lstat(), path.stat()
    digest = sha(path)
    after_link, after_file = path.lstat(), path.stat()
    if (str(path.resolve()) != resolved or
            any(getattr(before_link, field) != getattr(after_link, field) or
                getattr(before_file, field) != getattr(after_file, field)
                for field in fields)):
        raise ValueError('Original electric source changed during delivery audit: ' + str(path))
    return {'resolved': resolved, 'sha256': digest,
            'link': {field: getattr(after_link, field) for field in fields},
            'file': {field: getattr(after_file, field) for field in fields}}


def snapshot_electric_sources(attempt, review_name):
    """Pin the saved and reviewed electric bytes consumed by this audit."""
    attempt = Path(attempt).resolve()
    names = ('config.json', 'result.json', 'electric-device-evidence.json',
             'rider-signal-playback.jsonl', 'sidewalk-actors.jsonl',
             'pedestrian-microphone.json', 'pedestrian-microphone-frames.jsonl',
             review_name)
    paths = [attempt / name for name in names]
    for name in names:
        source(attempt, name)
    config = strict_json((attempt / 'config.json').read_bytes())
    microphone = strict_json(source(attempt, 'pedestrian-microphone.json').read_bytes())
    pcm_name = microphone.get('pcm_path')
    if not isinstance(pcm_name, str):
        raise ValueError('Original electric microphone PCM source missing')
    source(attempt, pcm_name)
    paths.append(attempt / pcm_name)
    paths.extend((HERE / 'electric-alternative-plan.json',
                  HERE / 'native/authored-road.xodr'))
    for prefix in SOURCES:
        value = config.get(prefix + '_source')
        if not isinstance(value, str) or not Path(value).is_file():
            raise ValueError('Original electric selected source missing: ' + prefix)
        paths.append(Path(value))
    for key in ('electric_source_inventory_path', 'electric_source_review_path'):
        value = config.get(key)
        if not isinstance(value, str) or not Path(value).is_file():
            raise ValueError('Original electric reviewed source missing: ' + key)
        paths.append(Path(value))
    inventory = strict_json(Path(config['electric_source_inventory_path']).read_bytes())
    review = strict_json(Path(config['electric_source_review_path']).read_bytes())
    for asset in inventory.get('assets', []):
        for prefix in (*SOURCES, 'rider_mount'):
            value = asset.get(prefix + '_source') if isinstance(asset, dict) else None
            if not isinstance(value, str) or not Path(value).is_file():
                raise ValueError('Original electric reviewed source missing: ' + prefix)
            paths.append(Path(value))
    for row in review.get('classes', []):
        registration = row.get('native_blueprint_registration') if isinstance(row, dict) else None
        value = registration.get('source') if isinstance(registration, dict) else None
        if not isinstance(value, str) or not Path(value).is_file():
            raise ValueError('Original electric Native registration source missing')
        paths.append(Path(value))
    return {str(path): electric_source_identity(path) for path in paths}


def verify_electric_source_snapshot(snapshot):
    for name, expected in snapshot.items():
        path = Path(name)
        if electric_source_identity(path) != expected:
            raise ValueError('Original electric source changed during delivery audit: ' + name)


def audit(args):
    snapshot = snapshot_electric_sources(args.attempt, args.review)
    binding = validate(args.attempt, args.case, args.review)
    verify_electric_source_snapshot(snapshot)
    result = strict_json(source(Path(args.attempt).resolve(), 'result.json').read_text())
    verify_measured_values(args.attempt, result.get('measured_values'))
    proof = base_audit(args)
    try:
        verify_electric_source_snapshot(snapshot)
    except ValueError:
        Path(args.output).unlink(missing_ok=True)
        Path(args.output).with_name('source-decode-' + args.case.rsplit('__', 1)[-1] + '.json').unlink(missing_ok=True)
        raise
    proof['base_auditor_sha256'] = proof['auditor_sha256']
    proof['auditor_sha256'] = sha(Path(__file__).resolve())
    proof['electric_source_binding'] = binding
    proof['electric_source_reviewed'] = True
    Path(args.output).write_text(json.dumps(proof, indent=2) + '\n')
    return proof


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--attempt', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--review', default='independent-sidewalk-review.json')
    parser.add_argument('--trace', default='trace.jsonl')
    parser.add_argument('--video', default='raw.mkv')
    parser.add_argument('--job', default='unbound')
    parser.add_argument('--attempt-number', type=int, default=1)
    parser.add_argument('--recording-id', default='unbound')
    args = parser.parse_args()
    print(json.dumps(audit(args)))
