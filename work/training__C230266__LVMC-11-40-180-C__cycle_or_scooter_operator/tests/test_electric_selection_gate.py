"""Synthetic CPU tests for the original-source promotion gate."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE))
from electric_selection_gate import validate
from electric_case_factory import build


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ElectricSelectionGateChecks(unittest.TestCase):
    def test_source_review_and_negative_provenance(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as name:
            folder = Path(name)
            assets, rows = [], []
            for device_class in ('electric_bicycle', 'electric_scooter'):
                asset = folder / (device_class + '.uasset')
                asset.write_text('synthetic fixture for ' + device_class + ', never select')
                document = folder / (device_class + '.txt')
                document.write_text('synthetic fixture, never legal evidence')
                registration = folder / (device_class + '-registration.txt')
                blueprint_id = 'vehicle.custom.' + device_class
                entry = {'device_class': device_class,
                         'blueprint_id': blueprint_id,
                         'original_class_review_required': True}
                for prefix, path in (('native_asset', asset), ('legal_class', document),
                                     ('device_type', document), ('motor_power', document)):
                    entry[prefix + '_source'] = str(path)
                    entry[prefix + '_sha256'] = sha(path)
                registration.write_text(json.dumps({
                    'format': 'c230266-native-blueprint-registration-v1',
                    'blueprint_id': blueprint_id,
                    'native_asset_sha256': entry['native_asset_sha256'],
                    'source_kind': 'original_native_registry_export'}))
                assets.append(entry)
                rows.append({'device_class': device_class, 'blueprint_id': blueprint_id,
                             'original_source': True, 'synthetic_or_placeholder': False,
                             'class_conclusion': device_class,
                             'device_type_reviewed': True,
                             'motor_power_reviewed': True,
                             'source_findings': 'CPU shape check only',
                             'limitations': 'Synthetic fixture; never use as an actual review',
                             'source_sha256': {prefix: entry[prefix + '_sha256'] for prefix in
                                               ('native_asset', 'legal_class', 'device_type', 'motor_power')},
                             'native_blueprint_registration': {
                                 'source': str(registration), 'sha256': sha(registration),
                                 'blueprint_id': blueprint_id}})
            inventory = folder / 'inventory.json'
            inventory.write_text(json.dumps({'assets': assets}))
            review = {'format': 'c230266-original-electric-source-review-v1',
                      'assignment_id': PACKAGE.name, 'inventory_sha256': sha(inventory),
                      'reviewer': 'fixture reviewer', 'asset_author': 'fixture author',
                      'method': 'synthetic shape test only', 'classes': rows}
            review_path = folder / 'review.json'

            def check(value=review):
                review_path.write_text(json.dumps(value))
                return validate(inventory, review_path)

            self.assertTrue(check()['source_review_passed'])
            bundled = build(inventory, review_path)
            self.assertTrue(bundled['source_review_passed'])
            self.assertEqual(len(bundled['cases']), 6)
            self.assertTrue(all(case['config']['electric_source_review_sha256'] ==
                                sha(review_path) for case in bundled['cases']))
            with self.assertRaisesRegex(ValueError, 'stale inventory'):
                check({**review, 'inventory_sha256': '0' * 64})
            with self.assertRaisesRegex(ValueError, 'stale inventory'):
                build(inventory, review_path)
            with self.assertRaisesRegex(ValueError, 'Independent reviewer'):
                check({**review, 'reviewer': review['asset_author']})
            with self.assertRaisesRegex(ValueError, 'both electric classes'):
                check({**review, 'classes': rows[:1]})
            with self.assertRaisesRegex(ValueError, 'provenance review incomplete'):
                check({**review, 'classes': [{**rows[0], 'synthetic_or_placeholder': True}, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'review source changed'):
                check({**review, 'classes': [{**rows[0], 'source_sha256': {
                    **rows[0]['source_sha256'], 'motor_power': '0' * 64}}, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'registration source missing'):
                check({**review, 'classes': [{**rows[0], 'native_blueprint_registration': {
                    **rows[0]['native_blueprint_registration'], 'blueprint_id': 'vehicle.wrong'}}, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'class review incomplete'):
                check({**review, 'classes': [{**rows[0], 'motor_power_reviewed': False}, rows[1]]})
            registration = Path(rows[0]['native_blueprint_registration']['source'])
            registration.write_text(json.dumps({
                'format': 'c230266-native-blueprint-registration-v1',
                'blueprint_id': rows[0]['blueprint_id'],
                'native_asset_sha256': '0' * 64,
                'source_kind': 'original_native_registry_export'}))
            changed = {**rows[0], 'native_blueprint_registration': {
                **rows[0]['native_blueprint_registration'], 'sha256': sha(registration)}}
            with self.assertRaisesRegex(ValueError, 'does not bind asset bytes'):
                check({**review, 'classes': [changed, rows[1]]})
            assets[1]['native_asset_source'] = assets[0]['native_asset_source']
            assets[1]['native_asset_sha256'] = assets[0]['native_asset_sha256']
            inventory.write_text(json.dumps({'assets': assets}))
            with self.assertRaisesRegex(ValueError, 'Distinct original Native asset bytes'):
                check({**review, 'inventory_sha256': sha(inventory)})


if __name__ == '__main__':
    unittest.main()
