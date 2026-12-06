"""Exercise frame-by-frame source binding with a real lossless video."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from delivery_audit import check_camera_pixels, check_reviewed_behavior_frames, decode


ROOT = Path(__file__).resolve().parents[4]


class DeliveryCameraPixelTests(unittest.TestCase):
    def test_review_names_both_moving_sidewalk_boundaries(self):
        context = {'sidewalk_xy_m': [[0, 0], [10, 0], [10, 10], [0, 10]]}
        poses = [{'rider_xy_m': [5, 5],
                  'rider_bbox_extent_xyz_m': [0.5, 0.5, 0.5],
                  'rider_bbox_center_xyz_m': [0, 0, 0],
                  'rider_yaw_deg': 0,
                  'velocity_xy_mps': [1 if index in (1, 2, 3) else 0, 0]}
                 for index in range(5)]
        expected = {'first_moving_sidewalk_frame': 1,
                    'last_moving_sidewalk_frame': 3,
                    'first_full_footprint_moving_sidewalk_frame': 1,
                    'last_full_footprint_moving_sidewalk_frame': 3}
        self.assertEqual(check_reviewed_behavior_frames(
            {'reviewed_frames': [1, 3]}, poses, context), expected)
        for frames in ([1], [3], [0, 4], [True, 1, 3]):
            with self.subTest(frames=frames), self.assertRaisesRegex(
                    ValueError, 'boundary frames absent'):
                check_reviewed_behavior_frames({'reviewed_frames': frames},
                                               poses, context)

    def test_review_names_decisive_full_footprint_frame(self):
        context = {'sidewalk_xy_m': [[0, 0], [10, 0], [10, 10], [0, 10]]}
        poses = [{'rider_xy_m': [5, 5] if index == 1 else [0.25, 5],
                  'rider_bbox_extent_xyz_m': [0.5, 0.5, 0.5],
                  'rider_bbox_center_xyz_m': [0, 0, 0],
                  'rider_yaw_deg': 0,
                  'velocity_xy_mps': [1, 0]}
                 for index in range(3)]
        with self.assertRaisesRegex(ValueError, 'boundary frames absent'):
            check_reviewed_behavior_frames({'reviewed_frames': [0, 2]}, poses, context)
        receipt = check_reviewed_behavior_frames(
            {'reviewed_frames': [0, 1, 2]}, poses, context)
        self.assertEqual(receipt['first_full_footprint_moving_sidewalk_frame'], 1)
        self.assertEqual(receipt['last_full_footprint_moving_sidewalk_frame'], 1)

    def test_electric_review_uses_device_footprint_readback(self):
        context = {'sidewalk_xy_m': [[0, 0], [10, 0], [10, 10], [0, 10]]}
        poses = [{'rider_xy_m': [5, 5] if index == 1 else [0.25, 5],
                  'device_bbox_extent_xyz_m': [0.5, 0.5, 0.5],
                  'device_bbox_center_xyz_m': [0, 0, 0],
                  'rider_yaw_deg': 0,
                  'velocity_xy_mps': [1, 0]}
                 for index in range(3)]
        with self.assertRaisesRegex(ValueError, 'boundary frames absent'):
            check_reviewed_behavior_frames({'reviewed_frames': [0, 2]}, poses,
                                           context, footprint='device')
        receipt = check_reviewed_behavior_frames(
            {'reviewed_frames': [0, 1, 2]}, poses, context, footprint='device')
        self.assertEqual(receipt['first_full_footprint_moving_sidewalk_frame'], 1)
        self.assertEqual(receipt['last_full_footprint_moving_sidewalk_frame'], 1)

    def test_full_video_profile_requires_ffv1(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work',
                                         prefix='c230207-codec-') as directory:
            videos = {}
            for codec in ('ffv1', 'mpeg4'):
                video = Path(directory) / (codec + '.mkv')
                subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                                '-f', 'lavfi', '-i', 'color=c=red:s=16x16:r=20',
                                '-frames:v', '600', '-c:v', codec, str(video)],
                               check=True, timeout=60)
                videos[codec] = video
            self.assertEqual(decode(videos['ffv1'], (16, 16))['codec'], 'ffv1')
            with self.assertRaisesRegex(ValueError, 'codec is not FFV1'):
                decode(videos['mpeg4'], (16, 16))

    def test_decoded_pixels_match_every_acquisition_frame(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work',
                                         prefix='c230207-pixels-') as directory:
            video = Path(directory) / 'camera.mkv'
            original = [bytes([0, 0, 255, 255]) * 4,
                        bytes([0, 255, 0, 255]) * 4]
            subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                            '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', '2x2',
                            '-r', '20', '-i', '-', '-frames:v', '2', '-c:v', 'ffv1',
                            '-level', '1', str(video)], input=b''.join(original),
                           check=True, timeout=30)
            rows = [{'video_frame': i, 'camera_bgra_sha256': {
                'overview': hashlib.sha256(frame).hexdigest()}}
                for i, frame in enumerate(original)]
            self.assertEqual(check_camera_pixels(video, (2, 2), rows, 'overview', 2)[
                'checked_frames'], 2)
            changed = [dict(row) for row in rows]
            changed[1] = {'video_frame': 1, 'camera_bgra_sha256': {
                'overview': '0' * 64}}
            with self.assertRaisesRegex(ValueError, 'decoded pixels differ'):
                check_camera_pixels(video, (2, 2), changed, 'overview', 2)
            with self.assertRaisesRegex(ValueError, 'acquisition hash missing'):
                check_camera_pixels(video, (2, 2), rows[:1] + [{}], 'overview', 2)
            with self.assertRaisesRegex(ValueError, 'frame count differs'):
                check_camera_pixels(video, (2, 2), rows[:1], 'overview', 1)
