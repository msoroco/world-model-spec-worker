"""Failure cleanup for original microphone acquisition startup."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from audio_source import LiveMicrophone


class StoppableProcess:
    def __init__(self):
        self.killed = False
        self.waited = False

    def poll(self):
        return -9 if self.killed else None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        self.waited = True
        return -9


class MicrophoneLifecycleTests(unittest.TestCase):
    def test_thread_start_failure_reaps_ffmpeg(self):
        scratch = Path.cwd() / '.runtime-work' / 'c230266-microphone-lifecycle-test'
        scratch.mkdir(parents=True, exist_ok=True)
        process = StoppableProcess()
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            with patch('audio_source.subprocess.Popen', return_value=process), \
                    patch('audio_source.threading.Thread.start',
                          side_effect=RuntimeError('thread start failed')):
                with self.assertRaisesRegex(RuntimeError, 'thread start failed'):
                    LiveMicrophone(directory, 'hw:0', 42).start()
            self.assertTrue(process.killed)
            self.assertTrue(process.waited)
            self.assertFalse((Path(directory) / 'pedestrian-microphone.s16le').exists())


if __name__ == '__main__':
    unittest.main()
