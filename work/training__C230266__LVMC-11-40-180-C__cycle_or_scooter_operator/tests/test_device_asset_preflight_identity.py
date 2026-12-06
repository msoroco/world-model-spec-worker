"""Source identity remains stable through the two-class asset preflight."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE))
import device_asset_preflight as preflight


class AssetPreflightIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        assets = []
        for device_class in ('electric_bicycle', 'electric_scooter'):
            native = self.root / (device_class + '.uasset')
            review = self.root / (device_class + '.txt')
            native.write_text('Native synthetic source for ' + device_class)
            review.write_text('Synthetic class and power review for ' + device_class)
            digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
            assets.append({
                'device_class': device_class,
                'blueprint_id': 'vehicle.custom.' + device_class,
                'native_asset_source': str(native),
                'native_asset_sha256': digest(native),
                'legal_class_source': str(review),
                'legal_class_sha256': digest(review),
                'device_type_source': str(review),
                'device_type_sha256': digest(review),
                'motor_power_source': str(review),
                'motor_power_sha256': digest(review),
                'original_class_review_required': True,
            })
        self.inventory = self.root / 'inventory.json'
        self.inventory.write_text(json.dumps({'assets': assets}) + '\n')
        self.asset = self.root / 'electric_bicycle.uasset'

    def test_pinned_electric_car_cannot_supply_cycle_class(self):
        inventory = json.loads(self.inventory.read_text())
        inventory['assets'][0]['blueprint_id'] = 'vehicle.tesla.model3'
        self.inventory.write_text(json.dumps(inventory) + '\n')
        with self.assertRaisesRegex(ValueError, 'electric car cannot be relabeled'):
            preflight.validate_supplied_asset(inventory['assets'][0])
        with self.assertRaisesRegex(ValueError, 'electric car cannot be relabeled'):
            preflight.audit(self.inventory)

    def test_same_byte_asset_replacement_after_validation_rejected(self):
        self.assertTrue(preflight.audit(self.inventory)['ready_for_exact_electric_cases'])
        original = preflight.validate_supplied_asset
        def replace_after_validation(entry):
            result = original(entry)
            if result == 'electric_bicycle':
                replacement = self.root / 'replacement.uasset'
                replacement.write_bytes(self.asset.read_bytes())
                replacement.replace(self.asset)
            return result
        with mock.patch.object(preflight, 'validate_supplied_asset',
                               side_effect=replace_after_validation):
            with self.assertRaisesRegex(ValueError, 'source changed during audit'):
                preflight.audit(self.inventory)

    def test_same_byte_inventory_replacement_after_validation_rejected(self):
        original = preflight.validate_supplied_asset
        def replace_inventory(entry):
            result = original(entry)
            if result == 'electric_bicycle':
                replacement = self.root / 'replacement-inventory.json'
                replacement.write_bytes(self.inventory.read_bytes())
                replacement.replace(self.inventory)
            return result
        with mock.patch.object(preflight, 'validate_supplied_asset',
                               side_effect=replace_inventory):
            with self.assertRaisesRegex(ValueError, 'source changed during audit'):
                preflight.audit(self.inventory)

    def test_ambiguous_inventory_rejected_before_asset_validation(self):
        original = self.inventory.read_text().rstrip()
        self.inventory.write_text(original[:-1] + ', "assets": []}')
        with self.assertRaisesRegex(ValueError, 'Duplicate electric inventory field: assets'):
            preflight.audit(self.inventory)
        self.inventory.write_text(original[:-1] + ', "probe": NaN}')
        with self.assertRaisesRegex(ValueError, 'Nonfinite electric inventory number: NaN'):
            preflight.audit(self.inventory)


if __name__ == '__main__':
    unittest.main()
