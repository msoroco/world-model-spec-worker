"""Small source-shaped videos exercise conditional original camera audit."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
from entry_media_audit import VIEWS, audit


def video(path, color, frames, *, stretched=False):
    command = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
               '-f', 'lavfi', '-i', f'color=c={color}:s=64x48:r=20',
               '-frames:v', str(frames)]
    if stretched:
        command += ['-vf', 'setpts=2*PTS', '-fps_mode', 'passthrough']
    command += ['-c:v', 'ffv1', str(path)]
    subprocess.run(command, check=True, capture_output=True, timeout=120)


def rejected(label, action, expected):
    try:
        action()
    except ValueError as error:
        assert expected in str(error), (label, str(error))
        return str(error)
    raise AssertionError(label + ' unexpectedly passed')


def main():
    with tempfile.TemporaryDirectory(prefix='c227853-entry-media-',
                                     dir=Path(os.environ['TMPDIR']).resolve()) as name:
        root = Path(name)
        for view, color in zip(VIEWS, ('red', 'green', 'blue', 'yellow')):
            video(root / (view + '.mkv'), color, 600)
        hashes = {view + '.mkv': hashlib.sha256((root / (view + '.mkv')).read_bytes()).hexdigest()
                  for view in VIEWS}
        review = {'case_id': 'training__C177626__NRS-484B-260__motor_vehicle_driver__probe_a',
                  'source_sha256': hashes, 'physical_acceptance_claimed': False}
        review_path = root / 'private-entry-review.json'
        review_path.write_text(json.dumps(review, sort_keys=True) + '\n')
        small = {view: (64, 48) for view in VIEWS}
        positive = audit(root, dimensions=small)
        assert positive['full_video_decode'] and len(positive['cameras']) == 4
        assert not positive['actual_pixels_visible'] and not positive['physical_acceptance_claimed']
        errors = {}
        saved = (root / 'overview.mkv').read_bytes()
        (root / 'overview.mkv').write_bytes(saved + b'damaged-tail')
        errors['stale_camera_hash'] = rejected('stale_camera_hash',
            lambda: audit(root, dimensions=small), 'Reviewed camera hash differs')
        (root / 'overview.mkv').write_bytes(saved)
        video(root / 'approach.mkv', 'green', 599)
        review['source_sha256']['approach.mkv'] = hashlib.sha256(
            (root / 'approach.mkv').read_bytes()).hexdigest()
        review_path.write_text(json.dumps(review, sort_keys=True) + '\n')
        errors['short_camera'] = rejected('short_camera',
            lambda: audit(root, dimensions=small), 'frame count differs')
        video(root / 'approach.mkv', 'green', 600)
        review['source_sha256']['approach.mkv'] = hashlib.sha256(
            (root / 'approach.mkv').read_bytes()).hexdigest()
        review_path.write_text(json.dumps(review, sort_keys=True) + '\n')
        video(root / 'approach.mkv', 'green', 600, stretched=True)
        review['source_sha256']['approach.mkv'] = hashlib.sha256(
            (root / 'approach.mkv').read_bytes()).hexdigest()
        review_path.write_text(json.dumps(review, sort_keys=True) + '\n')
        errors['stretched_camera_timestamps'] = rejected('stretched_camera_timestamps',
            lambda: audit(root, dimensions=small), '20 Hz frame timing differs')
        video(root / 'approach.mkv', 'green', 600)
        review['source_sha256']['approach.mkv'] = hashlib.sha256(
            (root / 'approach.mkv').read_bytes()).hexdigest()
        review_path.write_text(json.dumps(review, sort_keys=True) + '\n')
        (root / 'driver_reference.mkv').unlink()
        errors['missing_camera'] = rejected('missing_camera',
            lambda: audit(root, dimensions=small), 'Original camera file missing')
        print(json.dumps({'passed': True, 'camera_count': 4,
                          'original_full_profile_claimed': False,
                          'synthetic_video_only': True, 'negative_rejections': errors},
                         sort_keys=True))


if __name__ == '__main__':
    main()
