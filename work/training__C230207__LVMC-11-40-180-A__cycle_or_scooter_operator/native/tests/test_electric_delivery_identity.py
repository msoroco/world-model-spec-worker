"""Original electric delivery sources must remain the same local files."""
import os
from pathlib import Path
import tempfile
import unittest

from electric_delivery_audit import delivery_source_identity, verify_delivery_sources


class ElectricDeliveryIdentityTests(unittest.TestCase):
    def test_same_byte_atomic_replacement_is_rejected(self):
        scratch = Path.cwd() / '.runtime-work' / 'c230207-electric-delivery-identity-test'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            source = Path(directory) / 'trace.jsonl'
            source.write_text('{"frame":1}\n')
            snapshot = {str(source): delivery_source_identity(source)}
            verify_delivery_sources(snapshot)
            replacement = Path(directory) / 'replacement'
            replacement.write_bytes(source.read_bytes())
            os.replace(replacement, source)
            with self.assertRaisesRegex(ValueError, 'changed during delivery audit'):
                verify_delivery_sources(snapshot)

    def test_same_inode_symlink_alias_is_rejected(self):
        scratch = Path.cwd() / '.runtime-work' / 'c230207-electric-delivery-identity-test'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            source = Path(directory) / 'trace.jsonl'
            source.write_text('{"frame":1}\n')
            snapshot = {str(source): delivery_source_identity(source)}
            moved = Path(directory) / 'borrowed-trace.jsonl'
            source.rename(moved)
            source.symlink_to(moved)
            with self.assertRaisesRegex(ValueError, 'changed during delivery audit'):
                verify_delivery_sources(snapshot)


if __name__ == '__main__':
    unittest.main()
