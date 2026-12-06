"""Original comparison receipts must still name the current camera bytes."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from original_comparison_audit import ROOT, sha, verify_delivery_receipt_sources


VIEWS = ('overview', 'approach', 'reference_corner', 'driver_reference')


class OriginalComparisonReceiptSourceTests(unittest.TestCase):
    def test_delivery_receipt_binds_current_cameras_video_trace_and_auditor(self):
        scratch = ROOT.parents[1] / '.runtime-work'
        with tempfile.TemporaryDirectory(dir=scratch, prefix='c230266-pair-receipt-') as directory:
            attempt = Path(directory)
            for name in (*VIEWS, 'raw', 'trace'):
                (attempt / (name + ('.jsonl' if name == 'trace' else '.mkv'))).write_bytes(
                    name.encode())
            camera_rows = [{'camera': name, 'rgb_sha256': str(i)}
                           for i in range(2) for name in VIEWS]
            (attempt / 'camera-frames.jsonl').write_text(
                ''.join(json.dumps(row) + '\n' for row in camera_rows))
            (attempt / 'video_frames.jsonl').write_text('{"video_frame":0}\n')
            case = ROOT.name + '__probe_a'
            receipt_path = attempt / 'delivery-audit.json'
            decode_path = attempt / 'source-decode-probe_a.json'
            decode = {'format': 'source-decode', 'passed': True,
                      'auditor_sha256': sha(ROOT.parents[1] / 'runtime/scenario_pipeline/worker_exchange/media.py'),
                      'video_sha256': sha(attempt / 'raw.mkv'),
                      'mapping_sha256': sha(attempt / 'video_frames.jsonl'),
                      'frames': 600, 'checks': {'frame_count': 'all-decoded-frames'}}
            decode_path.write_text(json.dumps(decode) + '\n')
            receipt = {
                'auditor_sha256': sha(ROOT / 'delivery_audit.py'),
                'frames': 600,
                'source_decode_receipt_sha256': sha(decode_path),
                'source_decode_auditor_sha256': decode['auditor_sha256'],
                'camera_source_decodes': {name: {
                    'frames': 600, 'sha256': sha(attempt / (name + '.mkv')),
                    'frame_map_sha256': hashlib.sha256(json.dumps(
                        [str(i) for i in range(2)], separators=(',', ':')).encode()).hexdigest()}
                    for name in VIEWS},
                'video_sha256': sha(attempt / 'raw.mkv'),
                'trace_sha256': sha(attempt / 'trace.jsonl')}
            def verify(value, electric=False):
                return verify_delivery_receipt_sources(attempt, value, receipt_path, case,
                                                       electric=electric)
            self.assertEqual(set(verify(receipt)), set(VIEWS))
            electric_receipt = {**receipt,
                'auditor_sha256': sha(ROOT / 'electric_delivery_audit.py'),
                'base_auditor_sha256': sha(ROOT / 'delivery_audit.py')}
            self.assertEqual(set(verify(electric_receipt, electric=True)), set(VIEWS))
            with self.assertRaisesRegex(ValueError, 'implementation differs'):
                verify(electric_receipt)
            with self.assertRaisesRegex(ValueError, 'implementation differs'):
                verify(receipt, electric=True)
            with self.assertRaisesRegex(ValueError, 'implementation differs'):
                verify({**electric_receipt, 'base_auditor_sha256': '0' * 64}, electric=True)
            (attempt / 'approach.mkv').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'camera source changed'):
                verify(receipt)
            receipt['camera_source_decodes']['approach']['sha256'] = sha(attempt / 'approach.mkv')
            camera_rows[-1]['rgb_sha256'] = 'changed'
            (attempt / 'camera-frames.jsonl').write_text(
                ''.join(json.dumps(row) + '\n' for row in camera_rows))
            with self.assertRaisesRegex(ValueError, 'camera source changed'):
                verify(receipt)
            camera_rows[-1]['rgb_sha256'] = '1'
            (attempt / 'camera-frames.jsonl').write_text(
                ''.join(json.dumps(row) + '\n' for row in camera_rows))
            with self.assertRaisesRegex(ValueError, 'implementation differs'):
                verify({**receipt, 'auditor_sha256': '0' * 64})
            with self.assertRaisesRegex(ValueError, 'camera receipts incomplete'):
                verify({**receipt, 'camera_source_decodes': {}})
            (attempt / 'raw.mkv').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'Individual delivery source changed'):
                verify(receipt)
            (attempt / 'raw.mkv').write_bytes(b'raw')
            with self.assertRaisesRegex(ValueError, 'full-decode receipt missing or changed'):
                verify({**receipt, 'video_sha256': sha(attempt / 'raw.mkv'),
                        'source_decode_receipt_sha256': '0' * 64})
            decode['mapping_sha256'] = '0' * 64
            decode_path.write_text(json.dumps(decode) + '\n')
            with self.assertRaisesRegex(ValueError, 'full-decode proof differs'):
                verify({**receipt, 'source_decode_receipt_sha256': sha(decode_path)})
