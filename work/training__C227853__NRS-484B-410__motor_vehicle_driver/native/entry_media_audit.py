"""Audit original C177626 camera sources for conditional NRS 484B.410 reuse.

This checks source identity and complete decoding. It cannot establish that the
vehicles or the legal boundary are visible in the decoded pixels.
"""
import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
import subprocess


VIEWS = ('overview', 'approach', 'reference_corner', 'driver_reference')
PROFILE = {'overview': (1920, 1080), 'approach': (1280, 720),
           'reference_corner': (1280, 720), 'driver_reference': (1280, 720)}


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def audit(attempt, *, dimensions=None):
    attempt = Path(attempt).resolve()
    review_path = attempt / 'private-entry-review.json'
    if not review_path.is_file():
        raise ValueError('Original private-entry source review missing')
    review = json.loads(review_path.read_text())
    expected = review.get('source_sha256')
    case = review.get('case_id')
    if (not isinstance(case, str) or not case.startswith(
            'training__C177626__NRS-484B-260__motor_vehicle_driver__') or
            not isinstance(expected, dict)):
        raise ValueError('Original private-entry case or source review missing')
    dimensions = PROFILE if dimensions is None else dimensions
    if set(dimensions) != set(VIEWS):
        raise ValueError('Four camera dimensions required')
    sources = {}
    for view in VIEWS:
        path = attempt / (view + '.mkv')
        if not path.is_file() or path.is_symlink():
            raise ValueError('Original camera file missing: ' + view)
        source_sha = digest(path)
        if expected.get(path.name) != source_sha:
            raise ValueError('Reviewed camera hash differs: ' + view)
        command = ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                   '-show_entries', 'stream=codec_name,width,height,r_frame_rate',
                   '-of', 'json', str(path)]
        probe = subprocess.run(command, text=True, capture_output=True, timeout=90)
        if probe.returncode:
            raise ValueError('Original camera metadata cannot be read: ' + view)
        streams = json.loads(probe.stdout).get('streams', [])
        size = dimensions[view]
        if (len(streams) != 1 or streams[0].get('codec_name') != 'ffv1' or
                [streams[0].get('width'), streams[0].get('height')] != list(size) or
                streams[0].get('r_frame_rate') != '20/1'):
            raise ValueError('Original camera codec, dimensions or rate differ: ' + view)
        decode = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i',
                                 str(path), '-map', '0:v:0', '-f', 'null', '-'],
                                text=True, capture_output=True, timeout=900)
        if decode.returncode:
            raise ValueError('Original camera full decode failed: ' + view)
        count = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                '-count_frames', '-show_entries', 'stream=nb_read_frames',
                                '-of', 'json', str(path)], text=True,
                               capture_output=True, timeout=900)
        if count.returncode:
            raise ValueError('Original camera frame count unavailable: ' + view)
        counted = json.loads(count.stdout).get('streams', [])
        if len(counted) != 1 or counted[0].get('nb_read_frames') != '600':
            raise ValueError('Original camera frame count differs: ' + view)
        timing = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                 '-show_frames', '-show_entries',
                                 'frame=best_effort_timestamp_time', '-of', 'json',
                                 str(path)], text=True, capture_output=True,
                                timeout=900)
        if timing.returncode:
            raise ValueError('Original camera frame timing unavailable: ' + view)
        frame_times = json.loads(timing.stdout).get('frames', [])
        if len(frame_times) != 600:
            raise ValueError('Original camera timestamp count differs: ' + view)
        for index, frame in enumerate(frame_times):
            try:
                observed = Decimal(frame['best_effort_timestamp_time'])
            except (KeyError, InvalidOperation, TypeError):
                raise ValueError('Original camera frame timestamp missing: ' + view)
            if not observed.is_finite() or abs(observed - Decimal(index) / 20) > Decimal('.001'):
                raise ValueError('Original camera 20 Hz frame timing differs: ' + view)
        sources[view] = {'sha256': source_sha, 'frames': 600,
                         'dimensions': list(size), 'rate_hz': 20,
                         'frame_timestamps_verified': True, 'duration_s': 30}
    return {'format': 'nrs-484b-410-conditional-entry-media-audit-v1',
            'source_case_id': case, 'source_review_sha256': digest(review_path),
            'cameras': sources, 'full_video_decode': True,
            'actual_pixels_visible': False, 'physical_acceptance_claimed': False}
