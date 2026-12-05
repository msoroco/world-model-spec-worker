"""Compare separately measured from-highway exits without assigning a verdict.

This unselected comparison is usable only after each candidate's saved source
auditor has produced its own exit facts. It does not bind an actor to C62507.
"""
import hashlib
import json
import math
from pathlib import Path

from exit_candidate import CAMERAS, ROUTE_ROADS
from exit_finalize import AUTHORITY, observation
from exit_geometry import open_drive


def _config_sha256(mode):
    path = Path(__file__).resolve().parents[1] / 'exit-candidate' / (mode + '.json')
    config = json.loads(path.read_text())
    return hashlib.sha256(json.dumps(config, sort_keys=True,
        separators=(',', ':')).encode()).hexdigest()


def compare_facts(indicated, outside):
    if indicated.get('source_kind') != outside.get('source_kind'):
        raise ValueError('Exit comparison mixes original and diagnostic sources')
    for label, facts in (('indicated', indicated), ('outside', outside)):
        if (facts.get('frame_count') != 600 or facts.get('four_camera_joins') != 2400
                or len(facts.get('exit_events', [])) != 1):
            raise ValueError(label + ' original exit measurement incomplete')
        if (facts.get('access_review_status') != facts.get('device_review_status')
                or facts.get('access_review_status') not in
                ('synthetic_diagnostic', 'independently_reviewed')):
            raise ValueError(label + ' access/device review mismatch')
        if facts.get('physical_completion_verified') is not False or facts.get('legal_result') is not None:
            raise ValueError(label + ' exit facts claim unverified acceptance')
        geometry = facts.get('fixed_exit_geometry')
        if (not isinstance(geometry, dict) or
                type(geometry.get('highway_edge_y_m')) not in (int, float) or
                not math.isfinite(geometry['highway_edge_y_m']) or
                not isinstance(geometry.get('indicated_exit_x_interval_m'), list) or
                len(geometry['indicated_exit_x_interval_m']) != 2 or
                any(type(value) not in (int, float) or not math.isfinite(value)
                    for value in geometry['indicated_exit_x_interval_m']) or
                not geometry['indicated_exit_x_interval_m'][0] <
                    geometry['indicated_exit_x_interval_m'][1]):
            raise ValueError(label + ' fixed exit geometry missing')
        event = facts['exit_events'][0]
        lo, hi = geometry['indicated_exit_x_interval_m']
        if (type(event.get('measured_center_x_m')) not in (int, float) or
                not math.isfinite(event['measured_center_x_m']) or
                event.get('within_indicated_exit') is not
                (lo <= event['measured_center_x_m'] <= hi)):
            raise ValueError(label + ' indicated exit classification differs from measured source')
        review = facts.get('device_visual_review')
        if (not isinstance(review, dict) or review.get('device_visible') is not True
                or review.get('exit_indication_visible') is not True
                or type(review.get('video_frame')) is not int
                or not 0 <= review['video_frame'] < facts['exit_events'][0]['video_frame']
                or review.get('overview_sha256') != facts.get('source_sha256', {}).get('overview.mkv')):
            raise ValueError(label + ' source-bound exit device visual review missing')
        if facts.get('source_kind') == 'original_native':
            if (review.get('device_actor_id') != facts.get('device_actor_id')
                    or review.get('device_pose_sha256') !=
                    facts.get('source_sha256', {}).get('device-poses.jsonl')):
                raise ValueError(label + ' original exit reviewed actor/frame source missing')
            profile = facts.get('original_device_profile')
            if (not isinstance(profile, dict)
                    or not isinstance(profile.get('blueprint_id'), str)
                    or not profile['blueprint_id'].startswith('static.prop.')
                    or not isinstance(profile.get('location_m'), list)
                    or len(profile['location_m']) != 3
                    or any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in profile['location_m'])
                    or any(type(profile.get(angle)) not in (int, float)
                           or not math.isfinite(profile[angle])
                           for angle in ('yaw_deg', 'pitch_deg', 'roll_deg'))
                    or not geometry['indicated_exit_x_interval_m'][0] <=
                        profile['location_m'][0] <= geometry['indicated_exit_x_interval_m'][1]):
                raise ValueError(label + ' original exit device profile missing')
            device_pose = facts.get('original_device_pose_join')
            if (not isinstance(device_pose, dict)
                    or device_pose.get('joined_frames') != 600
                    or device_pose.get('device_actor_id') != facts.get('device_actor_id')
                    or device_pose.get('device_pose_sha256') !=
                        facts.get('source_sha256', {}).get('device-poses.jsonl')):
                raise ValueError(label + ' original exit device pose join missing')
            binding = facts.get('original_capture_binding')
            expected_mode = 'indicated_exit' if label == 'indicated' else 'outside_exit'
            if (not isinstance(binding, dict)
                    or not isinstance(binding.get('capture_seal_sha256'), str)
                    or len(binding['capture_seal_sha256']) != 64
                    or not isinstance(binding.get('acquisition_provenance_sha256'), str)
                    or len(binding['acquisition_provenance_sha256']) != 64
                    or not isinstance(binding.get('acquisition_context_sha256'), str)
                    or len(binding['acquisition_context_sha256']) != 64
                    or binding.get('candidate_config_sha256') != _config_sha256(expected_mode)
                    or binding.get('authored_road_sha256') != hashlib.sha256(
                        open_drive().encode()).hexdigest()):
                raise ValueError(label + ' original exit capture binding missing')
            if (facts.get('original_device_pixels_verified') is not True
                    or not isinstance(review.get('frame_rgb_sha256'), str)
                    or len(review['frame_rgb_sha256']) != 64
                    or not isinstance(review.get('region_rgb_sha256'), str)
                    or len(review['region_rgb_sha256']) != 64
                    or not isinstance(review.get('bbox_xyxy_px'), list)
                    or len(review['bbox_xyxy_px']) != 4
                    or any(type(value) is not int for value in review['bbox_xyxy_px'])):
                raise ValueError(label + ' original exit reviewed pixels missing')
            decoded = facts.get('source_decode_receipts')
            if (facts.get('video_decode_verified') is not True
                    or not isinstance(decoded, dict) or set(decoded) != set(CAMERAS)):
                raise ValueError(label + ' original exit source decodes missing')
            for name in CAMERAS:
                receipt = decoded[name]
                if (receipt.get('frames') != 600
                        or receipt.get('video_sha256') != facts.get('source_sha256', {}).get(name + '.mkv')
                        or not receipt.get('rgb_sequence_sha256')
                        or not receipt.get('auditor_sha256')):
                    raise ValueError(label + ' original exit source decode differs: ' + name)
            overview_size = decoded['overview'].get('dimensions')
            if (not isinstance(overview_size, (list, tuple)) or len(overview_size) != 2
                    or any(type(value) is not int or value <= 0 for value in overview_size)):
                raise ValueError(label + ' original exit overview dimensions missing')
            left, top, right, bottom = review['bbox_xyxy_px']
            if not (0 <= left < right <= overview_size[0] and
                    0 <= top < bottom <= overview_size[1]):
                raise ValueError(label + ' original exit reviewed region outside decoded frame')
            motion = facts.get('motion_trace_join')
            if (not isinstance(motion, dict) or motion.get('joined_frames') != 600
                    or motion.get('trace_sha256') != facts.get('source_sha256', {}).get('trace.jsonl')):
                raise ValueError(label + ' original exit motion trace join missing')
            occupancy = facts.get('road_occupancy')
            expected_highway, expected_road, expected_frontage = ROUTE_ROADS[expected_mode]
            if (not isinstance(occupancy, dict) or occupancy.get('frames') != 600
                    or occupancy.get('exit_mode') != expected_mode
                    or occupancy.get('highway_road_id') != expected_highway
                    or occupancy.get('branch_road_id') != expected_road
                    or occupancy.get('frontage_road_id') != expected_frontage
                    or not isinstance(occupancy.get('transition_frames'), list)
                    or len(occupancy['transition_frames']) != 2
                    or any(type(frame) is not int for frame in occupancy['transition_frames'])
                    or not 0 < occupancy['transition_frames'][0] <= facts['exit_events'][0]['video_frame']
                    < occupancy['transition_frames'][1] <= 500
                    or not isinstance(occupancy.get('road_ids_sha256'), str)
                    or len(occupancy['road_ids_sha256']) != 64):
                raise ValueError(label + ' original exit road occupancy missing')
    fixed = ('road.xodr', *AUTHORITY)
    for source in fixed:
        if (not indicated.get('source_sha256', {}).get(source)
                or indicated['source_sha256'][source] != outside.get('source_sha256', {}).get(source)):
            raise ValueError('Exit comparison fixed source differs: ' + source)
    if indicated['fixed_exit_geometry'] != outside['fixed_exit_geometry']:
        raise ValueError('Exit comparison fixed highway edge or indicated extent differs')
    if (indicated['source_kind'] == 'original_native' and
            indicated['original_device_profile'] != outside['original_device_profile']):
        raise ValueError('Exit comparison fixed device prop/placement differs')
    first = indicated['exit_events'][0]
    second = outside['exit_events'][0]
    if first.get('within_indicated_exit') is not True or second.get('within_indicated_exit') is not False:
        raise ValueError('Exit comparison lacks indicated/outside contrast')
    if first.get('measured_center_x_m') == second.get('measured_center_x_m'):
        raise ValueError('Exit comparison lacks measured crossing difference')
    return {'format': 'nrs-484b-587-1-unselected-exit-comparison-v1',
            'source_kind': indicated['source_kind'], 'fixed_source_paths': list(fixed),
            'indicated_exit_event': first, 'outside_exit_event': second,
            'physical_completion_verified': False, 'legal_result': None,
            'selected_for_delivery': False}


def compare_attempts(indicated_root, outside_root):
    return compare_facts(observation(indicated_root), observation(outside_root))
