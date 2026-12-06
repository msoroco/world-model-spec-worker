"""Original camera files must decode to the Native frame hashes."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from delivery_audit import check_review, sha, verify_camera_source


class DeliveryCameraPixelTests(unittest.TestCase):
    def test_independent_review_binds_all_four_camera_files(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='c230266-camera-review-',
                                         dir=scratch) as folder:
            root = Path(folder)
            paths = {}
            for name in ('overview', 'approach', 'reference_corner',
                         'driver_reference'):
                path = root / (name + '.mkv')
                path.write_bytes(name.encode())
                paths[name + '_video'] = path
            case = 'training__C230266__LVMC-11-40-180-C__cycle_or_scooter_operator__probe_a'
            review = {'format': 'c230266-original-sidewalk-review-v1',
                      'case_id': case, 'reviewer_id': 'cpu-test',
                      'reviewed_frames': [100, 200], 'legal_verdict_claimed': False}
            measured = {'first_footprint_overlap_frame': 100,
                        'first_full_ahead_frame': 200}
            for name in ('device_class_reviewed', 'sidewalk_context_reviewed',
                         'pedestrian_identity_reviewed', 'yield_response_reviewed',
                         'microphone_placement_reviewed',
                         'audible_signal_identity_reviewed',
                         'signal_before_pass_reviewed', 'actual_pixels_reviewed',
                         'physical_completion_reviewed'):
                review[name] = True
            review.update({name + '_sha256': sha(path)
                           for name, path in paths.items()})
            self.assertIsNone(check_review(review, case, paths, measured))
            review['reviewed_frames'] = [100]
            with self.assertRaisesRegex(ValueError, 'pass frames absent'):
                check_review(review, case, paths, measured)
            review['reviewed_frames'] = [200]
            with self.assertRaisesRegex(ValueError, 'pass frames absent'):
                check_review(review, case, paths, measured)
            review['reviewed_frames'] = [100, 200]
            measured['first_microphone_pulse_video_frame_approx'] = 80
            with self.assertRaisesRegex(ValueError, 'signal frames absent'):
                check_review(review, case, paths, measured)
            review['reviewed_frames'] = [80, 100, 200]
            self.assertIsNone(check_review(review, case, paths, measured))
            measured['first_microphone_pulse_video_frame_approx'] = 600
            with self.assertRaisesRegex(ValueError, 'pulse frame invalid'):
                check_review(review, case, paths, measured)
            measured['first_microphone_pulse_video_frame_approx'] = 80
            review['approach_video_sha256'] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'approach_video'):
                check_review(review, case, paths, measured)

    def test_full_lossless_camera_decode_matches_each_native_frame(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work'
        scratch.mkdir(exist_ok=True)
        width, height = 2, 2
        pixels = [bytes([10, 20, 30, 255] * 4),
                  bytes([40, 50, 60, 255] * 4)]
        rows = [{'video_frame': index,
                 'rgb_sha256': hashlib.sha256(frame).hexdigest()}
                for index, frame in enumerate(pixels)]
        with tempfile.TemporaryDirectory(prefix='c230266-camera-pixels-',
                                         dir=scratch) as folder:
            video = Path(folder) / 'overview.mkv'
            encoded = subprocess.run([
                'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', '2x2', '-r', '20',
                '-i', '-', '-frames:v', '2', '-c:v', 'ffv1', '-level', '1',
                str(video)], input=b''.join(pixels), capture_output=True)
            self.assertEqual(encoded.returncode, 0, encoded.stderr.decode())
            self.assertEqual(verify_camera_source(video, rows, width, height, 2)['frames'], 2)
            changed = [dict(row) for row in rows]
            changed[1]['rgb_sha256'] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'pixels differ at 1'):
                verify_camera_source(video, changed, width, height, 2)
            with self.assertRaisesRegex(ValueError, 'profile differs'):
                verify_camera_source(video, rows, width, height, 3)


if __name__ == '__main__':
    unittest.main()
