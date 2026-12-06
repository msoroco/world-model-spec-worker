"""Live pedestrian-location microphone acquisition and saved-source checks.

The device placement is a separate original-source review. A controller request
is never substituted for microphone samples.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import threading
import time

RATE = 8000
CHANNELS = 1
BYTES_PER_SAMPLE = 2


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate microphone source field: ' + key)
        result[key] = value
    return result


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_pcm(output, metadata):
    source=Path(output)/metadata['pcm_path']
    if metadata.get('pcm_encoding')=='hex_s16le_diagnostic':
        if metadata.get('source_kind')!='synthetic_cpu':
            raise ValueError('Encoded microphone fixture cannot claim original capture')
        return bytes.fromhex(source.read_text())
    if metadata.get('pcm_encoding') not in (None,'raw_s16le'):
        raise ValueError('Unknown microphone source encoding')
    return source.read_bytes()


def validate_source(output, expected_frames=600):
    if type(expected_frames) is not int or expected_frames <= 0:
        raise ValueError('Positive original microphone frame count required')
    output = Path(output)
    metadata_path=output/'pedestrian-microphone.json'
    if not metadata_path.is_file() or metadata_path.is_symlink():
        raise ValueError('Original pedestrian microphone source missing')
    metadata_bytes = metadata_path.read_bytes()
    metadata = json.loads(metadata_bytes, object_pairs_hook=_unique_json_object)
    if metadata.get('source_kind') not in ('live_external_microphone','synthetic_cpu'):
        raise ValueError('Original pedestrian microphone source missing')
    if (type(metadata.get('sample_rate_hz')) is not int or
            metadata['sample_rate_hz'] != RATE or
            type(metadata.get('channels')) is not int or
            metadata['channels'] != CHANNELS):
        raise ValueError('Pedestrian microphone format changed')
    if metadata['source_kind'] == 'live_external_microphone':
        if not isinstance(metadata.get('device'), str) or not metadata['device'].strip():
            raise ValueError('Original microphone device missing')
        if (type(metadata.get('pedestrian_id')) is not int or
                metadata['pedestrian_id'] < 0):
            raise ValueError('Original microphone participant binding differs')
        if metadata.get('pcm_encoding') == 'hex_s16le_diagnostic':
            raise ValueError('Encoded microphone fixture cannot claim original capture')
        if metadata.get('pcm_path') != 'pedestrian-microphone.s16le':
            raise ValueError('Original microphone source path differs')
    elif metadata.get('pcm_path') != 'pedestrian-microphone.hex':
        raise ValueError('Diagnostic microphone source path differs')
    elif metadata.get('pcm_encoding') != 'hex_s16le_diagnostic':
        raise ValueError('Diagnostic microphone encoding must be explicit')
    raw = output / metadata['pcm_path']
    if not raw.is_file() or raw.is_symlink():
        raise ValueError('Original pedestrian microphone source missing')
    pcm=load_pcm(output,metadata)
    if hashlib.sha256(pcm).hexdigest() != metadata.get('pcm_sha256'):
        raise ValueError('Original microphone bytes changed')
    if (type(metadata.get('pcm_bytes')) is not int or
            len(pcm) != metadata['pcm_bytes'] or len(pcm) % BYTES_PER_SAMPLE):
        raise ValueError('Original microphone sample count differs')
    if (metadata['source_kind'] == 'live_external_microphone' and expected_frames >= 600 and
            len(pcm) < expected_frames * (RATE // 20) * CHANNELS * BYTES_PER_SAMPLE):
        raise ValueError(f'Original microphone PCM shorter than {expected_frames} frames of Native capture')
    frames_path = output / 'pedestrian-microphone-frames.jsonl'
    if not frames_path.is_file() or frames_path.is_symlink():
        raise ValueError('Original pedestrian microphone frame map missing')
    frame_map_bytes = frames_path.read_bytes()
    rows = [json.loads(line, object_pairs_hook=_unique_json_object)
            for line in frame_map_bytes.decode('utf-8').splitlines()]
    if (type(metadata.get('start_monotonic_ns')) is not int or
            type(metadata.get('first_chunk_monotonic_ns')) is not int or
            metadata['start_monotonic_ns'] <= 0 or
            metadata['first_chunk_monotonic_ns'] <= 0 or
            any(type(r.get(key)) is not int for r in rows
                for key in ('video_frame', 'native_frame', 'monotonic_ns'))):
        raise ValueError('Original microphone integer clock/frame source missing')
    if len(rows) != expected_frames or [r['video_frame'] for r in rows] != list(range(expected_frames)):
        raise ValueError('Original microphone frame map incomplete')
    if (metadata['source_kind'] == 'live_external_microphone' and
            any(type(r.get('pedestrian_id')) is not int or
                r['pedestrian_id'] != metadata['pedestrian_id']
                for r in rows)):
        raise ValueError('Original microphone participant binding differs')
    if any(r['monotonic_ns'] <= 0 or r['native_frame'] <= 0 for r in rows):
        raise ValueError('Original microphone clock/frame source missing')
    if any(b['monotonic_ns'] <= a['monotonic_ns'] for a, b in zip(rows, rows[1:])):
        raise ValueError('Original microphone frame clock is not increasing')
    if any(b['native_frame'] <= a['native_frame'] for a, b in zip(rows, rows[1:])):
        raise ValueError('Original microphone Native frames are not increasing')
    if metadata['pcm_bytes'] == 0 or metadata.get('start_monotonic_ns', 0) >= rows[0]['monotonic_ns']:
        raise ValueError('Microphone did not record before Native frames')
    if not metadata['start_monotonic_ns'] < metadata.get('first_chunk_monotonic_ns', 0) < rows[0]['monotonic_ns']:
        raise ValueError('Original microphone first-sample clock missing')
    if metadata.get('device_placement_verified') is not False:
        raise ValueError('Microphone placement needs independent source review')
    return {'metadata_sha256': hashlib.sha256(metadata_bytes).hexdigest(),
            'frame_map_sha256': hashlib.sha256(frame_map_bytes).hexdigest(),
            'pcm_sha256': metadata['pcm_sha256'], 'pcm_bytes': metadata['pcm_bytes'],
            'frames': len(rows), 'sample_rate_hz': RATE, 'original_audibility_verified': False}


class LiveMicrophone:
    """Record real ALSA PCM through ffmpeg while Native frames are captured."""

    def __init__(self, output, device, participant_id):
        if (not isinstance(device, str) or not device.strip() or
                type(participant_id) is not int or participant_id < 0):
            raise ValueError('Explicit microphone device and pedestrian identity required')
        self.output = Path(output)
        self.device = device
        self.participant_id = participant_id
        self.process = None
        self.thread = None
        self.error = None
        self.start_ns = None
        self.frames = []
        self.first_chunk_ns = None
        self.pcm = self.output / 'pedestrian-microphone.s16le'

    def start(self):
        if self.pcm.exists():
            raise ValueError('New original microphone output required')
        self.start_ns = time.monotonic_ns()
        self.process = subprocess.Popen([
            'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
            '-f', 'alsa', '-i', self.device, '-ac', '1', '-ar', str(RATE),
            '-f', 's16le', '-acodec', 'pcm_s16le', 'pipe:1'],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def copy_pcm():
            try:
                with self.pcm.open('xb') as target:
                    while True:
                        chunk = self.process.stdout.read(8192)
                        if not chunk:
                            break
                        if self.first_chunk_ns is None:
                            self.first_chunk_ns = time.monotonic_ns()
                        target.write(chunk)
            except Exception as exc:
                self.error = repr(exc)

        self.thread = threading.Thread(target=copy_pcm, daemon=True)
        try:
            self.thread.start()
            deadline = time.monotonic() + 10
            while self.first_chunk_ns is None and time.monotonic() < deadline:
                if self.process.poll() is not None or self.error:
                    raise RuntimeError('Live microphone did not start')
                time.sleep(.01)
            if self.first_chunk_ns is None:
                raise RuntimeError('Live microphone supplied no original samples')
            return self
        except BaseException:
            self.abort()
            raise

    def abort(self):
        """Stop a failed attempt without leaving a PCM writer behind."""
        if self.process is not None:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait(timeout=20)
            self.process = None
        if self.thread is not None and self.thread.ident is not None:
            self.thread.join(timeout=20)
            if self.thread.is_alive():
                raise RuntimeError('Original microphone copy did not stop')

    def mark_frame(self, video_frame, native_frame):
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError('Original microphone acquisition stopped')
        if self.error or self.thread is None or not self.thread.is_alive():
            raise RuntimeError('Original microphone PCM copy stopped')
        if (type(video_frame) is not int or type(native_frame) is not int or
                video_frame != len(self.frames) or native_frame <= 0 or
                (self.frames and native_frame <= self.frames[-1]['native_frame'])):
            raise ValueError('Original microphone Native frame join differs')
        self.frames.append({'video_frame': video_frame, 'native_frame': native_frame,
                            'monotonic_ns': time.monotonic_ns(),
                            'pedestrian_id': self.participant_id})

    def finish(self, expected_frames=600):
        if self.process is None:
            raise ValueError('Original microphone was not started')
        if self.process.poll() is not None:
            raise RuntimeError('Original microphone acquisition stopped before capture closure')
        self.process.terminate()
        try:
            self.process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.thread.join(timeout=20)
        if self.thread.is_alive() or self.error:
            raise RuntimeError('Original microphone copy failed: ' + str(self.error))
        if len(self.frames) != expected_frames:
            raise ValueError('Original microphone frame map incomplete')
        minimum_bytes = expected_frames * (RATE // 20) * CHANNELS * BYTES_PER_SAMPLE
        if not self.pcm.is_file() or self.pcm.stat().st_size < minimum_bytes:
            raise ValueError('Original microphone PCM shorter than complete Native capture')
        metadata = {'source_kind': 'live_external_microphone', 'device': self.device,
                    'pedestrian_id': self.participant_id, 'pcm_path': self.pcm.name,
                    'pcm_sha256': digest(self.pcm), 'pcm_bytes': self.pcm.stat().st_size,
                    'sample_rate_hz': RATE, 'channels': CHANNELS,
                    'start_monotonic_ns': self.start_ns,
                    'first_chunk_monotonic_ns': self.first_chunk_ns,
                    'device_placement_verified': False,
                    'audible_signal_verified': False}
        (self.output / 'pedestrian-microphone.json').write_text(json.dumps(metadata, indent=2) + '\n')
        (self.output / 'pedestrian-microphone-frames.jsonl').write_text(
            ''.join(json.dumps(row, separators=(',', ':')) + '\n' for row in self.frames))
        return validate_source(self.output, expected_frames)
