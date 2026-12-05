"""Exercise the four proposed exit controller and survey alternatives."""
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'native'))
import exit_runner


class Subject:
    def get_transform(self):
        return SimpleNamespace(location=SimpleNamespace(x=-5.0, y=-5.0),
                               rotation=SimpleNamespace(yaw=0.0))

    def get_velocity(self):
        return SimpleNamespace(x=0.0, y=0.0)


class ExitFallbackTests(unittest.TestCase):
    def config(self, mode, candidate):
        return json.loads((ROOT / 'exit-candidate' /
                           f'{mode}-{candidate}.json').read_text())

    def test_all_modes_and_candidates_have_exact_identity_and_capture(self):
        for mode in ('indicated_exit', 'outside_exit'):
            for candidate in ('primary', 'fallback1', 'fallback2', 'fallback3'):
                with self.subTest(mode=mode, candidate=candidate):
                    config = self.config(mode, candidate)
                    result = exit_runner.check(config)
                    self.assertEqual(result['frames'], 600)
                    self.assertEqual(len(result['source_cameras']), 4)
                    self.assertFalse(result['original_physical_or_legal_status_verified'])

    def test_controller_variants_make_distinct_requests(self):
        primary = self.config('indicated_exit', 'primary')
        steering = self.config('indicated_exit', 'fallback1')
        speed = self.config('indicated_exit', 'fallback2')
        subject = Subject()
        self.assertNotEqual(exit_runner.control(primary, 400, subject)['steer'],
                            exit_runner.control(steering, 400, subject)['steer'])
        self.assertLess(exit_runner.control(speed, 400, subject)['requested_speed_mps'],
                        exit_runner.control(primary, 400, subject)['requested_speed_mps'])
        self.assertEqual(self.config('indicated_exit', 'fallback3')['survey_camera_shift_x_m'], 2.0)

    def test_invalid_fallback_values_rejected(self):
        config = self.config('outside_exit', 'primary')
        for key, value in (('speed_scale', 0.4), ('speed_scale', float('nan')),
                           ('survey_camera_shift_x_m', 4),
                           ('survey_camera_shift_x_m', float('nan'))):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                exit_runner.check({**config, key: value})


if __name__ == '__main__':
    unittest.main()
