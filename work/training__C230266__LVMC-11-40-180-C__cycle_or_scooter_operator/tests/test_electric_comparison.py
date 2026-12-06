"""Synthetic comparisons exercise pending electric source guards only."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE))
from electric_original_comparison_audit import (
    AID, PAIRS, bind_electric, compare, receipt_from_loaded_source)
from original_comparison_audit import source_snapshot, verify_source_snapshot


class ElectricComparisonChecks(unittest.TestCase):
    def test_receipt_second_read_matches_loaded_source(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            path = Path(folder) / 'delivery-receipt.json'
            content = b'{"passed":true}'
            path.write_bytes(content)
            item = {'delivery_receipt_sha256': hashlib.sha256(content).hexdigest()}
            self.assertEqual(receipt_from_loaded_source(path, item), {'passed': True})
            path.write_bytes(b'{"passed":false}')
            with self.assertRaisesRegex(ValueError, 'changed after source validation'):
                receipt_from_loaded_source(path, item)

    def test_all_pairs_and_fixed_context_rejections(self):
        for pair, (first, second, changed) in PAIRS.items():
            with self.subTest(pair=pair):
                device = 'electric_bicycle' if pair.startswith('ebike_') else 'electric_scooter'
                base = {'device_class': device, 'source_bound_blueprint_id': 'vehicle.custom.' + device,
                        'signal_frame': 80, 'pause_window_frames': [80, 110],
                        'target_request': {'signal_requested': True, 'pause_requested': True},
                        'duration_s': 30, 'rate_hz': 20}
                ca = dict(base, case_id=AID + '__' + first)
                cb = dict(base, case_id=AID + '__' + second)
                if changed == 'signal_frame':
                    cb['signal_frame'] = None
                    cb['target_request'] = {'signal_requested': False, 'pause_requested': True}
                else:
                    cb['pause_window_frames'] = [0, 0]
                    cb['target_request'] = {'signal_requested': True, 'pause_requested': False}
                ma = {'first_footprint_overlap_frame': 350,
                      'first_full_ahead_frame': 400, 'first_rider_pause_frame': 80,
                      'first_microphone_pulse_video_frame_approx': 80}
                mb = dict(ma)
                if changed == 'signal_frame':
                    mb['first_microphone_pulse_video_frame_approx'] = None
                else:
                    mb['first_rider_pause_frame'] = None
                def item(config, measured):
                    pause_requested = config['target_request']['pause_requested']
                    def rider_x(frame):
                        return float(frame if not pause_requested or frame < 80 else
                                     80 if frame < 85 else frame - 4)
                    return {'config': config, 'result': {'measured_values': measured},
                            'review': {'rider_speaker_placement_reviewed': True,
                                       'rider_speaker_device_sha256': '1' * 64},
                            'microphone_contract': {'device': 'hw:cpu-test',
                                'sample_rate_hz': 8000, 'channels': 1,
                                'pcm_path': 'pedestrian-microphone.s16le'},
                            'road_sha256': 'road', 'map': {'lane_id': -2},
                            'actors': [{'video_frame': frame,
                                        'rider_xyz_m': [rider_x(frame), 0.0, 0.0],
                                        'rider_velocity_xyz_mps': [0.0, 0.0, 0.0] if
                                        pause_requested and 80 <= frame < 85 else [1.0, 0.0, 0.0],
                                        'pedestrian_velocity_xyz_mps': [0.0, 0.0, 0.0],
                                        'pedestrian_xyz_m': [100.0, 0.0, 0.0],
                                        'rider_yaw_deg': 0.0, 'pedestrian_yaw_deg': 0.0,
                                        'rider_bbox_extent_xyz_m': [1.0, 0.4, 0.8],
                                        'pedestrian_bbox_extent_xyz_m': [0.3, 0.3, 0.9]}
                                       for frame in range(600)],
                            'source_result_sha256': 'result',
                            'delivery_receipt_sha256': 'receipt',
                            'electric_evidence_sha256': 'electric'}
                a, b = item(ca, ma), item(cb, mb)
                self.assertTrue(compare(pair, a, b)['passed'])
                with self.assertRaisesRegex(ValueError, 'fixed reviewed rider speaker'):
                    compare(pair, a, {**b, 'review': {
                        **b['review'], 'rider_speaker_device_sha256': '2' * 64}})
                with self.assertRaisesRegex(ValueError, 'fixed reviewed rider speaker'):
                    compare(pair, a, {**b, 'review': {
                        **b['review'], 'rider_speaker_placement_reviewed': False}})
                late = {**ma, 'first_microphone_pulse_video_frame_approx': 340}
                with self.assertRaisesRegex(ValueError, 'pulse did not precede overlap'):
                    compare(pair, {**a, 'result': {'measured_values': late}}, b)
                missing_overlap = {**ma, 'first_footprint_overlap_frame': None}
                with self.assertRaisesRegex(ValueError, 'pass or overlap incomplete'):
                    compare(pair, {**a, 'result': {'measured_values': missing_overlap}}, b)
                late_pause = {**ma, 'first_rider_pause_frame': 350}
                with self.assertRaisesRegex(ValueError, 'requested yield pause timing differs'):
                    compare(pair, {**a, 'result': {'measured_values': late_pause}}, b)
                changed_rows = [dict(row) for row in a['actors']]
                changed_rows[82] = {**changed_rows[82],
                                    'rider_velocity_xyz_mps': [0.1, 0.0, 0.0]}
                with self.assertRaisesRegex(ValueError, 'lacks sustained source evidence'):
                    compare(pair, {**a, 'actors': changed_rows}, b)
                with self.assertRaisesRegex(ValueError, 'fixed source context'):
                    compare(pair, a, {**b, 'road_sha256': 'different'})
                with self.assertRaisesRegex(ValueError, 'fixed microphone acquisition'):
                    compare(pair, a, {**b, 'microphone_contract': {
                        **b['microphone_contract'], 'device': 'hw:different'}})
                with self.assertRaisesRegex(ValueError, 'fixed source context'):
                    compare(pair, a, {**b, 'config': {**cb, 'source_bound_blueprint_id': 'vehicle.other'}})
                with self.assertRaisesRegex(ValueError, 'exact plan'):
                    compare(pair, a, {**b, 'config': {**cb, changed: ca[changed]}})
                with self.assertRaisesRegex(ValueError, 'exact plan'):
                    compare(pair, a, {**b, 'config': {**cb, 'target_request': ca['target_request']}})
                self.assertIn('original_fixed_geometry_max_difference_m', compare(pair, a, b))
                for frame, key, error in (
                        (40, 'rider_velocity_xyz_mps', 'shared rider approach velocity'),
                        (100, 'pedestrian_velocity_xyz_mps', 'pedestrian velocity')):
                    changed_rows = [dict(row) for row in b['actors']]
                    changed_rows[frame][key] = [2.0, 0.0, 0.0]
                    with self.subTest(pair=pair, velocity=key), self.assertRaisesRegex(ValueError, error):
                        compare(pair, a, {**b, 'actors': changed_rows})
                for frame, key, error in ((0, 'rider_xyz_m', 'start geometry'),
                                          (0, 'pedestrian_xyz_m', 'start geometry'),
                                          (300, 'pedestrian_xyz_m', 'pedestrian path'),
                                          (40, 'rider_xyz_m', 'shared rider approach')):
                    with self.subTest(pair=pair, frame=frame, key=key):
                        changed_rows = [dict(row) for row in b['actors']]
                        changed_rows[frame][key] = [500.0, 0.0, 0.0]
                        with self.assertRaisesRegex(ValueError, error):
                            compare(pair, a, {**b, 'actors': changed_rows})
                changed_rows = [dict(row) for row in b['actors']]
                changed_rows[300]['rider_xyz_m'] = [900.0, 0.0, 0.0]
                self.assertTrue(compare(pair, a, {**b, 'actors': changed_rows})['passed'])
                changed_rows = [dict(row) for row in b['actors']]
                changed_rows[100]['pedestrian_xyz_m'] = [float('nan'), 0.0, 0.0]
                with self.assertRaisesRegex(ValueError, 'coordinates invalid'):
                    compare(pair, a, {**b, 'actors': changed_rows})
                for frame, key, value, error in (
                        (100, 'pedestrian_yaw_deg', 25.0, 'actor heading'),
                        (20, 'rider_yaw_deg', 25.0, 'actor heading'),
                        (100, 'pedestrian_bbox_extent_xyz_m', [0.6, 0.3, 0.9], 'actor footprint'),
                        (20, 'rider_bbox_extent_xyz_m', [1.3, 0.4, 0.8], 'actor footprint'),
                        (100, 'pedestrian_bbox_center_xyz_m', [0.2, 0.0, 0.0], 'footprint center'),
                        (20, 'rider_bbox_center_xyz_m', [0.2, 0.0, 0.0], 'footprint center')):
                    changed_rows = [dict(row) for row in b['actors']]
                    changed_rows[frame][key] = value
                    with self.subTest(pair=pair, source=key), self.assertRaisesRegex(ValueError, error):
                        compare(pair, a, {**b, 'actors': changed_rows})
                wrapped = [dict(row) for row in b['actors']]
                wrapped[20]['rider_yaw_deg'] = 359.0
                self.assertTrue(compare(pair, a, {**b, 'actors': wrapped})['passed'])
                with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
                    saved_source = Path(folder) / 'electric-source.json'
                    saved_source.write_text('{"source":"original"}\n')
                    a['source_snapshot'] = source_snapshot((saved_source,))
                    b['source_snapshot'] = source_snapshot((saved_source,))
                    self.assertTrue(compare(pair, a, b)['passed'])
                    saved_source.write_text('{"source":"changed"}\n')
                    with self.assertRaisesRegex(ValueError, 'saved source changed during audit'):
                        compare(pair, a, b)

    def test_electric_binding_rejects_stale_actor_and_source(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            attempt = Path(folder)
            asset = attempt / 'asset.uasset'
            asset.write_bytes(b'synthetic only')
            digest = hashlib.sha256(asset.read_bytes()).hexdigest()
            config = {'case_id': PACKAGE.name + '__ebike_signal_yield',
                      'device_class': 'electric_bicycle',
                      'source_bound_blueprint_id': 'vehicle.custom.ebike'}
            for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
                config[prefix + '_source'] = str(asset)
                config[prefix + '_sha256'] = digest
            evidence = {'source_kind': 'original_native_electric_device_binding',
                        'device_class_requested': 'electric_bicycle',
                        'blueprint_id': 'vehicle.custom.ebike', 'actor_id': 7,
                        'source_hashes': {prefix: digest for prefix in
                                          ('native_asset', 'legal_class', 'device_type', 'motor_power')}}
            path = attempt / 'electric-device-evidence.json'
            path.write_text(json.dumps(evidence))
            review = {'electric_asset_class_reviewed': True,
                      'electric_type_reviewed': True,
                      'electric_motor_power_reviewed': True,
                      'electric_device_evidence_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
            playback_path = attempt / 'rider-signal-playback.jsonl'
            playback_path.write_text('{"source_kind":"synthetic_cpu_playback"}\n')
            playback_sha = hashlib.sha256(playback_path.read_bytes()).hexdigest()
            review['rider_signal_playback_sha256'] = playback_sha
            review_path = attempt / 'review.json'
            review_path.write_text(json.dumps(review))
            microphone = {'pedestrian_id': 9, 'pcm_sha256': 'e' * 64,
                          'device': 'hw:cpu-test', 'sample_rate_hz': 8000,
                          'channels': 1, 'pcm_path': 'pedestrian-microphone.s16le'}
            (attempt / 'pedestrian-microphone.json').write_text(json.dumps(microphone))
            receipt = {'auditor_sha256': hashlib.sha256(
                           (PACKAGE / 'electric_delivery_audit.py').read_bytes()).hexdigest(),
                       'electric_source_reviewed': True,
                       'human_review_sha256': hashlib.sha256(review_path.read_bytes()).hexdigest(),
                       'electric_source_binding': {
                           'case_id': config['case_id'],
                           'device_class': config['device_class'],
                           'electric_evidence_sha256': review['electric_device_evidence_sha256'],
                           'blueprint_id': 'vehicle.custom.ebike',
                           'source_hashes': dict(evidence['source_hashes']),
                           'original_footprint_overlap_frame': 350,
                           'original_full_ahead_frame': 400,
                           'observed_microphone_pulse_frame': 80,
                           'pedestrian_actor_id': 9,
                           'original_microphone_pcm_sha256': 'e' * 64,
                           'original_rider_signal_playback': {
                               'source_sha256': playback_sha}}}
            measured = {'rider_id': 7, 'pedestrian_id': 9,
                        'first_footprint_overlap_frame': 350,
                        'first_full_ahead_frame': 400,
                        'first_microphone_pulse_video_frame_approx': 80}
            item = {'config': config, 'result': {'measured_values': measured},
                    'actors': [{'rider_id': 7, 'rider_device_blueprint': 'vehicle.custom.ebike'}],
                    'review': review, 'review_name': 'review.json',
                    'delivery_receipt': receipt}
            self.assertEqual(bind_electric(attempt, item), item['review']['electric_device_evidence_sha256'])
            self.assertEqual(set(item['source_snapshot']),
                             {str(asset), str(path), str(playback_path), str(review_path)})
            verify_source_snapshot(item)
            asset.write_bytes(b'changed synthetic asset')
            with self.assertRaisesRegex(ValueError, 'saved source changed during audit'):
                verify_source_snapshot(item)
            asset.write_bytes(b'synthetic only')
            def changed_during_binding(paths):
                asset.write_bytes(b'changed during binding')
                return source_snapshot(paths)
            with patch('original_comparison_audit.source_snapshot',
                       side_effect=changed_during_binding), self.assertRaisesRegex(
                           ValueError, 'source changed during binding'):
                bind_electric(attempt, {**item, 'source_snapshot': {}})
            asset.write_bytes(b'synthetic only')
            def replace_during_binding(paths):
                hashes = source_snapshot(paths)
                replacement = Path(other_folder) / 'same-byte-replacement.txt'
                replacement.write_bytes(asset.read_bytes())
                replacement.replace(asset)
                return hashes
            with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as other_folder:
                with patch('original_comparison_audit.source_snapshot',
                           side_effect=replace_during_binding), self.assertRaisesRegex(
                               ValueError, 'source changed during binding'):
                    bind_electric(attempt, {**item, 'source_snapshot': {}})
            no_signal = {**measured, 'first_microphone_pulse_video_frame_approx': None}
            no_signal_receipt = {**receipt, 'electric_source_binding': {
                **receipt['electric_source_binding'], 'observed_microphone_pulse_frame': None}}
            self.assertEqual(bind_electric(attempt, {**item,
                'result': {'measured_values': no_signal},
                'delivery_receipt': no_signal_receipt}),
                item['review']['electric_device_evidence_sha256'])
            with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as other_folder:
                for name in ('electric-device-evidence.json', 'pedestrian-microphone.json',
                             'rider-signal-playback.jsonl', 'review.json'):
                    with self.subTest(borrowed_source=name):
                        local = attempt / name
                        original = local.read_bytes()
                        borrowed = Path(other_folder) / name
                        borrowed.write_bytes(original)
                        local.unlink()
                        local.symlink_to(borrowed)
                        try:
                            with self.assertRaisesRegex(ValueError, 'saved source link differs'):
                                bind_electric(attempt, item)
                        finally:
                            local.unlink()
                            local.write_bytes(original)
            local_copy = attempt / 'alternate-playback.jsonl'
            local_copy.write_bytes(playback_path.read_bytes())
            playback_original = playback_path.read_bytes()
            playback_path.unlink()
            playback_path.symlink_to(local_copy.name)
            try:
                with self.assertRaisesRegex(ValueError, 'saved source link differs'):
                    bind_electric(attempt, item)
            finally:
                playback_path.unlink()
                playback_path.write_bytes(playback_original)
            with self.assertRaisesRegex(ValueError, 'source rows'):
                bind_electric(attempt, {**item, 'actors': [{'rider_id': 8,
                    'rider_device_blueprint': 'vehicle.custom.ebike'}]})
            with self.assertRaisesRegex(ValueError, 'source differs'):
                bind_electric(attempt, {**item, 'config': {**config, 'motor_power_sha256': '0' * 64}})
            with self.assertRaisesRegex(ValueError, 'independent class/type/power review'):
                bind_electric(attempt, {**item, 'review': {**item['review'],
                    'electric_asset_class_reviewed': False}})
            with self.assertRaisesRegex(ValueError, 'delivery receipt'):
                bind_electric(attempt, {**item, 'delivery_receipt': {
                    **receipt, 'electric_source_binding': {
                        **receipt['electric_source_binding'], 'blueprint_id': 'vehicle.changed'}}})
            with self.assertRaisesRegex(ValueError, 'delivery receipt'):
                bind_electric(attempt, {**item, 'delivery_receipt': {
                    **receipt, 'human_review_sha256': '0' * 64}})
            with self.assertRaisesRegex(ValueError, 'delivery receipt'):
                bind_electric(attempt, {**item, 'delivery_receipt': {
                    **receipt, 'electric_source_binding': {
                        **receipt['electric_source_binding'],
                        'original_rider_signal_playback': {'source_sha256': '0' * 64}}}})
            playback_path.write_text('{"source_kind":"changed_cpu_playback"}\n')
            with self.assertRaisesRegex(ValueError, 'playback review source differs'):
                bind_electric(attempt, item)
            playback_path.write_text('{"source_kind":"synthetic_cpu_playback"}\n')
            for key in ('case_id', 'device_class',
                        'original_footprint_overlap_frame', 'original_full_ahead_frame',
                        'observed_microphone_pulse_frame', 'pedestrian_actor_id',
                        'original_microphone_pcm_sha256'):
                with self.subTest(receipt_field=key):
                    changed = {**receipt['electric_source_binding'], key: (
                        'f' * 64 if key == 'original_microphone_pcm_sha256' else
                        'wrong_case' if key == 'case_id' else
                        'electric_scooter' if key == 'device_class' else 500)}
                    with self.assertRaisesRegex(ValueError, 'delivery receipt'):
                        bind_electric(attempt, {**item, 'delivery_receipt': {
                            **receipt, 'electric_source_binding': changed}})


if __name__ == '__main__':
    unittest.main()
