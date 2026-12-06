"""Same-byte source replacement must fail the selected comparison."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('selected_c230207_comparison',
                                             HERE / 'comparison-audit.py')
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


class ComparisonIdentityTests(unittest.TestCase):
    def test_same_byte_replacement_during_measurement_rejected(self):
        scratch = Path.cwd() / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch, prefix='c230207-identity-') as directory:
            root = Path(directory)
            triples = []
            for behavior in ('walk_cycle', 'mounted_sidewalk'):
                folder = root / behavior
                folder.mkdir()
                pose = folder / 'bicycle-poses.jsonl'
                context = folder / 'restriction-context.json'
                frames = folder / 'video_frames.jsonl'
                pose.write_text('{}\n')
                context.write_text(json.dumps({'controlled_behavior': behavior}) + '\n')
                frames.write_text('{}\n')
                triples.append((pose, context, frames))
            pose = triples[0][0]

            def replace_on_first_measure(*_args):
                if not hasattr(replace_on_first_measure, 'called'):
                    replacement = root / 'same-bytes.jsonl'
                    replacement.write_bytes(pose.read_bytes())
                    os.replace(replacement, pose)
                    replace_on_first_measure.called = True
                return {}

            with patch.object(AUDIT, 'measure', side_effect=replace_on_first_measure):
                with self.assertRaisesRegex(ValueError, 'source changed during measurement'):
                    AUDIT.audit(*triples)


if __name__ == '__main__':
    unittest.main()
