import json
from pathlib import Path
import unittest
import runner

class BundleTest(unittest.TestCase):
    def test_exact_exit_capture_contract(self):
        config = json.loads(Path('config.json').read_text())
        result = runner.check(config)
        self.assertEqual(result['frames'], 600)
        self.assertEqual(len(result['source_cameras']), 4)
        self.assertFalse(result['original_physical_or_legal_status_verified'])

if __name__ == '__main__':
    unittest.main()
