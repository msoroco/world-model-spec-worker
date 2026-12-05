"""CPU checks for the conditional electric-device Native entrypoint."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE / 'native'))
from electric_runner import RiderPolicy, check


class ElectricRunnerChecks(unittest.TestCase):
    def test_exact_source_bound_classes_and_rejections(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            source = Path(folder) / 'device.uasset'
            source.write_bytes(b'CPU fixture, not a real electric asset')
            law = Path(folder) / 'source.txt'
            law.write_text('CPU fixture, not legal evidence')
            baseline = json.loads((PACKAGE / 'config.json').read_text())
            plan = json.loads((PACKAGE / 'electric-alternative-plan.json').read_text())
            for device_class in ('electric_bicycle', 'electric_scooter'):
                with self.subTest(device_class=device_class):
                    exact_case = next(item for item in plan['cases']
                                      if item['device_class'] == device_class)
                    config = {**baseline,
                              'case_id': exact_case['case_id'],
                              'target_request': {'pause_requested': True,
                                                 'signal_requested': True},
                              'signal_frame': 80,
                              'pause_window_frames': [80, 110],
                              'device_class': device_class,
                              'device_blueprint_filter': 'vehicle.custom.' + device_class,
                              'source_bound_blueprint_id': 'vehicle.custom.' + device_class,
                              'native_asset_source': str(source),
                              'native_asset_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                              **{prefix + '_source': str(law) for prefix in
                                  ('legal_class', 'device_type', 'motor_power')},
                              **{prefix + '_sha256': hashlib.sha256(law.read_bytes()).hexdigest()
                                 for prefix in ('legal_class', 'device_type', 'motor_power')}}
                    self.assertEqual(check(config)['frames'], 600)
                    for candidate_id, knobs in (
                            ('fallback1', {'rider_target_speed_mps': 1.7}),
                            ('fallback2', {'pedestrian_target_speed_mps': 0.65}),
                            ('fallback3', {'rider_start_x_m': -14})):
                        with self.subTest(candidate_id=candidate_id):
                            self.assertEqual(check({**config, **knobs,
                                                    'candidate_id': candidate_id})['frames'], 600)
                            with self.assertRaisesRegex(ValueError, 'candidate behavior differs'):
                                check({**config, 'candidate_id': candidate_id})
                    with self.assertRaisesRegex(ValueError, 'candidate behavior differs'):
                        check({**config, 'candidate_id': 'unreviewed_variant'})
                    self.assertEqual(RiderPolicy(config).request(120)['forward_speed_mps'], 1.4)
                    self.assertEqual(RiderPolicy({**config, 'rider_target_speed_mps': 1.7})
                                     .request(120)['forward_speed_mps'], 1.7)
                    self.assertEqual(RiderPolicy(config).request(90)['forward_speed_mps'], 0.0)
                    for field, invalid in (('rider_target_speed_mps', 3.5),
                                           ('pedestrian_target_speed_mps', float('nan')),
                                           ('rider_start_x_m', -7),
                                           ('rider_start_x_m', True)):
                        with self.subTest(field=field, invalid=invalid), self.assertRaisesRegex(
                                ValueError, 'Finite bounded ' + field):
                            check({**config, field: invalid})
                    with self.assertRaisesRegex(ValueError, 'exact pending plan'):
                        check({**config, 'case_id': 'another_assignment__case'})
                    with self.assertRaisesRegex(ValueError, 'signal/yield request'):
                        check({**config, 'signal_frame': None})
                    with self.assertRaisesRegex(ValueError, 'signal/yield request'):
                        check({**config, 'pause_window_frames': [0, 0]})
                    with self.assertRaisesRegex(ValueError, 'source/hash'):
                        check({**config, 'native_asset_sha256': '0' * 64})
                    with self.assertRaisesRegex(ValueError, 'source inventory'):
                        check({**config, 'source_bound_blueprint_id': 'vehicle.other'})
                    with self.assertRaisesRegex(ValueError, 'class required'):
                        check({**config, 'device_class': 'ordinary_bicycle'})
                    with self.assertRaisesRegex(ValueError, 'motor_power source/hash'):
                        check({**config, 'motor_power_sha256': '0' * 64})


if __name__ == '__main__':
    unittest.main()
