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


def verify_native_capture(attempt):
    """Bind a reused source to a closed original Native acquisition."""
    attempt = Path(attempt).resolve()
    provenance_path = attempt / 'acquisition-provenance.json'
    seal_path = attempt / 'capture-seal.json'
    if not provenance_path.is_file() or not seal_path.is_file():
        raise ValueError('Original Native capture provenance or seal missing')
    provenance = json.loads(provenance_path.read_text())
    seal = json.loads(seal_path.read_text())
    if (provenance.get('provenance_kind') not in ('native', 'original_native') or
            provenance.get('diagnostic_fixture') is not False or
            seal.get('format') != 'worker-sealed-capture' or
            seal.get('provenance_kind') != 'native' or
            seal.get('diagnostic_fixture') is not False or
            seal.get('frames') != 600 or
            seal.get('events') != ['capture_finished', 'encoders_closed',
                                   'restoration_verified'] or
            seal.get('restoration', {}).get('restored') is not True or
            any(seal.get('encoder_exit_codes', {}).get(view) != 0 for view in VIEWS)):
        raise ValueError('Original Native capture closure incomplete')
    sources = seal.get('sources')
    required = {'acquisition-provenance.json', 'config.json',
                'private-entry-context.json', 'private-entry-actors.jsonl',
                'video_frames.jsonl', 'trace.jsonl', 'private-entry-review.json',
                *(view + '.mkv' for view in VIEWS)}
    if not isinstance(sources, dict) or not required.issubset(sources):
        raise ValueError('Original Native capture source inventory missing')
    for name, source_sha in sources.items():
        relative = Path(name)
        path = (attempt / relative).resolve()
        if (relative.is_absolute() or attempt not in path.parents or
                not path.is_file() or path.is_symlink() or digest(path) != source_sha):
            raise ValueError('Sealed original source changed: ' + name)
    config = json.loads((attempt / 'config.json').read_text())
    context = json.loads((attempt / 'private-entry-context.json').read_text())
    case = config.get('case_id')
    if (not isinstance(case, str) or not case.startswith(
            'training__C177626__NRS-484B-260__motor_vehicle_driver__') or
            context.get('case_id') != case or
            context.get('source_kind') != 'original_native_private_way_entry'):
        raise ValueError('Sealed original private-entry case identity differs')
    return {'capture_seal_sha256': digest(seal_path),
            'acquisition_provenance_sha256': digest(provenance_path),
            'sealed_source_count': len(sources), 'case_id': case}


def audit(attempt, *, dimensions=None, native_required=False):
    attempt = Path(attempt).resolve()
    native_binding = verify_native_capture(attempt) if native_required else None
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
    if native_binding is not None and native_binding['case_id'] != case:
        raise ValueError('Reviewed private-entry case differs from sealed Native case')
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
    result = {'format': 'nrs-484b-410-conditional-entry-media-audit-v1',
            'source_case_id': case, 'source_review_sha256': digest(review_path),
            'cameras': sources, 'full_video_decode': True,
            'actual_pixels_visible': False, 'physical_acceptance_claimed': False}
    if native_binding is not None:
        result['native_capture_binding'] = native_binding
    return result
