"""Source-shaped delivery snapshot tests; no Native recording is claimed."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE))
import electric_delivery_audit as electric_audit


class ElectricDeliverySnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work')
        self.addCleanup(self.temp.cleanup)
        self.attempt = Path(self.temp.name) / 'attempt'
        self.attempt.mkdir()
        self.assets = Path(self.temp.name) / 'assets'
        self.assets.mkdir()
        for name in ('result.json', 'electric-device-evidence.json',
                     'rider-signal-playback.jsonl', 'sidewalk-actors.jsonl',
                     'pedestrian-microphone.json', 'pedestrian-microphone-frames.jsonl',
                     'independent-sidewalk-review.json'):
            (self.attempt / name).write_text('{}\n')
        (self.attempt / 'pedestrian-microphone.s16le').write_bytes(b'\x00\x00')
        (self.attempt / 'pedestrian-microphone.json').write_text(
            json.dumps({'pcm_path': 'pedestrian-microphone.s16le'}) + '\n')
        inventory = {'assets': []}
        review = {'classes': []}
        for kind in ('electric_bicycle', 'electric_scooter'):
            asset = {}
            for prefix in (*electric_audit.SOURCES, 'rider_mount'):
                path = self.assets / (kind + '-' + prefix + '.txt')
                path.write_text('Synthetic ' + kind + ' ' + prefix + '.\n')
                asset[prefix + '_source'] = str(path)
            inventory['assets'].append(asset)
            registration = self.assets / (kind + '-registration.json')
            registration.write_text('{}\n')
            review['classes'].append({'native_blueprint_registration':
                                      {'source': str(registration)}})
        self.inventory_path = self.assets / 'inventory.json'
        self.review_path = self.assets / 'review.json'
        self.inventory_path.write_text(json.dumps(inventory) + '\n')
        self.review_path.write_text(json.dumps(review) + '\n')
        selected = {prefix + '_source': inventory['assets'][0][prefix + '_source']
                    for prefix in electric_audit.SOURCES}
        (self.attempt / 'config.json').write_text(json.dumps({
            'electric_source_inventory_path': str(self.inventory_path),
            'electric_source_review_path': str(self.review_path),
            **selected}) + '\n')
        self.case = PACKAGE.name + '__probe_a_electric_bicycle'
        self.output = Path(self.temp.name) / 'electric-receipt.json'
        self.args = SimpleNamespace(attempt=str(self.attempt), case=self.case,
                                    review='independent-sidewalk-review.json',
                                    output=str(self.output))

    def test_snapshot_detects_reviewed_source_and_registration_changes(self):
        snapshot = electric_audit.snapshot_electric_sources(self.attempt, self.args.review)
        electric_audit.verify_electric_source_snapshot(snapshot)
        asset = self.assets / 'electric_bicycle-rider_mount.txt'
        asset.write_text('Changed mount source.\n')
        with self.assertRaisesRegex(ValueError, 'source changed during delivery audit'):
            electric_audit.verify_electric_source_snapshot(snapshot)
        asset.write_text('Synthetic electric_bicycle rider_mount.\n')
        registration = self.assets / 'electric_scooter-registration.json'
        registration.unlink()
        alternate = self.assets / 'alternate-registration.json'
        alternate.write_text('{}\n')
        registration.symlink_to(alternate)
        with self.assertRaisesRegex(ValueError, 'source changed during delivery audit'):
            electric_audit.verify_electric_source_snapshot(snapshot)

    def test_snapshot_rejects_identical_byte_atomic_replacement(self):
        snapshot = electric_audit.snapshot_electric_sources(self.attempt, self.args.review)
        asset = self.assets / 'electric_bicycle-rider_mount.txt'
        replacement = self.assets / 'replacement.txt'
        replacement.write_bytes(asset.read_bytes())
        replacement.replace(asset)
        with self.assertRaisesRegex(ValueError, 'source changed during delivery audit'):
            electric_audit.verify_electric_source_snapshot(snapshot)

    def test_audit_rechecks_after_validation_and_media(self):
        result = self.attempt / 'result.json'
        result.write_text(json.dumps({'measured_values': {}}) + '\n')
        with patch.object(electric_audit, 'validate', return_value={'case_id': self.case}), \
                patch.object(electric_audit, 'verify_measured_values'), \
                patch.object(electric_audit, 'base_audit', return_value={'auditor_sha256': 'base'}):
            self.assertTrue(electric_audit.audit(self.args)['electric_source_reviewed'])

        def change_after_validation(*_):
            (self.assets / 'electric_bicycle-device_type.txt').write_text('Changed type.\n')
            return {'case_id': self.case}

        with patch.object(electric_audit, 'validate', side_effect=change_after_validation), \
                patch.object(electric_audit, 'verify_measured_values'), \
                patch.object(electric_audit, 'base_audit', return_value={'auditor_sha256': 'base'}):
            with self.assertRaisesRegex(ValueError, 'source changed during delivery audit'):
                electric_audit.audit(self.args)
        (self.assets / 'electric_bicycle-device_type.txt').write_text(
            'Synthetic electric_bicycle device_type.\n')

        decode = self.output.with_name('source-decode-' + self.case.rsplit('__', 1)[-1] + '.json')

        def change_during_media(*_):
            (self.assets / 'electric_scooter-motor_power.txt').write_text('Changed power.\n')
            self.output.write_text('Unverified receipt.\n')
            decode.write_text('Unverified decode.\n')
            return {'auditor_sha256': 'base'}

        with patch.object(electric_audit, 'validate', return_value={'case_id': self.case}), \
                patch.object(electric_audit, 'verify_measured_values'), \
                patch.object(electric_audit, 'base_audit', side_effect=change_during_media):
            with self.assertRaisesRegex(ValueError, 'source changed during delivery audit'):
                electric_audit.audit(self.args)
        self.assertFalse(self.output.exists())
        self.assertFalse(decode.exists())


if __name__ == '__main__':
    unittest.main()
