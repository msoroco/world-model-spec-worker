"""Individual delivery rejects aliases to another saved attempt file."""
from pathlib import Path
import tempfile
import unittest

from delivery_audit import source

PACKAGE = Path(__file__).resolve().parents[2]


class DeliveryAttemptLocalSourcesTests(unittest.TestCase):
    def test_same_byte_local_alias_is_rejected(self):
        scratch = PACKAGE.parents[1] / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch, prefix='c230207-delivery-local-') as directory:
            attempt = Path(directory)
            original = attempt / 'result.json'
            alternate = attempt / 'alternate.json'
            original.write_text('{}\n')
            alternate.write_bytes(original.read_bytes())
            self.assertEqual(source(attempt, original.name), original)
            original.unlink()
            original.symlink_to(alternate.name)
            with self.assertRaisesRegex(ValueError, 'Missing delivery source'):
                source(attempt, original.name)


if __name__ == '__main__':
    unittest.main()
