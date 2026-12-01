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
                registration.write_text('synthetic blueprint registration fixture')
                blueprint_id = 'vehicle.custom.' + device_class
                entry = {'device_class': device_class,
                         'blueprint_id': blueprint_id,
                         'original_class_review_required': True}
                for prefix, path in (('native_asset', asset), ('legal_class', document),
                                     ('device_type', document), ('motor_power', document)):
                    entry[prefix + '_source'] = str(path)
                    entry[prefix + '_sha256'] = sha(path)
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
            with self.assertRaisesRegex(ValueError, 'stale inventory'):
                check({**review, 'inventory_sha256': '0' * 64})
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
            assets[1]['native_asset_source'] = assets[0]['native_asset_source']
            assets[1]['native_asset_sha256'] = assets[0]['native_asset_sha256']
            inventory.write_text(json.dumps({'assets': assets}))
            with self.assertRaisesRegex(ValueError, 'Distinct original Native asset bytes'):
                check({**review, 'inventory_sha256': sha(inventory)})


if __name__ == '__main__':
    unittest.main()
