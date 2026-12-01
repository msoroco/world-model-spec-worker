"""Independent original-attempt comparisons for pending electric alternatives.

This tool cannot confer source class review or delivery readiness. It runs only
after each original attempt has a source-bound individual delivery receipt.
"""
import argparse
import json
from pathlib import Path

from original_comparison_audit import load, sha

ROOT = Path(__file__).resolve().parent
AID = ROOT.name
PAIRS = {
    'ebike_audible_signal': ('ebike_signal_yield', 'ebike_no_signal', 'signal_frame'),
    'ebike_pedestrian_yield': ('ebike_signal_yield', 'ebike_no_yield', 'pause_window_frames'),
    'escooter_audible_signal': ('escooter_signal_yield', 'escooter_no_signal', 'signal_frame'),
    'escooter_pedestrian_yield': ('escooter_signal_yield', 'escooter_no_yield', 'pause_window_frames'),
}
SOURCES = ('native_asset', 'legal_class', 'device_type', 'motor_power')


def bind_electric(attempt, item):
    path = Path(attempt).resolve() / 'electric-device-evidence.json'
    if not path.is_file():
        raise ValueError('Missing original electric device binding')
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
            item['review'].get('electric_asset_class_reviewed') is not True):
        raise ValueError('Electric source rows or independent class review missing')
    return sha(path)


def compare(pair, a, b):
    first, second, changed = PAIRS[pair]
    ac, bc = a['config'], b['config']
    if (ac.get('case_id'), bc.get('case_id')) != (AID + '__' + first, AID + '__' + second):
        raise ValueError('Electric comparison case IDs differ')
    if ac.get('device_class') != bc.get('device_class') or ac.get('device_class') != (
            'electric_bicycle' if pair.startswith('ebike_') else 'electric_scooter'):
        raise ValueError('Electric comparison device class differs')
    if ac.get(changed) == bc.get(changed):
        raise ValueError('Electric comparison lacks requested contrast')
    ignored = {'case_id', 'selected_case_id', 'target_request', changed}
    if ({k: v for k, v in ac.items() if k not in ignored} !=
            {k: v for k, v in bc.items() if k not in ignored} or
            a['road_sha256'] != b['road_sha256'] or a['map'] != b['map']):
        raise ValueError('Electric comparison changed fixed source context')
    am, bm = a['result']['measured_values'], b['result']['measured_values']
    if any(m.get('first_full_ahead_frame') is None for m in (am, bm)):
        raise ValueError('Original electric pass incomplete')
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
    return {'format': 'c230266-original-electric-comparison-audit-v1',
            'comparison_id': pair, 'case_ids': [ac['case_id'], bc['case_id']],
            'passed': True, 'requested_difference': changed,
            'source_result_sha256': [a['source_result_sha256'], b['source_result_sha256']],
            'delivery_receipt_sha256': [a['delivery_receipt_sha256'], b['delivery_receipt_sha256']],
            'electric_evidence_sha256': [a['electric_evidence_sha256'], b['electric_evidence_sha256']],
            'legal_verdict_claimed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pair', choices=tuple(PAIRS), required=True)
    for name in ('attempt-a', 'attempt-b', 'review-a', 'review-b', 'receipt-a', 'receipt-b', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    first, second, _ = PAIRS[args.pair]
    a = load(args.attempt_a, args.review_a, args.receipt_a, AID + '__' + first)
    b = load(args.attempt_b, args.review_b, args.receipt_b, AID + '__' + second)
    a['electric_evidence_sha256'] = bind_electric(args.attempt_a, a)
    b['electric_evidence_sha256'] = bind_electric(args.attempt_b, b)
    proof = compare(args.pair, a, b)
    Path(args.output).write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(proof))


if __name__ == '__main__':
    main()
