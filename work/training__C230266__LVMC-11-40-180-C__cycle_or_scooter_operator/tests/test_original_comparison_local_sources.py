"""Reject comparison inputs that escape the original attempt directory."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from original_comparison_audit import ROOT, load, sha


class OriginalComparisonLocalSourcesTests(unittest.TestCase):
    def test_result_actor_and_microphone_sources_stay_inside_attempt(self):
        with tempfile.TemporaryDirectory(dir=ROOT.parents[1] / '.runtime-work',
                                         prefix='c230266-local-sources-') as directory:
            scratch = Path(directory)
            attempt = scratch / 'attempt'
            attempt.mkdir()
            outside = scratch / 'external.pcm'
            outside.write_bytes(b'outside')
            receipt_path = scratch / 'receipt.json'
            case = ROOT.name + '__probe_a'
            result_path = attempt / 'result.json'
            result_path.symlink_to(outside)
            with self.assertRaisesRegex(ValueError, 'saved source link differs'):
                load(attempt, 'review.json', receipt_path, case)
            result_path.unlink()
            result_path.write_text(json.dumps({'case_id': case}) + '\n')
            receipt_path.write_text(json.dumps({
                'format': 'worker-delivery-audit', 'passed': True,
                'case_id': case, 'source_result_sha256': sha(result_path)}) + '\n')
            files = ('sidewalk-actors.jsonl', 'camera-frames.jsonl',
                     'video_frames.jsonl', 'pedestrian-microphone.json',
                     'pedestrian-microphone-frames.jsonl',
                     'sidewalk-map-readback.json', 'road.xodr')
            for name in files:
                (attempt / name).write_text('{}\n')
            actor_path = attempt / 'sidewalk-actors.jsonl'
            actor_path.unlink()
            actor_path.symlink_to(outside)
            with patch('original_comparison_audit.check_result'), patch(
                    'original_comparison_audit.verify_delivery_receipt_sources',
                    return_value={}):
                with self.assertRaisesRegex(ValueError, 'saved source link differs'):
                    load(attempt, 'review.json', receipt_path, case)
            actor_path.unlink()
            actor_path.write_text('{}\n')
            (attempt / 'pedestrian-microphone.json').write_text(json.dumps({
                'pcm_path': '../external.pcm', 'pcm_sha256': sha(outside)}) + '\n')
            with patch('original_comparison_audit.check_result'), patch(
                    'original_comparison_audit.verify_delivery_receipt_sources',
                    return_value={}):
                with self.assertRaisesRegex(ValueError, 'Missing original source'):
                    load(attempt, 'review.json', receipt_path, case)
