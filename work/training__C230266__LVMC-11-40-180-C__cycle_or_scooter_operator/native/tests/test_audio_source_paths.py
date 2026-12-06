"""Saved microphone sources must be local regular files."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from audio_source import validate_source


class AudioSourcePaths(unittest.TestCase):
    def test_rejects_duplicate_metadata_and_frame_fields(self):
        scratch = Path('.runtime-work/c230266-source-paths/test-tmp')
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            output = Path(directory)
            pcm = b'\x00\x00\x40\x00'
            metadata = {'source_kind': 'live_external_microphone',
                        'device': 'hw:pedestrian-mic', 'pedestrian_id': 19,
                        'pcm_path': 'pedestrian-microphone.s16le',
                        'sample_rate_hz': 8000, 'channels': 1,
                        'pcm_sha256': hashlib.sha256(pcm).hexdigest(),
                        'pcm_bytes': len(pcm), 'start_monotonic_ns': 1,
                        'first_chunk_monotonic_ns': 2,
                        'device_placement_verified': False}
            meta_path = output/'pedestrian-microphone.json'
            frames_path = output/'pedestrian-microphone-frames.jsonl'
            (output/'pedestrian-microphone.s16le').write_bytes(pcm)
            rows = [{'video_frame': i, 'native_frame': 100+i,
                     'monotonic_ns': 3+i, 'pedestrian_id': 19}
                    for i in range(2)]
            frames_path.write_text(''.join(json.dumps(row)+'\n' for row in rows))
            original = json.dumps(metadata)
            meta_path.write_text(original[:-1] + ',"pedestrian_id":19}\n')
            with self.assertRaisesRegex(ValueError, 'Duplicate microphone source field'):
                validate_source(output, expected_frames=2)
            meta_path.write_text(original+'\n')
            duplicate_row = json.dumps(rows[0])[:-1] + ',"native_frame":100}'
            frames_path.write_text(duplicate_row+'\n'+json.dumps(rows[1])+'\n')
            with self.assertRaisesRegex(ValueError, 'Duplicate microphone source field'):
                validate_source(output, expected_frames=2)

    def test_rejects_symlinked_source_files(self):
        scratch = Path('.runtime-work/c230266-source-paths/test-tmp')
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            output = Path(directory)
            pcm = b'\x00\x00\x40\x00'
            metadata = {'source_kind': 'live_external_microphone',
                        'device': 'hw:pedestrian-mic', 'pedestrian_id': 19,
                        'pcm_path': 'pedestrian-microphone.s16le',
                        'sample_rate_hz': 8000, 'channels': 1,
                        'pcm_sha256': hashlib.sha256(pcm).hexdigest(),
                        'pcm_bytes': len(pcm), 'start_monotonic_ns': 1,
                        'first_chunk_monotonic_ns': 2,
                        'device_placement_verified': False}
            (output/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            (output/'pedestrian-microphone.s16le').write_bytes(pcm)
            frames = [{'video_frame': i, 'native_frame': 100+i,
                       'monotonic_ns': 3+i, 'pedestrian_id': 19}
                      for i in range(2)]
            (output/'pedestrian-microphone-frames.jsonl').write_text(
                ''.join(json.dumps(row)+'\n' for row in frames))
            self.assertEqual(validate_source(output, expected_frames=2)['frames'], 2)
            metadata_path = output/'pedestrian-microphone.json'
            for bad_count in (4.0, True):
                with self.subTest(pcm_bytes=bad_count):
                    metadata_path.write_text(json.dumps({**metadata, 'pcm_bytes': bad_count})+'\n')
                    with self.assertRaisesRegex(ValueError, 'sample count differs'):
                        validate_source(output, expected_frames=2)
            metadata_path.write_text(json.dumps(metadata)+'\n')
            for name in ('pedestrian-microphone.json',
                         'pedestrian-microphone.s16le',
                         'pedestrian-microphone-frames.jsonl'):
                with self.subTest(name=name):
                    path = output/name
                    target = output/(name+'.source')
                    path.rename(target)
                    path.symlink_to(target.name)
                    with self.assertRaisesRegex(ValueError, 'source missing|frame map missing'):
                        validate_source(output, expected_frames=2)
                    path.unlink()
                    target.rename(path)


if __name__ == '__main__':
    unittest.main()
