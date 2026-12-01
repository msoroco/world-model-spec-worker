"""Unselected C62507 exit-road construction and saved meter proposal.

The original C228131 cell is enter_road. This module does not select an exit
case or claim actor eligibility for the unallocated C62507 catalog cell.
"""
import hashlib
import json
import math

FRAMES = 600
RATE_HZ = 20
CAMERAS = ('overview', 'approach', 'reference_corner', 'driver_reference')
EXIT_X_M = {'indicated_exit': 0.0, 'outside_exit': 60.0}
ROUTE_ROADS = {'indicated_exit': (1, 4, 2), 'outside_exit': (6, 5, 9)}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def finite(value, reason):
    require(type(value) in (int, float) and math.isfinite(value), reason)
    return float(value)


def target(mode, frame):
    require(mode in EXIT_X_M and type(frame) is int and 0 <= frame < FRAMES,
            'Unknown controlled-exit target')
    time_s = frame / RATE_HZ
    crossing_x = EXIT_X_M[mode]
    ramp_start_x = crossing_x - 40 * (2.5 / 9)
    if time_s < 3:
        x, y = ramp_start_x - 5.4 + 1.8 * time_s, 0.0
    elif time_s < 23:
        progress = (time_s - 3) / 20
        x, y = ramp_start_x + 40 * progress, -9 * progress
    else:
        x, y = ramp_start_x + 40 + 1.5 * (time_s - 23), -9.0
    # A 1 m half-width footprint first leaves the highway when the center
    # passes y=-2.5 m relative to the authored edge at y=-3.5 m.
    return {'x_m': x, 'y_m': y,
            'target_speed_mps': 2.0,
            'requested_crossing_x_m': crossing_x,
            'reference_frame': 'authored highway to frontage road',
            'requested_direction': 'from_highway'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def rows(raw):
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def measure(poses_raw, frames_raw, context_raw, road_raw):
    """Find original footprint leave events without deciding the legal outcome."""
    context = json.loads(context_raw)
    require(context.get('source_kind') in ('synthetic_cpu', 'original_native'),
            'Original or declared diagnostic source kind missing')
    require(context.get('road_source_sha256') == sha(road_raw),
            'Exit road source hash differs')
    for key in ('controlled_access_designation_sha256',
                'official_device_authority_sha256', 'device_content_sha256',
                'device_erection_sha256', 'exit_extent_source_sha256'):
        value = context.get(key)
        require(isinstance(value, str) and len(value) == 64 and
                all(ch in '0123456789abcdef' for ch in value), key + ' missing')
    require(context.get('controlled_access_highway') is True and
            context.get('device_official') is True and
            context.get('device_erected') is True and
            context.get('device_indicates_exit') is True,
            'Controlled-access and official indicated exit source missing')
    gate = context.get('indicated_exit_x_interval_m')
    require(isinstance(gate, list) and len(gate) == 2,
            'Indicated exit extent missing')
    lo, hi = (finite(value, 'Indicated exit extent missing') for value in gate)
    require(lo < hi, 'Indicated exit extent differs')
    edge = finite(context.get('highway_edge_y_m'), 'Highway edge missing')
    poses, frames = rows(poses_raw), rows(frames_raw)
    require(len(poses) == len(frames) == FRAMES,
            '30-second original exit coverage missing')
    original = context['source_kind'] == 'original_native'
    mode = context.get('exit_mode')
    if original:
        require(mode in EXIT_X_M, 'Original exit mode missing')
    previous_inside = None
    previous_native = None
    previous_center = None
    events = []
    road_ids = []
    for index, (pose, frame) in enumerate(zip(poses, frames)):
        native = pose.get('native_frame')
        time_s = finite(pose.get('time_s'), 'Exit pose time missing')
        require(pose.get('video_frame') == frame.get('video_frame') == index
                and native == frame.get('native_frame') and type(native) is int
                and (previous_native is None or native == previous_native + 1)
                and abs(time_s - index / RATE_HZ) < 1e-8
                and abs(time_s - finite(frame.get('time_s'), 'Exit frame time missing')) < 1e-8,
                'Exit pose/frame join differs')
        previous_native = native
        cameras = pose.get('camera_native_frames')
        require(isinstance(cameras, dict) and set(cameras) == set(CAMERAS)
                and cameras == frame.get('camera_native_frames')
                and all(cameras[name] == native for name in CAMERAS),
                'Four original exit camera joins missing')
        require(pose.get('vehicle_id') == poses[0].get('vehicle_id') and
                pose.get('vehicle_id'), 'Exit vehicle identity differs')
        center = pose.get('center_xy_m')
        require(isinstance(center, list) and len(center) == 2,
                'Exit vehicle center missing')
        x, y = (finite(value, 'Exit vehicle center missing') for value in center)
        if previous_center is not None:
            # This is a capture-integrity bound, not a statutory speed cutoff.
            require(math.hypot(x - previous_center[0], y - previous_center[1]) <= 5,
                    'Exit vehicle pose discontinuity')
        previous_center = (x, y)
        footprint = pose.get('footprint_m')
        require(isinstance(footprint, dict), 'Exit vehicle footprint missing')
        min_x, max_x, min_y, max_y = (
            finite(footprint.get(key), 'Exit vehicle footprint missing')
            for key in ('min_x', 'max_x', 'min_y', 'max_y'))
        require(min_x < max_x and min_y < max_y and
                min_x <= x <= max_x and min_y <= y <= max_y,
                'Exit vehicle footprint differs from center')
        half_width = finite(pose.get('footprint_half_width_m'),
                            'Exit vehicle footprint missing')
        half_length = finite(pose.get('footprint_half_length_m'),
                             'Exit vehicle footprint missing')
        require(abs(half_width - (max_y - min_y) / 2) < 1e-6 and
                abs(half_length - (max_x - min_x) / 2) < 1e-6,
                'Exit vehicle footprint dimensions differ')
        if original:
            waypoint = pose.get('road_waypoint')
            require(isinstance(waypoint, dict) and
                    type(waypoint.get('road_id')) is int and
                    type(waypoint.get('lane_id')) is int and
                    0 <= finite(waypoint.get('distance_m'),
                                'Original exit road projection missing') <= 3,
                    'Original exit road projection missing')
            road_ids.append(waypoint['road_id'])
        inside = min_y >= edge
        if previous_inside is True and inside is False:
            events.append({'video_frame': index, 'native_frame': native,
                           'time_s': time_s, 'measured_center_x_m': x,
                           'within_indicated_exit': lo <= x <= hi})
        previous_inside = inside
    require(len(events) == 1, 'Exactly one measured exit event required')
    road_occupancy = None
    if original:
        event_index = events[0]['video_frame']
        highway_road, branch_road, frontage_road = ROUTE_ROADS[mode]
        expected = (highway_road, branch_road, frontage_road)
        phase = 0
        transitions = []
        for index, road_id in enumerate(road_ids):
            if road_id == expected[phase]:
                continue
            require(phase < 2 and road_id == expected[phase + 1],
                    'Original exit vehicle road sequence missing')
            phase += 1
            transitions.append(index)
        require(road_ids[0] == highway_road and phase == 2 and
                transitions[0] <= event_index < transitions[1] and
                transitions[1] <= FRAMES - 100,
                'Original exit vehicle road sequence missing')
        road_occupancy = {'source': 'actor-poses.jsonl',
                          'frames': FRAMES, 'exit_mode': mode,
                          'highway_road_id': highway_road,
                          'branch_road_id': branch_road,
                          'frontage_road_id': frontage_road,
                          'transition_frames': transitions,
                          'road_ids_sha256': sha(json.dumps(road_ids).encode())}
    return {'format': 'nrs-484b-587-1-saved-exit-facts-v1',
            'source_kind': context['source_kind'],
            'pose_sha256': sha(poses_raw), 'frame_map_sha256': sha(frames_raw),
            'context_sha256': sha(context_raw), 'road_sha256': sha(road_raw),
            'frame_count': FRAMES, 'duration_s': FRAMES / RATE_HZ,
            'four_camera_joins': FRAMES * len(CAMERAS),
            'exit_events': events,
            'fixed_exit_geometry': {'highway_edge_y_m': edge,
                                    'indicated_exit_x_interval_m': [lo, hi]},
            'road_occupancy': road_occupancy,
            'official_device_authority_independently_reviewed': False,
            'legal_result': None, 'physical_completion_verified': False}
