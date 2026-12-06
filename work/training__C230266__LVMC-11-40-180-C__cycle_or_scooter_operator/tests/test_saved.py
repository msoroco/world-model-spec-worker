import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import measure_sidewalk
from measure_sidewalk import measure

NAMES=('overview','approach','reference_corner','driver_reference')
SCRATCH=Path(__file__).resolve().parents[3]/'.runtime-work'


def write_fixture(root, signal_frame=80, pause_requested=True):
    root=Path(root)
    actors=[];mapping=[];images=[];mic_frames=[]
    for i in range(600):
        time_s=i/20
        pause=pause_requested and 80<=i<110
        elapsed=time_s-(1.5 if i>=110 else max(0,time_s-4) if pause else 0)
        rx=-10+1.4*elapsed;px=.3*time_s
        frame=10000+i
        actors.append({'video_frame':i,'native_frame':frame,'time_s':time_s,
            'rider_id':17,'pedestrian_id':19,'device':'hw:pedestrian-mic',
            'mounted_operator_id':23,
            'mounted_operator_blueprint':'walker.pedestrian.0001',
            'mounted_operator_parent_actor_id':17,
            'mounted_operator_attachment_verified':True,
            'mounted_operator_mount_reviewed':False,
            'mounted_operator_xyz_m':[rx,-4.5,.8],
            'rider_xyz_m':[rx,-4.5,0], 'pedestrian_xyz_m':[px,-5.7,0],
            'rider_bbox_extent_xyz_m':[.45,.3,.5],
            'pedestrian_bbox_extent_xyz_m':[.35,.3,.9],
            'rider_bbox_center_xyz_m':[0.0,0.0,0.0],
            'pedestrian_bbox_center_xyz_m':[0.0,0.0,0.0],
            'rider_velocity_xyz_mps':[0 if pause else 1.4,0,0],
            'pedestrian_velocity_xyz_mps':[.3,0,0],
            'rider_yaw_deg':0.0,'pedestrian_yaw_deg':0.0})
        mapping.append({'video_frame':i,'native_frame':frame,'carla_frame':frame,'time_s':time_s,
            'camera_native_frames':{name:frame for name in NAMES}})
        mic_frames.append({'video_frame':i,'native_frame':frame,
                           'monotonic_ns':1_700_000_000+50_000_000*i,
                           'pedestrian_id':19})
        for name in NAMES:
            images.append({'video_frame':i,'native_frame':frame,'camera':name})
    for name,rows in (('sidewalk-actors.jsonl',actors),('video_frames.jsonl',mapping),
                      ('camera-frames.jsonl',images),('pedestrian-microphone-frames.jsonl',mic_frames)):
        (root/name).write_text(''.join(json.dumps(row)+'\n' for row in rows))
    raw=bytearray(30*8000*2)
    if signal_frame is not None:
        for sample in range(signal_frame*400,signal_frame*400+2000):
            struct.pack_into('<h',raw,sample*2,12000)
    pcm=root/'pedestrian-microphone.s16le';pcm.write_bytes(raw)
    metadata={'source_kind':'live_external_microphone','pcm_path':pcm.name,
              'pedestrian_id':19,'device':'hw:pedestrian-mic',
              'sample_rate_hz':8000,'channels':1,'pcm_sha256':hashlib.sha256(raw).hexdigest(),
              'pcm_bytes':len(raw),'start_monotonic_ns':1_000_000_000,
              'first_chunk_monotonic_ns':1_600_000_000,
              'device_placement_verified':False}
    (root/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')


class SavedSidewalkSource(unittest.TestCase):
    def test_camera_frame_ids_require_exact_integers(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root = Path(temp)
            write_fixture(root)
            path = root / 'video_frames.jsonl'
            original = path.read_text()
            for value in (True, 10001.0):
                rows = original.splitlines()
                row = json.loads(rows[1])
                row['camera_native_frames']['overview'] = value
                rows[1] = json.dumps(row)
                path.write_text('\n'.join(rows) + '\n')
                with self.subTest(value=value), self.assertRaisesRegex(
                        ValueError, 'camera continuity differs'):
                    measure(root)
            path.write_text(original)

    def test_microphone_source_remains_identical_during_measurement(self):
        scratch = Path(__file__).resolve().parents[3] / '.runtime-work'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as temp:
            root = Path(temp)
            write_fixture(root)
            original_validate = measure_sidewalk.validate_source

            def change_metadata(output, expected_frames):
                validated = original_validate(output, expected_frames)
                path = root / 'pedestrian-microphone.json'
                metadata = json.loads(path.read_text())
                metadata['device'] = 'changed-device'
                path.write_text(json.dumps(metadata) + '\n')
                return validated

            with patch('measure_sidewalk.validate_source', side_effect=change_metadata):
                with self.assertRaisesRegex(ValueError, 'metadata changed during measurement'):
                    measure(root)
            write_fixture(root)
            def change_frame_map(output, expected_frames):
                validated = original_validate(output, expected_frames)
                path = root / 'pedestrian-microphone-frames.jsonl'
                rows = path.read_text().splitlines()
                row = json.loads(rows[311])
                row['monotonic_ns'] += 1
                rows[311] = json.dumps(row)
                path.write_text('\n'.join(rows) + '\n')
                return validated

            with patch('measure_sidewalk.validate_source', side_effect=change_frame_map):
                with self.assertRaisesRegex(ValueError, 'frame map changed during measurement'):
                    measure(root)
            write_fixture(root)
            with patch('measure_sidewalk.load_pcm', return_value=bytes(30 * 8000 * 2)):
                with self.assertRaisesRegex(ValueError, 'bytes changed during measurement'):
                    measure(root)

    def test_ambiguous_saved_rows_and_noninteger_frames_rejected(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root = Path(temp)
            write_fixture(root)
            for name, duplicate in (
                    ('sidewalk-actors.jsonl', '"rider_id":999,'),
                    ('video_frames.jsonl', '"native_frame":999,'),
                    ('camera-frames.jsonl', '"camera":"other",')):
                path = root / name
                original = path.read_text()
                path.write_text(original.replace('{', '{' + duplicate, 1))
                with self.subTest(source=name), self.assertRaisesRegex(
                        ValueError, 'Duplicate saved sidewalk source field'):
                    measure(root)
                path.write_text(original)
            for name, index, field, bad_value, error in (
                    ('sidewalk-actors.jsonl', 0, 'video_frame', False,
                     'time join differs'),
                    ('video_frames.jsonl', 1, 'video_frame', True,
                     'time join differs'),
                    ('video_frames.jsonl', 1, 'carla_frame', 10002,
                     'time join differs'),
                    ('video_frames.jsonl', 1, 'carla_frame', 10001.0,
                     'time join differs'),
                    ('camera-frames.jsonl', 0, 'video_frame', 0.0,
                     'camera frame join differs'),
                    ('camera-frames.jsonl', 0, 'native_frame', 10000.0,
                     'camera frame join differs')):
                path = root / name
                original = path.read_text()
                rows = original.splitlines()
                row = json.loads(rows[index])
                row[field] = bad_value
                rows[index] = json.dumps(row)
                path.write_text('\n'.join(rows) + '\n')
                with self.subTest(source=name, field=field), self.assertRaisesRegex(
                        ValueError, error):
                    measure(root)
                path.write_text(original)

    def test_participant_actor_ids_require_exact_integers(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root = Path(temp)
            write_fixture(root)
            path = root / 'sidewalk-actors.jsonl'
            original = path.read_text()
            for index, field, bad_value, error in (
                    (0, 'rider_id', 17.0, 'participant identities'),
                    (311, 'pedestrian_id', 19.0, 'participant identities'),
                    (0, 'rider_id', True, 'participant identities'),
                    (311, 'mounted_operator_id', 23.0, 'operator attachment'),
                    (311, 'mounted_operator_parent_actor_id', 17.0,
                     'operator attachment')):
                rows = original.splitlines()
                row = json.loads(rows[index])
                row[field] = bad_value
                rows[index] = json.dumps(row)
                path.write_text('\n'.join(rows) + '\n')
                with self.subTest(index=index, field=field), self.assertRaisesRegex(
                        ValueError, error):
                    measure(root)
            path.write_text(original)

    def test_initial_stationary_frames_are_not_a_yield_pause(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            actors = Path(temp) / 'sidewalk-actors.jsonl'
            for requested, expected in ((False, None), (True, 80)):
                write_fixture(temp, pause_requested=requested)
                rows = [json.loads(line) for line in actors.read_text().splitlines()]
                for row in rows[:10]:
                    row['rider_velocity_xyz_mps'] = [0, 0, 0]
                actors.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                self.assertEqual(measure(temp)['first_rider_pause_frame'], expected)

    def test_original_frame_continuity_and_extent(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root=Path(temp)
            write_fixture(root)
            actors_path=root/'sidewalk-actors.jsonl'
            original=actors_path.read_text().splitlines()
            changed=list(original)
            row=json.loads(changed[311])
            row['rider_bbox_extent_xyz_m'][0]=-0.1
            changed[311]=json.dumps(row)
            actors_path.write_text('\n'.join(changed)+'\n')
            with self.assertRaisesRegex(ValueError,'participant extent invalid'):
                measure(root)
            actors_path.write_text('\n'.join(original)+'\n')
            paths=[root/name for name in ('sidewalk-actors.jsonl','video_frames.jsonl',
                                          'pedestrian-microphone-frames.jsonl')]
            for path in paths:
                rows=path.read_text().splitlines()
                for index in range(311,len(rows)):
                    row=json.loads(rows[index])
                    row['native_frame']+=1
                    if 'carla_frame' in row:
                        row['carla_frame']=row['native_frame']
                    if 'camera_native_frames' in row:
                        row['camera_native_frames']={name:row['native_frame']
                                                     for name in NAMES}
                    rows[index]=json.dumps(row)
                path.write_text('\n'.join(rows)+'\n')
            path=root/'camera-frames.jsonl'
            images=path.read_text().splitlines()
            for index in range(311*4,len(images)):
                row=json.loads(images[index])
                row['native_frame']+=1
                images[index]=json.dumps(row)
            path.write_text('\n'.join(images)+'\n')
            with self.assertRaisesRegex(ValueError,'frame/time/camera continuity differs'):
                measure(root)

    def test_original_microphone_participant_binding(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root=Path(temp)
            write_fixture(root)
            path=root/'pedestrian-microphone.json'
            metadata=json.loads(path.read_text())
            for changed in (dict(metadata, pedestrian_id=99),
                            {key:value for key,value in metadata.items()
                             if key!='pedestrian_id'}):
                path.write_text(json.dumps(changed)+'\n')
                with self.assertRaisesRegex(ValueError,
                                            'microphone participant binding differs'):
                    measure(root)

    def test_original_participant_motion_readback_rejects_nonfinite_rows(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            root=Path(temp)
            write_fixture(root)
            path=root/'sidewalk-actors.jsonl'
            original=path.read_text().splitlines()
            for field,value in (('pedestrian_velocity_xyz_mps',[float('inf'),0,0]),
                                ('pedestrian_velocity_xyz_mps',None),
                                ('rider_yaw_deg',float('nan')),
                                ('pedestrian_yaw_deg',float('inf'))):
                with self.subTest(field=field,value=value):
                    rows=list(original)
                    row=json.loads(rows[311])
                    row[field]=value
                    rows[311]=json.dumps(row)
                    path.write_text('\n'.join(rows)+'\n')
                    with self.assertRaisesRegex(ValueError,'participant motion readback missing'):
                        measure(root)

    def test_source_join_and_audio_order(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            write_fixture(temp)
            result=measure(temp)
            self.assertLess(result['first_microphone_pulse_video_frame_approx'],
                            result['first_footprint_overlap_frame']-20)
            self.assertTrue(result['pulse_precedes_overlap_with_engineering_margin'])
            self.assertIsNone(result['legal_right_of_way_verdict'])
            (Path(temp)/'pedestrian-microphone.json').unlink()
            with self.assertRaisesRegex(ValueError,'microphone'):
                measure(temp)

    def test_encoded_diagnostic_is_explicitly_not_original(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
            write_fixture(temp)
            root=Path(temp)
            metadata=json.loads((root/'pedestrian-microphone.json').read_text())
            pcm=root/metadata['pcm_path']
            encoded=root/'pedestrian-microphone.hex'
            encoded.write_text(pcm.read_bytes().hex()+'\n')
            pcm.unlink()
            metadata.update(source_kind='synthetic_cpu',
                            pcm_path=encoded.name,
                            pcm_encoding='hex_s16le_diagnostic')
            (root/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            self.assertEqual(measure(root)['source_kind'],'synthetic_cpu')
            for encoding in (None, 'raw_s16le'):
                metadata['pcm_encoding']=encoding
                (root/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
                with self.assertRaisesRegex(ValueError,'encoding must be explicit'):
                    measure(root)
            metadata['pcm_encoding']='hex_s16le_diagnostic'
            metadata['source_kind']='live_external_microphone'
            (root/'pedestrian-microphone.json').write_text(json.dumps(metadata)+'\n')
            with self.assertRaisesRegex(ValueError,'cannot claim original'):
                measure(root)


if __name__=='__main__':
    unittest.main()
