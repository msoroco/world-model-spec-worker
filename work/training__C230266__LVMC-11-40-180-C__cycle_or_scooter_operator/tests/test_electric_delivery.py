"""Negative source tests for unselected electric individual delivery."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from electric_delivery_audit import validate

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / 'electric-alternative-plan.json').read_text())


def write_json(path, value):
    path.write_text(json.dumps(value, separators=(',', ':')) + '\n')


class ElectricDeliverySourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='c230266-electric-delivery-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.case = PLAN['cases'][0]['case_id']
        self.evidence = {'source_kind': 'original_native_electric_device_binding',
                         'device_class_requested': 'electric_bicycle',
                         'blueprint_id': 'vehicle.source.ebike', 'actor_id': 71,
                         'source_hashes': {}}
        self.config = {'case_id': self.case, 'device_class': 'electric_bicycle',
                       'source_bound_blueprint_id': 'vehicle.source.ebike'}
        for name in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
            path = self.root / (name + '.txt')
            path.write_text(name + ' source\n')
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.config[name + '_source'] = str(path)
            self.config[name + '_sha256'] = digest
            self.evidence['source_hashes'][name] = digest
        self.result = {'measured_values': {'rider_id': 71},
                       'electric_device_evidence': {
                           'blueprint_id': 'vehicle.source.ebike',
                           'source_hashes': dict(self.evidence['source_hashes'])}}
        self.review = {'electric_asset_class_reviewed': True,
                       'electric_type_reviewed': True,
                       'electric_motor_power_reviewed': True,
                       'legal_verdict_claimed': False}
        self.save()

    def save(self):
        write_json(self.root / 'config.json', self.config)
        write_json(self.root / 'result.json', self.result)
        write_json(self.root / 'electric-device-evidence.json', self.evidence)
        self.review['electric_device_evidence_sha256'] = hashlib.sha256(
            (self.root / 'electric-device-evidence.json').read_bytes()).hexdigest()
        write_json(self.root / 'independent-sidewalk-review.json', self.review)
        (self.root / 'sidewalk-actors.jsonl').write_text(''.join(json.dumps({
            'rider_id': 71, 'rider_device_blueprint': 'vehicle.source.ebike'}) + '\n'
            for _ in range(600)))

    def check(self):
        return validate(self.root, self.case, 'independent-sidewalk-review.json')

    def test_exact_source_binding(self):
        self.assertEqual(self.check()['device_class'], 'electric_bicycle')
        self.assertEqual(self.check()['blueprint_id'], 'vehicle.source.ebike')

    def test_rejects_changed_actor_and_source(self):
        self.result['measured_values']['rider_id'] = 72
        self.save()
        with self.assertRaisesRegex(ValueError, 'actor binding'):
            self.check()
        self.result['measured_values']['rider_id'] = 71
        self.save()
        (self.root / 'motor_power.txt').write_text('changed\n')
        with self.assertRaisesRegex(ValueError, 'motor_power'):
            self.check()

    def test_rejects_missing_independent_review(self):
        self.review['electric_motor_power_reviewed'] = False
        self.save()
        with self.assertRaisesRegex(ValueError, 'review incomplete'):
            self.check()

    def test_rejects_relabel_and_incomplete_rows(self):
        self.config['device_class'] = 'electric_scooter'
        self.save()
        with self.assertRaisesRegex(ValueError, 'class or blueprint'):
            self.check()
        self.config['device_class'] = 'electric_bicycle'
        self.save()
        (self.root / 'sidewalk-actors.jsonl').write_text('{}\n')
        with self.assertRaisesRegex(ValueError, 'readback incomplete'):
            self.check()


if __name__ == '__main__':
    unittest.main()
