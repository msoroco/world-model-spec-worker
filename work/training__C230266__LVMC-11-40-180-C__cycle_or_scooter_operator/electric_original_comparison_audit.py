"""Independent original-attempt comparisons for pending electric alternatives.

This tool cannot confer source class review or delivery readiness. It runs only
after each original attempt has a source-bound individual delivery receipt.
"""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

from delivery_audit import source as attempt_source
from original_comparison_audit import (load, sha, source_snapshot,
                                       source_identity_snapshot,
                                       verify_source_snapshot, verify_sustained_yield_pause)

ROOT = Path(__file__).resolve().parent
AID = ROOT.name
PAIRS = {
    'ebike_audible_signal': ('ebike_signal_yield', 'ebike_no_signal', 'signal_frame'),
    'ebike_pedestrian_yield': ('ebike_signal_yield', 'ebike_no_yield', 'pause_window_frames'),
    'escooter_audible_signal': ('escooter_signal_yield', 'escooter_no_signal', 'signal_frame'),
    'escooter_pedestrian_yield': ('escooter_signal_yield', 'escooter_no_yield', 'pause_window_frames'),
}
SOURCES = ('native_asset', 'legal_class', 'device_type', 'motor_power')
START_TOLERANCE_M = 0.25
SHARED_PATH_TOLERANCE_M = 0.5
SHARED_APPROACH_FRAMES = 80


def fixed_original_geometry(a, b):
    """Check source positions for conditions held fixed across electric attempts."""
    first, second = a.get('actors'), b.get('actors')
    if not isinstance(first, list) or not isinstance(second, list) or len(first) != 600 or len(second) != 600:
        raise ValueError('Electric comparison lacks complete original actor paths')
    maxima = {'rider_start_m': 0.0, 'pedestrian_start_m': 0.0,
              'pedestrian_path_m': 0.0, 'rider_approach_m': 0.0,
              'pedestrian_velocity_mps': 0.0, 'rider_approach_velocity_mps': 0.0,
              'pedestrian_heading_deg': 0.0, 'rider_approach_heading_deg': 0.0,
              'pedestrian_extent_m': 0.0, 'rider_extent_m': 0.0}
    maxima.update(pedestrian_center_offset_m=0.0, rider_center_offset_m=0.0)
    for frame, (left, right) in enumerate(zip(first, second)):
        if left.get('video_frame') != frame or right.get('video_frame') != frame:
            raise ValueError('Electric comparison original actor frame order differs')
        distances = {}
        for name in ('rider', 'pedestrian'):
            key = name + '_xyz_m'
            x, y = left.get(key), right.get(key)
            if (not isinstance(x, list) or not isinstance(y, list) or len(x) != 3 or len(y) != 3 or
                    any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                        for v in x + y)):
                raise ValueError('Electric comparison original actor coordinates invalid')
            distances[name] = math.dist(x, y)
            if name == 'pedestrian' or frame < SHARED_APPROACH_FRAMES:
                velocities = [row.get(name + '_velocity_xyz_mps') for row in (left, right)]
                if any(not isinstance(velocity, list) or len(velocity) != 3 or
                       any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in velocity) for velocity in velocities):
                    raise ValueError('Electric comparison original actor velocity invalid')
                velocity_key = ('pedestrian_velocity_mps' if name == 'pedestrian'
                                else 'rider_approach_velocity_mps')
                maxima[velocity_key] = max(maxima[velocity_key], math.dist(*velocities))
            extents = [row.get(name + '_bbox_extent_xyz_m') for row in (left, right)]
            if any(not isinstance(box, list) or len(box) != 3 or
                   any(type(value) not in (int, float) or not math.isfinite(value) or
                       value <= 0 for value in box) for box in extents):
                raise ValueError('Electric comparison original actor footprint invalid')
            maxima[name + '_extent_m'] = max(
                maxima[name + '_extent_m'], math.dist(*extents))
            offsets = [row.get(name + '_bbox_center_xyz_m', [0, 0, 0])
                       for row in (left, right)]
            if any(not isinstance(offset, list) or len(offset) != 3 or
                   any(type(value) not in (int, float) or not math.isfinite(value)
                       for value in offset) for offset in offsets):
                raise ValueError('Electric comparison original actor center offset invalid')
            maxima[name + '_center_offset_m'] = max(
                maxima[name + '_center_offset_m'], math.dist(*offsets))
            headings = [row.get(name + '_yaw_deg') for row in (left, right)]
            if any(type(value) not in (int, float) or not math.isfinite(value)
                   for value in headings):
                raise ValueError('Electric comparison original actor heading invalid')
            difference = abs((headings[0] - headings[1] + 180) % 360 - 180)
            if name == 'pedestrian':
                maxima['pedestrian_heading_deg'] = max(
                    maxima['pedestrian_heading_deg'], difference)
            elif frame < SHARED_APPROACH_FRAMES:
                maxima['rider_approach_heading_deg'] = max(
                    maxima['rider_approach_heading_deg'], difference)
        if frame == 0:
            maxima['rider_start_m'] = distances['rider']
            maxima['pedestrian_start_m'] = distances['pedestrian']
        maxima['pedestrian_path_m'] = max(maxima['pedestrian_path_m'], distances['pedestrian'])
        if frame < SHARED_APPROACH_FRAMES:
            maxima['rider_approach_m'] = max(maxima['rider_approach_m'], distances['rider'])
    if maxima['rider_start_m'] > START_TOLERANCE_M or maxima['pedestrian_start_m'] > START_TOLERANCE_M:
        raise ValueError('Electric comparison changed original start geometry')
    if maxima['pedestrian_path_m'] > SHARED_PATH_TOLERANCE_M:
        raise ValueError('Electric comparison changed original pedestrian path')
    if maxima['rider_approach_m'] > SHARED_PATH_TOLERANCE_M:
        raise ValueError('Electric comparison changed original shared rider approach')
    if maxima['pedestrian_velocity_mps'] > 0.5:
        raise ValueError('Electric comparison changed original pedestrian velocity')
    if maxima['rider_approach_velocity_mps'] > 0.5:
        raise ValueError('Electric comparison changed original shared rider approach velocity')
    if maxima['pedestrian_heading_deg'] > 10 or maxima['rider_approach_heading_deg'] > 10:
        raise ValueError('Electric comparison changed original actor heading')
    if maxima['pedestrian_extent_m'] > 0.1 or maxima['rider_extent_m'] > 0.1:
        raise ValueError('Electric comparison changed original actor footprint')
    if (maxima['pedestrian_center_offset_m'] > 0.1 or
            maxima['rider_center_offset_m'] > 0.1):
        raise ValueError('Electric comparison changed original actor footprint center')
    return maxima


