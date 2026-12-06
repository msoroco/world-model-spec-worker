"""An original comparison cannot mix versions of saved source bytes."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import original_comparison_audit as audit


class OriginalSourceSnapshotTests(unittest.TestCase):
    def run_pair_with_source(self, change):
        with tempfile.TemporaryDirectory(dir=audit.ROOT.parents[1] / '.runtime-work',
                                         prefix='c230266-source-snapshot-') as directory:
            source = Path(directory) / 'saved-actors.jsonl'
            source.write_text('original\n')
            compare = audit.compare
            geometry = audit.fixed_original_geometry

            def guarded_compare(pair, first, second):
                first['source_snapshot'] = audit.source_snapshot((source,))
                second['source_snapshot'] = audit.source_snapshot((source,))
                return compare(pair, first, second)

            def measured_geometry(first, second):
                result = geometry(first, second)
                if change:
                    source.write_text('changed\n')
                return result

            with patch.object(audit, 'compare', side_effect=guarded_compare), patch.object(
                    audit, 'fixed_original_geometry', side_effect=measured_geometry), redirect_stdout(StringIO()):
                audit.selftest('signal', False)

    def test_unchanged_saved_source_passes(self):
        self.run_pair_with_source(False)

    def test_source_changed_during_comparison_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'saved source changed during audit'):
            self.run_pair_with_source(True)
