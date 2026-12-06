"""Reject type-confused microphone format metadata."""
import json
import tempfile
import unittest
from pathlib import Path

from audio_source import validate_source


class AudioFormatTypes(unittest.TestCase):
    def test_rejects_boolean_channels_and_float_rate(self):
        scratch = Path('.runtime-work/c230266-format/test-tmp')
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            output = Path(directory)
            metadata = {'source_kind': 'live_external_microphone',
                        'sample_rate_hz': 8000, 'channels': 1}
            for key, bad in (('sample_rate_hz', 8000.0), ('channels', True)):
                with self.subTest(key=key):
                    (output/'pedestrian-microphone.json').write_text(
                        json.dumps({**metadata, key: bad}) + '\n')
                    with self.assertRaisesRegex(ValueError, 'format changed'):
                        validate_source(output, expected_frames=2)