def bind_electric(attempt, item):
    attempt = Path(attempt).resolve()
    path = attempt_source(attempt, 'electric-device-evidence.json')
    evidence = json.loads(path.read_text())
    config = item['config']
    if (evidence.get('source_kind') != 'original_native_electric_device_binding' or
            evidence.get('device_class_requested') != config.get('device_class') or
            evidence.get('blueprint_id') != config.get('source_bound_blueprint_id') or
            evidence.get('actor_id') != item['result']['measured_values'].get('rider_id')):
        raise ValueError('Original electric actor/class binding differs')
    for prefix in SOURCES:
        source = Path(config.get(prefix + '_source', ''))
        expected = config.get(prefix + '_sha256')
        if (not source.is_file() or sha(source) != expected or
                evidence.get('source_hashes', {}).get(prefix) != expected):
            raise ValueError('Original electric source differs: ' + prefix)
    if (any(row.get('rider_id') != evidence['actor_id'] or
            row.get('rider_device_blueprint') != evidence['blueprint_id']
            for row in item['actors']) or
            item['review'].get('electric_device_evidence_sha256') != sha(path) or
            any(item['review'].get(key) is not True for key in
                ('electric_asset_class_reviewed', 'electric_type_reviewed',
                 'electric_motor_power_reviewed'))):
        raise ValueError('Electric source rows or independent class/type/power review missing')
    receipt = item.get('delivery_receipt')
    measured = item['result']['measured_values']
    microphone = json.loads(attempt_source(attempt, 'pedestrian-microphone.json').read_text())
    item['microphone_contract'] = {
        key: microphone.get(key) for key in
        ('device', 'sample_rate_hz', 'channels', 'pcm_path')}
    playback_path = attempt_source(attempt, 'rider-signal-playback.jsonl')
    if item['review'].get('rider_signal_playback_sha256') != sha(playback_path):
        raise ValueError('Original electric rider signal playback review source differs')
    if (not isinstance(receipt, dict) or
            receipt.get('auditor_sha256') != sha(ROOT / 'electric_delivery_audit.py') or
            receipt.get('electric_source_reviewed') is not True or
            receipt.get('human_review_sha256') != sha(attempt_source(attempt, item['review_name'])) or
            receipt.get('electric_source_binding', {}).get('case_id') != config.get('case_id') or
            receipt.get('electric_source_binding', {}).get('device_class') != config.get('device_class') or
            receipt.get('electric_source_binding', {}).get('electric_evidence_sha256') != sha(path) or
            receipt.get('electric_source_binding', {}).get('blueprint_id') != evidence['blueprint_id'] or
            receipt.get('electric_source_binding', {}).get('source_hashes') != evidence['source_hashes'] or
            receipt.get('electric_source_binding', {}).get('original_footprint_overlap_frame') !=
            measured.get('first_footprint_overlap_frame') or
            receipt.get('electric_source_binding', {}).get('original_full_ahead_frame') !=
            measured.get('first_full_ahead_frame') or
            receipt.get('electric_source_binding', {}).get('observed_microphone_pulse_frame') !=
            measured.get('first_microphone_pulse_video_frame_approx') or
            receipt.get('electric_source_binding', {}).get('pedestrian_actor_id') !=
            measured.get('pedestrian_id') or
            receipt.get('electric_source_binding', {}).get('original_microphone_pcm_sha256') !=
            microphone.get('pcm_sha256') or
            receipt.get('electric_source_binding', {}).get(
                'original_rider_signal_playback', {}).get('source_sha256') !=
            sha(playback_path)):
        raise ValueError('Individual electric delivery receipt lacks original source binding')
    electric_paths = [path, playback_path, attempt_source(attempt, item['review_name'])]
    electric_paths.extend(Path(config[prefix + '_source']) for prefix in SOURCES)
    snapshot = source_snapshot(electric_paths)
    if (snapshot[str(path)] != item['review']['electric_device_evidence_sha256'] or
            snapshot[str(playback_path)] != item['review']['rider_signal_playback_sha256'] or
            snapshot[str(electric_paths[2])] != receipt['human_review_sha256'] or
            any(snapshot[str(Path(config[prefix + '_source']))] !=
                config[prefix + '_sha256'] for prefix in SOURCES)):
        raise ValueError('Original electric source changed during binding')
    item.setdefault('source_snapshot', {}).update(snapshot)
    item.setdefault('source_identity_snapshot', {}).update(
        source_identity_snapshot(electric_paths))
    return snapshot[str(path)]


