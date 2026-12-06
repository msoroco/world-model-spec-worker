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
            receipt = {
                'auditor_sha256': sha(ROOT / 'delivery_audit.py'),
                'camera_source_decodes': {name: {
                    'frames': 600, 'sha256': sha(attempt / (name + '.mkv')),
                    'frame_map_sha256': hashlib.sha256(json.dumps(
                        [str(i) for i in range(2)], separators=(',', ':')).encode()).hexdigest()}
                    for name in VIEWS},
                'video_sha256': sha(attempt / 'raw.mkv'),
                'trace_sha256': sha(attempt / 'trace.jsonl')}
            self.assertEqual(set(verify_delivery_receipt_sources(attempt, receipt)), set(VIEWS))
            electric_receipt = {**receipt,
                'auditor_sha256': sha(ROOT / 'electric_delivery_audit.py'),
                'base_auditor_sha256': sha(ROOT / 'delivery_audit.py')}
            self.assertEqual(set(verify_delivery_receipt_sources(
                attempt, electric_receipt, electric=True)), set(VIEWS))
            with self.assertRaisesRegex(ValueError, 'implementation differs'):
                verify_delivery_receipt_sources(attempt, electric_receipt)
            with self.assertRaisesRegex(ValueError, 'implementation differs'):
                verify_delivery_receipt_sources(attempt, receipt, electric=True)
            with self.assertRaisesRegex(ValueError, 'implementation differs'):
                verify_delivery_receipt_sources(attempt, {
                    **electric_receipt, 'base_auditor_sha256': '0' * 64}, electric=True)
            (attempt / 'approach.mkv').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'camera source changed'):
                verify_delivery_receipt_sources(attempt, receipt)
            receipt['camera_source_decodes']['approach']['sha256'] = sha(attempt / 'approach.mkv')
            camera_rows[-1]['rgb_sha256'] = 'changed'
            (attempt / 'camera-frames.jsonl').write_text(
                ''.join(json.dumps(row) + '\n' for row in camera_rows))
            with self.assertRaisesRegex(ValueError, 'camera source changed'):
                verify_delivery_receipt_sources(attempt, receipt)
            camera_rows[-1]['rgb_sha256'] = '1'
            (attempt / 'camera-frames.jsonl').write_text(
                ''.join(json.dumps(row) + '\n' for row in camera_rows))
            with self.assertRaisesRegex(ValueError, 'implementation differs'):
                verify_delivery_receipt_sources(attempt, {**receipt, 'auditor_sha256': '0' * 64})
            with self.assertRaisesRegex(ValueError, 'camera receipts incomplete'):
                verify_delivery_receipt_sources(attempt, {**receipt, 'camera_source_decodes': {}})
            (attempt / 'raw.mkv').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'Individual delivery source changed'):
                verify_delivery_receipt_sources(attempt, receipt)
