"""Selected alternatives must preserve the law comparison being measured."""
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class SelectedFallbackBranchTests(unittest.TestCase):
    def test_signal_and_pause_requests_remain_in_their_case_branch(self):
        manifest = json.loads((ROOT / 'execution-manifest.json').read_text())
        expected = {
            'probe_a': (True, True),
            'probe_b': (False, True),
            'probe_c': (True, False),
        }
        self.assertEqual(len(manifest['cases']), len(expected))
        for case in manifest['cases']:
            suffix = case['case_id'].rsplit('__', 1)[-1]
            self.assertIn(suffix, expected)
            variants = [case] + case['candidates']
            self.assertEqual([v.get('id', 'primary') for v in variants],
                             ['primary', 'fallback1', 'fallback2', 'fallback3'])
            for variant in variants:
                with self.subTest(case=suffix, candidate=variant.get('id', 'primary')):
                    construction = json.loads((ROOT / variant['construction']).read_text())
                    config = json.loads(next(row['content'] for row in construction['files']
                                             if row['path'] == 'config.json'))
                    signal = config['signal_frame'] is not None
                    pause = config['pause_window_frames'][0] < config['pause_window_frames'][1]
                    self.assertEqual((signal, pause), expected[suffix])
                    self.assertEqual(config['target_request'], {
                        'pause_requested': pause, 'signal_requested': signal})


if __name__ == '__main__':
    unittest.main()
