import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path.cwd() / "native"))
from entry_native_runner import check

class BundleTest(unittest.TestCase):
    def test_exact_entry_capture_contract(self):
        config = json.loads(Path("config.json").read_text())
        condition = config["case_id"].rsplit("__", 1)[-1]
        result = check(condition, config["candidate_id"])
        self.assertEqual(result["frame_count"], 600)
        self.assertEqual(len(result["camera_views"]), 4)
        self.assertFalse(result["native_original_observed"])
        self.assertFalse(result["legal_safety_claimed"])

if __name__ == "__main__":
    unittest.main()
