"""The original electric audit rejects changed sources before accepting pixels."""
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import electric_delivery_audit as delivery

ROOT = Path(__file__).resolve().parents[4]


class ElectricDeliverySnapshotTests(unittest.TestCase):
    def test_audit_rejects_duplicate_original_context_field(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as directory:
            root = Path(directory)
            names = (*delivery.SOURCES, 'config.json', 'result.json',
                     'capture-seal.json', 'fremont-original-review.json',
                     *(name + '.mkv' for name in delivery.VIEWS))
            for name in names:
                (root / name).write_bytes(b'original')
            (root / 'restriction-context.json').write_text(
                '{"controlled_behavior":"walk_cycle",'
                '"controlled_behavior":"mounted_sidewalk"}\n')
            case = delivery.ASSIGNMENT + '__electric_bicycle_walk_cycle'
            with patch.object(delivery, 'snapshot_finalization_sources', return_value={}), \
                    patch.object(delivery, 'validate_electric_recording',
                                      return_value={'machine_class': 'electric_bicycle'}):
                with self.assertRaisesRegex(ValueError,
                                            'Duplicate original electric source field'):
                    delivery.audit(root, case)

    def test_same_byte_replacement_after_validation_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as directory:
            root = Path(directory)
            names = (*delivery.SOURCES, 'config.json', 'result.json',
                     'capture-seal.json', 'fremont-original-review.json',
                     *(name + '.mkv' for name in delivery.VIEWS))
            for name in names:
                (root / name).write_bytes(b'original')
            case = delivery.ASSIGNMENT + '__electric_bicycle_walk_cycle'

            def replace_saved_video(_root):
                replacement = root / 'replacement'
                replacement.write_bytes((root / 'overview.mkv').read_bytes())
                os.replace(replacement, root / 'overview.mkv')
                return {'machine_class': 'electric_bicycle'}

            with patch.object(delivery, 'snapshot_finalization_sources', return_value={}), \
                    patch.object(delivery, 'validate_electric_recording',
                                 side_effect=replace_saved_video):
                with self.assertRaisesRegex(ValueError, 'source changed during delivery audit'):
                    delivery.audit(root, case)

    def test_saved_source_change_after_validation_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as directory:
            root = Path(directory)
            names = (*delivery.SOURCES, 'config.json', 'result.json',
                     'capture-seal.json', 'fremont-original-review.json',
                     *(name + '.mkv' for name in delivery.VIEWS))
            for name in names:
                (root / name).write_bytes(b'original')
            case = delivery.ASSIGNMENT + '__electric_bicycle_walk_cycle'

            def change_saved_video(_root):
                (root / 'overview.mkv').write_bytes(b'changed')
                return {'machine_class': 'electric_bicycle'}

            with patch.object(delivery, 'snapshot_finalization_sources', return_value={}), \
                    patch.object(delivery, 'validate_electric_recording',
                                 side_effect=change_saved_video):
                with self.assertRaisesRegex(ValueError, 'source changed during delivery audit'):
                    delivery.audit(root, case)

    def test_reviewed_source_symlink_swap_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as directory:
            root = Path(directory)
            first = root / 'first'
            second = root / 'second'
            first.write_bytes(b'same')
            second.write_bytes(b'same')
            link = root / 'reviewed'
            link.symlink_to(first)
            snapshot = {str(link): {'resolved': str(first.resolve()),
                                    'sha256': delivery.sha(link)}}
            link.unlink()
            link.symlink_to(second)
            with self.assertRaisesRegex(ValueError, 'source changed during delivery audit'):
                delivery.verify_delivery_sources(snapshot)
