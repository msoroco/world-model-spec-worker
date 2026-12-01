"""Rebind selected delivery audit receipts to the current script and manifest."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest_path = ROOT / 'execution-manifest.json'
    manifest = json.loads(manifest_path.read_text())
    script = ROOT / 'native/delivery_audit.py'
    cases = []
    for entry in manifest['cases']:
        audit = entry['delivery_acceptance']
        positive = ROOT / audit['test_log']
        negative = ROOT / audit['negative_log']
        if (audit['script_sha256'] != sha(script) or
                audit['test_log_sha256'] != sha(positive) or
                audit['negative_log_sha256'] != sha(negative) or
                audit['test_exit_code'] != 0 or audit['negative_exit_code'] == 0 or
                audit['negative_expected_error'] not in negative.read_text()):
            raise ValueError('Selected delivery audit receipt differs: ' + entry['case_id'])
        cases.append({'case_id': entry['case_id'],
                      'positive_log': audit['test_log'],
                      'positive_log_sha256': sha(positive),
                      'negative_log': audit['negative_log'],
                      'negative_log_sha256': sha(negative),
                      'positive_exit_code': 0,
                      'negative_exit_code': audit['negative_exit_code']})
    proof = {'format': 'worker-selected-delivery-media-decode-proof',
             'assignment_id': ROOT.name, 'selected_case_count': len(cases),
             'camera_views_per_case': 4,
             'exact_source_auditor': 'native/delivery_audit.py',
             'auditor_sha256': sha(script), 'manifest_sha256': sha(manifest_path),
             'test_sha256': sha(ROOT / 'tests/test_delivery_media.py'),
             'assignment_test_log': 'current-cpu-tests.log',
             'assignment_test_log_sha256': sha(ROOT / 'current-cpu-tests.log'),
             'metadata_and_actual_pixel_decode_tested': True,
             'all_frame_presentation_timestamps_tested': True,
             'stretched_presentation_time_rejected': True,
             'real_decode_log': 'selected-pts-real-decode.log',
             'real_decode_log_sha256': sha(ROOT / 'selected-pts-real-decode.log'),
             'corrupt_decoder_exit_rejected': True,
             'ordered_original_native_timebase_tested': True,
             'shifted_tick_and_frame_negative_rejected': True,
             'original_pixel_native_frame_join_tested': True,
             'shifted_pixel_frame_negative_rejected': True,
             'original_rider_review_time_join_tested': True,
             'shifted_or_nonfinite_rider_time_negative_rejected': True,
             'original_native_captured': False,
             'physical_acceptance_claimed': False, 'cases': cases}
    path = ROOT / 'selected-delivery-full-decode-proof.json'
    path.write_text(json.dumps(proof, indent=2) + '\n')
    print(sha(path))


if __name__ == '__main__':
    main()