def receipt_from_loaded_source(path, item):
    content = Path(path).read_bytes()
    if hashlib.sha256(content).hexdigest() != item['delivery_receipt_sha256']:
        raise ValueError('Individual electric delivery receipt changed after source validation')
    return json.loads(content)


def compare(pair, a, b):
    first, second, changed = PAIRS[pair]
    ac, bc = a['config'], b['config']
    if (ac.get('case_id'), bc.get('case_id')) != (AID + '__' + first, AID + '__' + second):
        raise ValueError('Electric comparison case IDs differ')
    if ac.get('device_class') != bc.get('device_class') or ac.get('device_class') != (
            'electric_bicycle' if pair.startswith('ebike_') else 'electric_scooter'):
        raise ValueError('Electric comparison device class differs')
    speaker_reviews = [item.get('review') for item in (a, b)]
    if (any(not isinstance(review, dict) or
            review.get('rider_speaker_placement_reviewed') is not True or
            not isinstance(review.get('rider_speaker_device_sha256'), str) or
            not re.fullmatch(r'[0-9a-f]{64}', review['rider_speaker_device_sha256'])
            for review in speaker_reviews) or
            speaker_reviews[0]['rider_speaker_device_sha256'] !=
            speaker_reviews[1]['rider_speaker_device_sha256']):
        raise ValueError('Electric comparison fixed reviewed rider speaker differs')
    microphone_a, microphone_b = a.get('microphone_contract'), b.get('microphone_contract')
    if (not isinstance(microphone_a, dict) or
            not isinstance(microphone_a.get('device'), str) or
            not microphone_a['device'] or
            microphone_a.get('sample_rate_hz') != 8000 or
            microphone_a.get('channels') != 1 or
            microphone_a.get('pcm_path') != 'pedestrian-microphone.s16le' or
            microphone_a != microphone_b):
        raise ValueError('Electric comparison fixed microphone acquisition differs')
    plan = json.loads((ROOT / 'electric-alternative-plan.json').read_text())
    planned = {row['case_id']: row for row in plan['cases']}
    for config in (ac, bc):
        row = planned.get(config['case_id'])
        if (row is None or row['device_class'] != config['device_class'] or
                config.get('target_request') != {
                    'signal_requested': row['requested_signal'],
                    'pause_requested': row['requested_yield_pause']} or
                config.get('signal_frame') != (80 if row['requested_signal'] else None) or
                config.get('pause_window_frames') != (
                    [80, 110] if row['requested_yield_pause'] else [0, 0])):
            raise ValueError('Electric comparison request differs from exact plan')
    if ac.get(changed) == bc.get(changed):
        raise ValueError('Electric comparison lacks requested contrast')
    ignored = {'case_id', 'selected_case_id', 'target_request', changed}
    if ({k: v for k, v in ac.items() if k not in ignored} !=
            {k: v for k, v in bc.items() if k not in ignored} or
            a['road_sha256'] != b['road_sha256'] or a['map'] != b['map']):
        raise ValueError('Electric comparison changed fixed source context')
    geometry = fixed_original_geometry(a, b)
    am, bm = a['result']['measured_values'], b['result']['measured_values']
    for measured in (am, bm):
        overlap = measured.get('first_footprint_overlap_frame')
        ahead = measured.get('first_full_ahead_frame')
        if (type(overlap) is not int or type(ahead) is not int or
                not 0 <= overlap < ahead < 600):
            raise ValueError('Original electric pass or overlap incomplete')
        pulse = measured.get('first_microphone_pulse_video_frame_approx')
        if pulse is not None and (type(pulse) is not int or
                                  not 0 <= pulse or pulse + 20 >= overlap):
            raise ValueError('Original electric pulse did not precede overlap')
    for item, config, measured in ((a, ac, am), (b, bc, bm)):
        pause = measured.get('first_rider_pause_frame')
        if config['target_request']['pause_requested']:
            if type(pause) is not int or not 80 <= pause < 110 or pause >= measured['first_footprint_overlap_frame']:
                raise ValueError('Original electric requested yield pause timing differs')
            verify_sustained_yield_pause(item)
        elif pause is not None:
            raise ValueError('Original electric no-yield attempt includes rider pause')
    if changed == 'signal_frame':
        if (am.get('first_microphone_pulse_video_frame_approx') is None or
                bm.get('first_microphone_pulse_video_frame_approx') is not None or
                any(m.get('first_rider_pause_frame') is None for m in (am, bm))):
            raise ValueError('Original electric audible contrast absent')
    elif (am.get('first_rider_pause_frame') is None or
          bm.get('first_rider_pause_frame') is not None or
          any(m.get('first_microphone_pulse_video_frame_approx') is None
              for m in (am, bm))):
        raise ValueError('Original electric yield contrast absent')
    verify_source_snapshot(a)
    verify_source_snapshot(b)
    return {'format': 'c230266-original-electric-comparison-audit-v1',
            'comparison_id': pair, 'case_ids': [ac['case_id'], bc['case_id']],
            'passed': True, 'requested_difference': changed,
            'source_result_sha256': [a['source_result_sha256'], b['source_result_sha256']],
            'delivery_receipt_sha256': [a['delivery_receipt_sha256'], b['delivery_receipt_sha256']],
            'electric_evidence_sha256': [a['electric_evidence_sha256'], b['electric_evidence_sha256']],
            'reviewed_rider_speaker_device_sha256': speaker_reviews[0]['rider_speaker_device_sha256'],
            'original_fixed_geometry_max_difference_m': geometry,
            'start_tolerance_m': START_TOLERANCE_M,
            'shared_path_tolerance_m': SHARED_PATH_TOLERANCE_M,
            'legal_verdict_claimed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pair', choices=tuple(PAIRS), required=True)
    for name in ('attempt-a', 'attempt-b', 'review-a', 'review-b', 'receipt-a', 'receipt-b', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    first, second, _ = PAIRS[args.pair]
    a = load(args.attempt_a, args.review_a, args.receipt_a, AID + '__' + first,
             electric=True)
    b = load(args.attempt_b, args.review_b, args.receipt_b, AID + '__' + second,
             electric=True)
    a['delivery_receipt'] = receipt_from_loaded_source(args.receipt_a, a)
    b['delivery_receipt'] = receipt_from_loaded_source(args.receipt_b, b)
    a['review_name'] = args.review_a
    b['review_name'] = args.review_b
    a['electric_evidence_sha256'] = bind_electric(args.attempt_a, a)
    b['electric_evidence_sha256'] = bind_electric(args.attempt_b, b)
    proof = compare(args.pair, a, b)
    Path(args.output).write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(proof))


if __name__ == '__main__':
    main()
