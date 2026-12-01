"""Original delivery media must meet the selected four-view profile."""
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import importlib.util
import json
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    'c104538_delivery_audit', ROOT / 'native/delivery_audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class DeliveryMediaTest(unittest.TestCase):
    def test_original_review_labels_and_pixels_join_native_tick(self):
        native = [{'native_frame': 100 + i, 'time_s': .05 + i / 20}
                  for i in range(600)]
        rider = [{'frame': i, 'actor_id': 'rider'} for i in range(600)]
        marks = [{'frame': i, 'carla_frame': 100 + i} for i in range(600)]
        labels = [{'frame': i, 'actor_id': 'rider', 'time_s': .05 + i / 20}
                  for i in range(600)]
        audit.check_review_joins(native, rider, marks, labels)
        marks[240]['carla_frame'] += 1
        with self.assertRaisesRegex(ValueError, 'pixel review Native frame join'):
            audit.check_review_joins(native, rider, marks, labels)
        marks[240]['carla_frame'] -= 1
        labels[240]['time_s'] += .05
        with self.assertRaisesRegex(ValueError, 'rider review Native time join'):
            audit.check_review_joins(native, rider, marks, labels)
        labels[240]['time_s'] = float('nan')
        with self.assertRaisesRegex(ValueError, 'rider review Native time join'):
            audit.check_review_joins(native, rider, marks, labels)

    def test_original_native_tick_order_and_rate(self):
        native = [{'native_frame': 100 + i, 'time_s': 0.05 + i / 20}
                  for i in range(600)]
        trace = [{'frame': 100 + i} for i in range(600)]
        mapping = [{'carla_frame': 100 + i, 'video_frame': i}
                   for i in range(600)]
        rider = [{'frame': i} for i in range(600)]
        audit.check_original_timebase(trace, mapping, native, rider)
        native[300]['time_s'] += 0.1
        with self.assertRaisesRegex(ValueError, 'timebase differs'):
            audit.check_original_timebase(trace, mapping, native, rider)
        native[300]['time_s'] -= 0.1
        native[300]['native_frame'] = 399
        with self.assertRaisesRegex(ValueError, 'timebase differs'):
            audit.check_original_timebase(trace, mapping, native, rider)
        native[300]['native_frame'] = 400
        mapping[300]['carla_frame'] = 401
        with self.assertRaisesRegex(ValueError, 'timebase differs'):
            audit.check_original_timebase(trace, mapping, native, rider)

    def test_original_capture_binds_all_cameras_and_sealed_sources(self):
        scratch = ROOT.parents[1] / '.runtime-work'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            stage = Path(temporary)
            names = ('rider_native_samples.jsonl', 'native_samples.jsonl',
                     'video_frames.jsonl', 'authored-sign.json', 'trace.jsonl',
                     'body_history.jsonl', 'capture/evidence.jsonl',
                     *(view + '.mkv' for view in audit.VIEWS))
            for name in names:
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
            videos = {view: {'sha256': audit.sha(stage / (view + '.mkv'))}
                      for view in audit.VIEWS}
            review = {'camera_source_sha256': {
                view + '.mkv': videos[view]['sha256'] for view in audit.VIEWS}}
            seal = {'format': 'worker-sealed-capture', 'provenance_kind': 'native',
                    'diagnostic_fixture': False, 'frames': 600,
                    'restoration': {'restored': True},
                    'sources': {name: audit.sha(stage / name) for name in names}}
            (stage / 'capture-seal.json').write_text(json.dumps(seal))
            self.assertEqual(audit.check_original_capture_binding(stage, review, videos),
                             audit.sha(stage / 'capture-seal.json'))
            review['camera_source_sha256']['driver_reference.mkv'] = 'wrong'
            with self.assertRaisesRegex(ValueError, 'four-camera'):
                audit.check_original_capture_binding(stage, review, videos)
            review['camera_source_sha256']['driver_reference.mkv'] = videos['driver_reference']['sha256']
            (stage / 'capture/evidence.jsonl').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'sealed source differs'):
                audit.check_original_capture_binding(stage, review, videos)

    def test_pixel_review_requires_each_visible_source(self):
        marks = [{'sign_visible': True, 'rider_visible': True,
                  'machine_visible': True}]
        audit.check_pixel_presence(marks)
        for field in ('sign_visible', 'rider_visible', 'machine_visible'):
            changed = [dict(marks[0])]
            changed[0][field] = False
            with self.assertRaisesRegex(ValueError, 'lacks visible ' + field):
                audit.check_pixel_presence(changed)

    def test_full_frame_size_and_rate(self):
        scratch = ROOT.parents[1] / '.runtime-work'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            camera = Path(temporary) / 'approach.mkv'
            camera.write_bytes(b'unit-test-media')
            stream = {'nb_read_frames': '600', 'width': 1280,
                      'height': 720, 'r_frame_rate': '20/1'}
            stamps = [{'best_effort_timestamp_time': str(i / 20)}
                      for i in range(600)]

            def probe(args, **_kwargs):
                if args[0] == 'ffmpeg':
                    return SimpleNamespace(returncode=0, stdout='', stderr='')
                if '-show_frames' in args:
                    return SimpleNamespace(returncode=0,
                                           stdout=json.dumps({'frames': stamps}))
                return SimpleNamespace(returncode=0,
                                       stdout=json.dumps({'streams': [stream]}))

            with mock.patch.object(audit.subprocess, 'run', side_effect=probe):
                receipt = audit.decode(camera, expected_size=(1280, 720))
                self.assertEqual((receipt['frames'], receipt['width'],
                                  receipt['height'], receipt['fps']),
                                 (600, 1280, 720, 20))
                for field, wrong in (('nb_read_frames', '599'),
                                     ('width', 640),
                                     ('r_frame_rate', '19/1')):
                    original = stream[field]
                    stream[field] = wrong
                    with self.assertRaisesRegex(ValueError, 'frame, size or rate'):
                        audit.decode(camera, expected_size=(1280, 720))
                    stream[field] = original
                stamps[300]['best_effort_timestamp_time'] = str(300 / 20 + .1)
                with self.assertRaisesRegex(ValueError, 'presentation timebase differs'):
                    audit.decode(camera, expected_size=(1280, 720))
                stamps[300]['best_effort_timestamp_time'] = str(300 / 20)
                stamps[300]['best_effort_timestamp_time'] = 'nan'
                with self.assertRaisesRegex(ValueError, 'presentation timebase differs'):
                    audit.decode(camera, expected_size=(1280, 720))
                stamps[300]['best_effort_timestamp_time'] = str(300 / 20)

            def failed_pixels(args, **_kwargs):
                if args[0] == 'ffmpeg':
                    return SimpleNamespace(returncode=1, stdout='', stderr='corrupt frame')
                if '-show_frames' in args:
                    return SimpleNamespace(returncode=0,
                                           stdout=json.dumps({'frames': stamps}))
                return SimpleNamespace(returncode=0,
                                       stdout=json.dumps({'streams': [stream]}))

            with mock.patch.object(audit.subprocess, 'run', side_effect=failed_pixels):
                with self.assertRaisesRegex(ValueError, 'pixel decode failed'):
                    audit.decode(camera, expected_size=(1280, 720))
