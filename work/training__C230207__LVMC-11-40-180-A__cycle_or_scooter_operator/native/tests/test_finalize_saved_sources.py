"""Saved sidewalk source identity and derived-output cleanup checks."""
import json
from pathlib import Path
import tempfile
import unittest

from finalize import SOURCES, snapshot_saved_sources, verify_saved_sources


class SavedSourceSnapshotTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(__file__).resolve().parents[4] / '.runtime-work'
        scratch.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.tmp.cleanup)
        self.attempt = Path(self.tmp.name)
        for name in ('config.json', 'measurement-contract.json',
                     'acquisition-provenance.json', *SOURCES):
            (self.attempt / name).write_text(json.dumps({'source': name}) + '\n')

    def test_changed_input_removes_derived_outputs(self):
        snapshot = snapshot_saved_sources(self.attempt)
        output = self.attempt / 'analysis-report.json'
        output.write_text('{}\n')
        (self.attempt / 'result.json').write_text('{}\n')
        observations = self.attempt / 'recorded-observations'
        observations.mkdir()
        (observations / 'cycle_pose.jsonl').write_text('{}\n')
        (self.attempt / 'restriction-context.json').write_text('{"changed":true}\n')
        with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
            verify_saved_sources(snapshot, self.attempt, output)
        self.assertFalse(output.exists())
        self.assertFalse((self.attempt / 'result.json').exists())
        self.assertFalse(observations.exists())

    def test_replay_source_change_preserves_original_observations(self):
        snapshot = snapshot_saved_sources(self.attempt)
        original = self.attempt / 'recorded-observations'
        replay = self.attempt / 'saved-observations'
        original.mkdir()
        replay.mkdir()
        (original / 'cycle_pose.jsonl').write_text('{"original":true}\n')
        (replay / 'cycle_pose.jsonl').write_text('{"replay":true}\n')
        (self.attempt / 'road.xodr').write_text('changed\n')
        with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
            verify_saved_sources(snapshot, self.attempt,
                                 self.attempt / 'analysis-report.json', replay)
        self.assertTrue((original / 'cycle_pose.jsonl').exists())
        self.assertFalse(replay.exists())

    def test_same_bytes_cross_attempt_link_rejected(self):
        source = self.attempt / 'road.xodr'
        outside = self.attempt.parent / (self.attempt.name + '-other-road')
        outside.write_bytes(source.read_bytes())
        self.addCleanup(outside.unlink)
        source.unlink()
        source.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, 'local to its attempt'):
            snapshot_saved_sources(self.attempt)


if __name__ == '__main__':
    unittest.main()
