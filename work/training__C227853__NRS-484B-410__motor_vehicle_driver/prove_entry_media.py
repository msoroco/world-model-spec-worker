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
        errors['missing_native_seal'] = rejected('missing_native_seal',
            lambda: audit(root, dimensions=small, native_required=True),
            'provenance or seal missing')
        for name in ('private-entry-actors.jsonl', 'video_frames.jsonl', 'trace.jsonl'):
            (root / name).write_text('Synthetic source for seal check.\n')
        provenance = {'provenance_kind': 'native', 'diagnostic_fixture': False}
        provenance_path = root / 'acquisition-provenance.json'
        provenance_path.write_text(json.dumps(provenance, sort_keys=True) + '\n')
        (root / 'config.json').write_text(json.dumps({'case_id': review['case_id']}) + '\n')
        (root / 'private-entry-context.json').write_text(json.dumps({
            'case_id': review['case_id'],
            'source_kind': 'original_native_private_way_entry'}) + '\n')
        sealed_names = ('acquisition-provenance.json', 'config.json',
                        'private-entry-context.json', 'private-entry-actors.jsonl',
                        'video_frames.jsonl', 'trace.jsonl', 'private-entry-review.json',
                        *(view + '.mkv' for view in VIEWS))
        seal = {'format': 'worker-sealed-capture', 'provenance_kind': 'native',
                'diagnostic_fixture': False, 'frames': 600,
                'events': ['capture_finished', 'encoders_closed', 'restoration_verified'],
                'restoration': {'restored': True},
                'encoder_exit_codes': {view: 0 for view in VIEWS},
                'sources': {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                            for name in sealed_names}}
        seal_path = root / 'capture-seal.json'
        seal_path.write_text(json.dumps(seal, sort_keys=True) + '\n')
        native_positive = audit(root, dimensions=small, native_required=True)
        assert native_positive['native_capture_binding']['sealed_source_count'] == len(sealed_names)
        assert native_positive['native_capture_binding']['case_id'] == review['case_id']
        changed_context = {'case_id': review['case_id'] + '_changed',
                           'source_kind': 'original_native_private_way_entry'}
        (root / 'private-entry-context.json').write_text(json.dumps(changed_context) + '\n')
        seal['sources']['private-entry-context.json'] = hashlib.sha256(
            (root / 'private-entry-context.json').read_bytes()).hexdigest()
        seal_path.write_text(json.dumps(seal, sort_keys=True) + '\n')
        errors['changed_sealed_case'] = rejected('changed_sealed_case',
            lambda: audit(root, dimensions=small, native_required=True),
            'case identity differs')
        (root / 'private-entry-context.json').write_text(json.dumps({
            'case_id': review['case_id'],
            'source_kind': 'original_native_private_way_entry'}) + '\n')
        seal['sources']['private-entry-context.json'] = hashlib.sha256(
            (root / 'private-entry-context.json').read_bytes()).hexdigest()
        seal_path.write_text(json.dumps(seal, sort_keys=True) + '\n')
        changed_review = dict(review, case_id=review['case_id'] + '_changed')
        review_path.write_text(json.dumps(changed_review, sort_keys=True) + '\n')
        seal['sources']['private-entry-review.json'] = hashlib.sha256(
            review_path.read_bytes()).hexdigest()
        seal_path.write_text(json.dumps(seal, sort_keys=True) + '\n')
        errors['reviewed_case_differs'] = rejected('reviewed_case_differs',
            lambda: audit(root, dimensions=small, native_required=True),
            'Reviewed private-entry case differs')
        review_path.write_text(json.dumps(review, sort_keys=True) + '\n')
        seal['sources']['private-entry-review.json'] = hashlib.sha256(
            review_path.read_bytes()).hexdigest()
        seal_path.write_text(json.dumps(seal, sort_keys=True) + '\n')
        seal['restoration']['restored'] = False
        seal_path.write_text(json.dumps(seal, sort_keys=True) + '\n')
        errors['failed_native_restoration'] = rejected('failed_native_restoration',
            lambda: audit(root, dimensions=small, native_required=True),
            'capture closure incomplete')
        seal['restoration']['restored'] = True
        seal['sources']['trace.jsonl'] = '0' * 64
        seal_path.write_text(json.dumps(seal, sort_keys=True) + '\n')
        errors['changed_sealed_trace'] = rejected('changed_sealed_trace',
            lambda: audit(root, dimensions=small, native_required=True),
            'Sealed original source changed')
        seal['sources']['trace.jsonl'] = hashlib.sha256((root / 'trace.jsonl').read_bytes()).hexdigest()
        seal_path.write_text(json.dumps(seal, sort_keys=True) + '\n')
        provenance['diagnostic_fixture'] = True
        provenance_path.write_text(json.dumps(provenance, sort_keys=True) + '\n')
        errors['diagnostic_native_provenance'] = rejected('diagnostic_native_provenance',
            lambda: audit(root, dimensions=small, native_required=True),
            'capture closure incomplete')
        provenance['diagnostic_fixture'] = False
        provenance_path.write_text(json.dumps(provenance, sort_keys=True) + '\n')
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
