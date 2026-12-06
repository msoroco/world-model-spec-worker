"""Negative source tests for unselected electric individual delivery."""
import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from electric_delivery_audit import (check_original_motion,
                                     check_original_sidewalk_footprints,
                                     check_original_operator_motion,
                                     snapshot_electric_sources,
                                     verify_electric_source_snapshot, validate)

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / 'electric-alternative-plan.json').read_text())


def write_json(path, value):
    path.write_text(json.dumps(value, separators=(',', ':')) + '\n')


class ElectricDeliverySourceTest(unittest.TestCase):
    def actor_row(self, i, signal=True, pause=True):
        stopped = pause and 83 <= i < 110
        rider_progress = (82 if stopped else i - 27 if pause and i >= 110 else i)
        return {'video_frame': i, 'native_frame': i + 101, 'time_s': i / 20,
                'rider_id': 71, 'pedestrian_id': 72,
                'rider_device_blueprint': 'vehicle.source.ebike',
                'operator_actor_id': 73,
                'operator_blueprint_id': 'walker.pedestrian.0001',
                'operator_role_name': 'c230266_mounted_operator',
                'operator_parent_actor_id': 71,
                'operator_mount_source_sha256': self.mount_sha,
                'operator_xyz_m': [-10 + rider_progress * .07, -4.5, 2.0],
                'operator_bbox_extent_xyz_m': [.25, .2, .9],
                'operator_bbox_center_xyz_m': [0, 0, 0],
                'operator_yaw_deg': 0.0,
                'operator_velocity_xyz_mps': [0 if stopped else 1.4, 0, 0],
                'rider_xyz_m': [-10 + rider_progress * .07, -4.5, 1.0],
                'rider_yaw_deg': 0.0,
                'pedestrian_yaw_deg': 0.0,
                'pedestrian_xyz_m': [i * .04, -5.7, 1.0],
                'rider_bbox_extent_xyz_m': [.45, .3, .5],
                'rider_bbox_center_xyz_m': [0, 0, 0],
                'pedestrian_bbox_extent_xyz_m': [.35, .3, .9],
                'pedestrian_bbox_center_xyz_m': [0, 0, 0],
                'rider_velocity_xyz_mps': [0 if stopped else 1.4, 0, 0],
                'pedestrian_velocity_xyz_mps': [.8, 0, 0],
                'signal_request': signal and i == 80,
                'requested_speed_mps': 0.0 if pause and 80 <= i < 110 else 1.4,
                'pedestrian_requested_speed_mps': 0.8}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(
            prefix='c230266-electric-delivery-', dir=ROOT.parents[1] / '.runtime-work')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.case = PLAN['cases'][0]['case_id']
        (self.root / 'road.xodr').write_bytes(
            (ROOT / 'native/authored-road.xodr').read_bytes())
        write_json(self.root / 'sidewalk-map-readback.json', {
            'source_kind': 'original_native_map_readback', 'road_id': 1,
            'lane_id': -2, 'lane_type': 'Sidewalk',
            'waypoint_xyz_m': [0, -5, 0],
            'rider_device_class_verified': False,
            'municipal_applicability_verified': False})
        mount_source = self.root / 'reviewed-mount.json'
        mount_source.write_text('{"seat_anchor": [0, 0, 1]}\n')
        self.mount_sha = hashlib.sha256(mount_source.read_bytes()).hexdigest()
        self.evidence = {'source_kind': 'original_native_electric_device_binding',
                         'device_class_requested': 'electric_bicycle',
                         'blueprint_id': 'vehicle.source.ebike', 'actor_id': 71,
                         'operator_actor_id': 73,
                         'operator_blueprint_id': 'walker.pedestrian.0001',
                         'operator_parent_actor_id': 71,
                         'rider_mount_source_sha256': self.mount_sha,
                         'source_hashes': {}}
        self.config = {'case_id': self.case, 'device_class': 'electric_bicycle',
                       'selected_case_id': self.case,
                       'cell_id': 'C230266', 'law_id': 'LVMC-11-40-180-C',
                       'actor': 'cycle_or_scooter_operator',
                       'rate_hz': 20, 'duration_s': 30,
                       'cameras': json.loads((ROOT / 'config.json').read_text())['cameras'],
                       'source_bound_blueprint_id': 'vehicle.source.ebike',
                       'target_request': {'signal_requested': True,
                                          'pause_requested': True},
                       'signal_frame': 80, 'pause_window_frames': [80, 110],
                       'candidate_id': 'primary', 'rider_target_speed_mps': 1.4,
                       'pedestrian_target_speed_mps': 0.8, 'rider_start_x_m': -10}
        inventory_path = self.root / 'electric-source-inventory.json'
        write_json(inventory_path, {'assets': [
            {'device_class': kind,
             'rider_mount_source': str(mount_source),
             'rider_mount_sha256': self.mount_sha}
            for kind in ('electric_bicycle', 'electric_scooter')]})
        inventory_sha = hashlib.sha256(inventory_path.read_bytes()).hexdigest()
        review_path = self.root / 'electric-source-review.json'
        write_json(review_path, {'inventory_sha256': inventory_sha, 'classes': [
            {'device_class': kind,
             'source_sha256': {'rider_mount': self.mount_sha},
             'rider_mount': {'source_path': str(mount_source),
                             'source_sha256': self.mount_sha,
                             'locator': 'seat_anchor',
                             'offset_xyz_m': [0, 0, 1], 'yaw_deg': 0}}
            for kind in ('electric_bicycle', 'electric_scooter')]})
        self.config.update({
            'electric_source_inventory_path': str(inventory_path),
            'electric_source_inventory_sha256': inventory_sha,
            'electric_source_review_path': str(review_path),
            'electric_source_review_sha256': hashlib.sha256(review_path.read_bytes()).hexdigest()})
        for name in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
            path = self.root / (name + '.txt')
            path.write_text(name + ' source\n')
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.config[name + '_source'] = str(path)
            self.config[name + '_sha256'] = digest
            self.evidence['source_hashes'][name] = digest
        self.result = {'measured_values': {'rider_id': 71,
                                           'pedestrian_id': 72,
                                           'first_rider_pause_frame': 83,
                                           'first_footprint_overlap_frame': 370,
                                           'first_full_ahead_frame': 424,
                                           'first_microphone_pulse_window': 100,
                                           'first_microphone_pulse_video_frame_approx': 80},
                       'target_checks': [{
                           'requested': {'signal_requested': True,
                                         'pause_requested': True},
                           'measured': {'pause_observed': True,
                                        'audio_pulse_observed': True,
                                        'full_pass_frame': 424},
                           'matched': True}],
                       'electric_device_evidence': {
                           'blueprint_id': 'vehicle.source.ebike',
                           'source_hashes': dict(self.evidence['source_hashes'])}}
        self.review = {'electric_asset_class_reviewed': True,
                       'electric_type_reviewed': True,
                       'electric_motor_power_reviewed': True,
                       'rider_signal_playback_reviewed': True,
                       'rider_speaker_placement_reviewed': True,
                       'rider_speaker_device_sha256': '1' * 64,
                       'legal_verdict_claimed': False}
        write_json(self.root / 'pedestrian-microphone.json', {
            'source_kind': 'live_external_microphone',
            'device': 'hw:pedestrian-mic',
            'pedestrian_id': 72, 'pcm_path': 'pedestrian-microphone.s16le',
            'pcm_encoding': 'raw_s16le', 'sample_rate_hz': 8000, 'channels': 1,
            'start_monotonic_ns': 1, 'first_chunk_monotonic_ns': 500000000,
            'device_placement_verified': False})
        (self.root / 'pedestrian-microphone-frames.jsonl').write_text(''.join(
            json.dumps({'video_frame': i, 'native_frame': i + 101,
                        'monotonic_ns': 1000000000 + i * 50000000 +
                        (300000000 if i >= 80 else 0),
                        'pedestrian_id': 72}) + '\n' for i in range(600)))
        self.save()

    def save(self):
        pcm = bytearray(512000)
        if self.config['target_request']['signal_requested']:
            tone = (0, 7071, 10000, 7071, 0, -7071, -10000, -7071)
            pcm[100 * 800:101 * 800] = struct.pack('<' + 'h' * 400,
                                                   *(tone * 50))
        (self.root / 'pedestrian-microphone.s16le').write_bytes(pcm)
        microphone = json.loads((self.root / 'pedestrian-microphone.json').read_text())
        microphone['pcm_sha256'] = hashlib.sha256(pcm).hexdigest()
        microphone['pcm_bytes'] = len(pcm)
        write_json(self.root / 'pedestrian-microphone.json', microphone)
        write_json(self.root / 'config.json', self.config)
        write_json(self.root / 'result.json', self.result)
        write_json(self.root / 'electric-device-evidence.json', self.evidence)
        playback = []
        if self.config['target_request']['signal_requested']:
            playback = [{'source_kind': 'live_alsa_rider_signal_playback',
                         'video_frame': 80, 'native_frame': 181,
                         'rider_id': 71, 'blueprint_id': 'vehicle.source.ebike',
                         'speaker_device_sha256': '1' * 64,
                         'waveform': 'sine_1000_hz_0.25_s',
                         'ffmpeg_exit_code': 0,
                         'playback_started_monotonic_ns': 4_960_000_000,
                         'playback_finished_monotonic_ns': 5_260_000_000}]
        signal_path = self.root / 'rider-signal-playback.jsonl'
        signal_path.write_text(''.join(json.dumps(row) + '\n' for row in playback))
        self.review['rider_signal_playback_sha256'] = hashlib.sha256(
            signal_path.read_bytes()).hexdigest()
        self.review['electric_device_evidence_sha256'] = hashlib.sha256(
            (self.root / 'electric-device-evidence.json').read_bytes()).hexdigest()
        write_json(self.root / 'independent-sidewalk-review.json', self.review)
        (self.root / 'sidewalk-actors.jsonl').write_text(''.join(json.dumps(
            self.actor_row(i)) + '\n'
            for i in range(600)))

    def check(self):
        return validate(self.root, self.case, 'independent-sidewalk-review.json')

    def test_exact_source_binding(self):
        self.assertEqual(self.check()['device_class'], 'electric_bicycle')
        self.assertEqual(self.check()['blueprint_id'], 'vehicle.source.ebike')

    def test_microphone_pcm_is_pinned_for_delivery_audit(self):
        inventory_path = Path(self.config['electric_source_inventory_path'])
        inventory = json.loads(inventory_path.read_text())
        for asset in inventory['assets']:
            for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
                asset[prefix + '_source'] = self.config[prefix + '_source']
        write_json(inventory_path, inventory)
        review_path = Path(self.config['electric_source_review_path'])
        review = json.loads(review_path.read_text())
        for row in review['classes']:
            row['native_blueprint_registration'] = {
                'source': self.config['native_asset_source']}
        write_json(review_path, review)
        snapshot = snapshot_electric_sources(
            self.root, 'independent-sidewalk-review.json')
        pcm = self.root / 'pedestrian-microphone.s16le'
        self.assertIn(str(pcm), snapshot)
        pcm.write_bytes(pcm.read_bytes() + b'\x00\x00')
        with self.assertRaisesRegex(ValueError,
                                    'Original electric source changed during delivery audit'):
            verify_electric_source_snapshot(snapshot)
        pcm.write_bytes(pcm.read_bytes()[:-2])
        snapshot = snapshot_electric_sources(
            self.root, 'independent-sidewalk-review.json')
        alias = self.root / 'alternate-microphone.s16le'
        alias.write_bytes(pcm.read_bytes())
        pcm.unlink()
        pcm.symlink_to(alias)
        with self.assertRaisesRegex(ValueError,
                                    'Original electric source changed during delivery audit'):
            verify_electric_source_snapshot(snapshot)

    def test_rejects_duplicate_original_electric_source_fields(self):
        for filename, key, value in (
                ('config.json', 'duration_s', 30),
                ('electric-device-evidence.json', 'actor_id', 71),
                ('rider-signal-playback.jsonl', 'native_frame', 181),
                ('sidewalk-actors.jsonl', 'rider_id', 71)):
            with self.subTest(filename=filename):
                self.save()
                path = self.root / filename
                if filename == 'sidewalk-actors.jsonl':
                    lines = path.read_text().splitlines()
                    lines[90] = lines[90][:-1] + f',"{key}":{value}}}'
                    path.write_text('\n'.join(lines) + '\n')
                else:
                    content = path.read_text().strip()
                    path.write_text(content[:-1] + f',"{key}":{value}}}' + '\n')
                if filename == 'electric-device-evidence.json':
                    self.review['electric_device_evidence_sha256'] = hashlib.sha256(
                        path.read_bytes()).hexdigest()
                elif filename == 'rider-signal-playback.jsonl':
                    self.review['rider_signal_playback_sha256'] = hashlib.sha256(
                        path.read_bytes()).hexdigest()
                write_json(self.root / 'independent-sidewalk-review.json', self.review)
                with self.assertRaisesRegex(ValueError,
                                            'Duplicate original electric source field'):
                    self.check()

    def test_saved_capture_policy_rejects_shared_wrong_scope_or_camera(self):
        self.assertEqual(self.check()['device_class'], 'electric_bicycle')
        for key, value in (('law_id', 'CHANGED-LAW'), ('duration_s', 29),
                           ('rate_hz', 10), ('selected_case_id', 'another-case')):
            with self.subTest(key=key):
                original = self.config[key]
                self.config[key] = value
                self.save()
                with self.assertRaisesRegex(ValueError, 'saved capture plan differs'):
                    self.check()
                self.config[key] = original
        self.config['cameras'][0]['width'] = 64
        self.save()
        with self.assertRaisesRegex(ValueError, 'saved capture plan differs'):
            self.check()

    def test_rejects_original_actor_leaving_sidewalk(self):
        path = self.root / 'sidewalk-actors.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[100]['rider_bbox_extent_xyz_m'][1] = 1.6
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'rider footprint leaves authored sidewalk'):
            self.check()
        self.save()
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[100]['pedestrian_yaw_deg'] = 90.0
        rows[100]['pedestrian_bbox_extent_xyz_m'][0] = 1.5
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'pedestrian footprint leaves authored sidewalk'):
            self.check()

    def test_independent_footprint_rejects_small_overhang(self):
        rows = [self.actor_row(i) for i in range(600)]
        rows[100]['rider_xyz_m'][1] = -3.75
        with self.assertRaisesRegex(ValueError, 'rider footprint leaves authored sidewalk'):
            check_original_sidewalk_footprints(rows, self.root)

    def test_original_mounted_operator_footprint_stays_on_sidewalk(self):
        rows = [self.actor_row(i) for i in range(600)]
        check_original_sidewalk_footprints(rows, self.root)
        rows[100]['operator_bbox_center_xyz_m'] = [0, 1.0, 0]
        with self.assertRaisesRegex(ValueError, 'operator footprint leaves authored sidewalk'):
            check_original_sidewalk_footprints(rows, self.root)
        rows[100]['operator_bbox_center_xyz_m'] = [0, 0, 0]
        rows[100]['operator_yaw_deg'] = 90.0
        rows[100]['operator_bbox_extent_xyz_m'][0] = 1.1
        with self.assertRaisesRegex(ValueError, 'operator footprint leaves authored sidewalk'):
            check_original_sidewalk_footprints(rows, self.root)
        rows[100].pop('operator_bbox_center_xyz_m')
        with self.assertRaisesRegex(ValueError, 'footprint source missing: operator'):
            check_original_sidewalk_footprints(rows, self.root)

    def test_rejects_missing_original_sidewalk_heading(self):
        path = self.root / 'sidewalk-actors.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[100].pop('pedestrian_yaw_deg')
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'participant footprint missing'):
            self.check()

    def test_rejects_changed_original_sidewalk_road_and_lane(self):
        road = self.root / 'road.xodr'
        road.write_text(road.read_text().replace('a="3.0"', 'a="4.0"'))
        with self.assertRaisesRegex(ValueError, 'road differs from authored geometry'):
            self.check()
        road.write_bytes((ROOT / 'native/authored-road.xodr').read_bytes())
        readback = self.root / 'sidewalk-map-readback.json'
        data = json.loads(readback.read_text())
        data['lane_id'] = -1
        write_json(readback, data)
        with self.assertRaisesRegex(ValueError, 'Native sidewalk lane readback differs'):
            self.check()

    def test_rejects_native_sidewalk_waypoint_outside_recorded_road(self):
        path = self.root / 'sidewalk-map-readback.json'
        original = json.loads(path.read_text())
        for waypoint in (None, [2, -5, 0], [0, -3, 0],
                         [0, -7, 0], [0, -5, float('nan')]):
            with self.subTest(waypoint=waypoint):
                write_json(path, {**original, 'waypoint_xyz_m': waypoint})
                with self.assertRaisesRegex(ValueError, 'waypoint differs from road'):
                    self.check()

    def test_rejects_changed_original_road_identity_and_station(self):
        road = self.root / 'road.xodr'
        authored = road.read_text()
        for old, new in (
                ('name="C230266_road"', 'name="other_road"'),
                ('road id="1"', 'road id="2"'),
                ('road id="1" name="C230266_road" length="70"',
                 'road id="1" name="C230266_road" length="80"'),
                ('geometry s="0"', 'geometry s="1"'),
                ('laneOffset s="0"', 'laneOffset s="1"'),
                ('laneSection s="0"', 'laneSection s="1"')):
            with self.subTest(change=old):
                self.assertIn(old, authored)
                road.write_text(authored.replace(old, new, 1))
                with self.assertRaisesRegex(ValueError, 'road source invalid'):
                    self.check()

    def test_rejects_changed_original_lane_topology(self):
        road = self.root / 'road.xodr'
        authored = road.read_text()
        changes = (
            ('<left><lane id="1" type="driving"',
             '<left><lane id="1" type="sidewalk"'),
            ('<center><lane id="0" type="none"',
             '<center><lane id="0" type="driving"'),
            ('<right><lane id="-1" type="driving"',
             '<right><lane id="-1" type="sidewalk"'),
            ('</right>', '<lane id="-3" type="sidewalk"/></right>'),
            ('<left><lane id="1" type="driving" level="false"><width sOffset="0" a="3.5"',
             '<left><lane id="1" type="driving" level="false"><width sOffset="0" a="4.0"'),
        )
        for old, new in changes:
            with self.subTest(change=old):
                self.assertIn(old, authored)
                road.write_text(authored.replace(old, new, 1))
                with self.assertRaises(ValueError):
                    self.check()

    def test_rejects_missing_or_detached_mounted_operator(self):
        self.evidence.pop('operator_actor_id')
        self.save()
        with self.assertRaisesRegex(ValueError, 'mounted operator evidence missing'):
            self.check()
        self.evidence['operator_actor_id'] = 73
        path = self.root / 'sidewalk-actors.jsonl'
        self.save()
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[90]['operator_parent_actor_id'] = None
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'mounted operator frame readback differs'):
            self.check()

    def test_rejects_equal_valued_noninteger_actor_ids(self):
        path = self.root / 'sidewalk-actors.jsonl'
        for key, value, message in (
                ('rider_id', 71.0, 'actor readback incomplete or changed'),
                ('operator_actor_id', 73.0, 'mounted operator frame readback differs'),
                ('operator_parent_actor_id', 71.0,
                 'mounted operator frame readback differs')):
            with self.subTest(key=key):
                self.save()
                rows = [json.loads(line) for line in path.read_text().splitlines()]
                rows[90][key] = value
                path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                with self.assertRaisesRegex(ValueError, message):
                    self.check()
        self.evidence['operator_parent_actor_id'] = 71.0
        self.save()
        with self.assertRaisesRegex(ValueError, 'mounted operator evidence missing'):
            self.check()

    def test_rejects_operator_footprint_and_rigid_mount_drift(self):
        path = self.root / 'sidewalk-actors.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[90]['operator_bbox_extent_xyz_m'][0] = 0
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'footprint source missing: operator'):
            self.check()
        rows[90]['operator_bbox_extent_xyz_m'][0] = .25
        rows[90]['operator_xyz_m'][0] += 2
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'mounted operator pose differs'):
            self.check()

    def test_rejects_gradual_operator_drift_at_constant_heading(self):
        path = self.root / 'sidewalk-actors.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        for i in range(300, 600):
            rows[i]['operator_xyz_m'][0] += (i - 300) * 0.0015
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'mounted operator drift differs'):
            self.check()

    def test_rejects_initial_operator_offset_unbound_to_review(self):
        path = self.root / 'sidewalk-actors.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        for row in rows:
            row['operator_xyz_m'][0] += 0.4
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'mounted operator drift differs'):
            self.check()
        self.save()
        mount = self.root / 'reviewed-mount.json'
        mount.write_text('{"seat_anchor": [1, 0, 1]}\n')
        with self.assertRaisesRegex(ValueError, 'mounted operator source binding differs'):
            self.check()

    def test_saved_operator_velocity_matches_mounted_motion(self):
        rows = [self.actor_row(i) for i in range(600)]
        self.assertIsNone(check_original_operator_motion(rows))
        stopped = [dict(row) for row in rows]
        for row in stopped:
            row['operator_velocity_xyz_mps'] = [0, 0, 0]
        with self.assertRaisesRegex(ValueError, 'operator one-second motion differs'):
            check_original_operator_motion(stopped)
        (self.root / 'sidewalk-actors.jsonl').write_text(''.join(
            json.dumps(row) + '\n' for row in stopped))
        with self.assertRaisesRegex(ValueError, 'operator one-second motion differs'):
            self.check()
        jumped = [dict(row) for row in rows]
        jumped[300]['operator_xyz_m'] = [50, -4.5, 2]
        with self.assertRaisesRegex(ValueError, 'operator displacement inconsistent'):
            check_original_operator_motion(jumped)

    def test_fallback_speed_readback_and_start_binding(self):
        self.config['candidate_id'] = 'fallback1'
        self.config['rider_target_speed_mps'] = 1.7
        self.save()
        actor_path = self.root / 'sidewalk-actors.jsonl'
        rows = [json.loads(line) for line in actor_path.read_text().splitlines()]
        for row in rows:
            if row['requested_speed_mps'] != 0.0:
                row['requested_speed_mps'] = 1.7
        actor_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        self.assertEqual(self.check()['device_class'], 'electric_bicycle')
        rows[120]['requested_speed_mps'] = 1.4
        actor_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'source request differs'):
            self.check()
        rows[120]['requested_speed_mps'] = 1.7
        rows[0]['rider_xyz_m'][0] = -14
        actor_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'rider start differs'):
            self.check()
        self.config['rider_target_speed_mps'] = 1.4
        self.save()
        with self.assertRaisesRegex(ValueError, 'candidate behavior differs'):
            self.check()

    def test_fallback_pedestrian_request_readback(self):
        self.config['candidate_id'] = 'fallback2'
        self.config['pedestrian_target_speed_mps'] = 0.65
        self.save()
        actor_path = self.root / 'sidewalk-actors.jsonl'
        rows = [json.loads(line) for line in actor_path.read_text().splitlines()]
        for row in rows:
            row['pedestrian_requested_speed_mps'] = 0.65
        actor_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        self.assertEqual(self.check()['pedestrian_actor_id'], 72)
        for value in (0.8, None, True):
            with self.subTest(value=value):
                rows[120]['pedestrian_requested_speed_mps'] = value
                actor_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                with self.assertRaisesRegex(ValueError, 'pedestrian speed request differs'):
                    self.check()
        rows[120]['pedestrian_requested_speed_mps'] = 0.65
        actor_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        self.assertEqual(self.check()['pedestrian_actor_id'], 72)

    def test_original_participant_sidewalk_starts(self):
        actor_path = self.root / 'sidewalk-actors.jsonl'
        original = [json.loads(line) for line in actor_path.read_text().splitlines()]
        for actor, position, error in (
                ('rider', [-10, -3.5, 1.0], 'rider start differs'),
                ('pedestrian', [1.0, -5.7, 1.0], 'pedestrian start differs'),
                ('pedestrian', [0, -4.7, 1.0], 'pedestrian start differs')):
            with self.subTest(actor=actor, position=position):
                rows = [dict(row) for row in original]
                rows[0][actor + '_xyz_m'] = position
                actor_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                with self.assertRaisesRegex(ValueError, error):
                    self.check()

    def test_original_pedestrian_actor_matches_saved_microphone_participant(self):
        self.assertEqual(self.check()['pedestrian_actor_id'], 72)
        actor_path = self.root / 'sidewalk-actors.jsonl'
        rows = [json.loads(line) for line in actor_path.read_text().splitlines()]
        rows[200]['pedestrian_id'] = 999
        actor_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'pedestrian actor differs'):
            self.check()
        self.save()
        self.result['measured_values']['pedestrian_id'] = None
        write_json(self.root / 'result.json', self.result)
        with self.assertRaisesRegex(ValueError, 'pedestrian actor ID missing'):
            self.check()

    def test_rejects_changed_actor_and_source(self):
        self.result['measured_values']['rider_id'] = 72
        self.save()
        with self.assertRaisesRegex(ValueError, 'actor binding'):
            self.check()
        self.result['measured_values']['rider_id'] = 71
        self.save()
        (self.root / 'motor_power.txt').write_text('changed\n')
        with self.assertRaisesRegex(ValueError, 'motor_power'):
            self.check()

    def test_rejects_non_native_rider_actor_id(self):
        for actor_id in (True, 0, '71'):
            with self.subTest(actor_id=actor_id):
                self.evidence['actor_id'] = actor_id
                self.result['measured_values']['rider_id'] = actor_id
                self.save()
                with self.assertRaisesRegex(ValueError, 'rider Native actor ID missing'):
                    self.check()

    def test_rejects_missing_independent_review(self):
        self.review['electric_motor_power_reviewed'] = False
        self.save()
        with self.assertRaisesRegex(ValueError, 'review incomplete'):
            self.check()

    def test_rejects_relabel_and_incomplete_rows(self):
        self.config['device_class'] = 'electric_scooter'
        self.save()
        with self.assertRaisesRegex(ValueError, 'class or blueprint'):
            self.check()
        self.config['device_class'] = 'electric_bicycle'
        self.save()
        (self.root / 'sidewalk-actors.jsonl').write_text('{}\n')
        with self.assertRaisesRegex(ValueError, 'readback incomplete'):
            self.check()

    def test_rejects_changed_saved_signal_and_pause_request(self):
        rows = (self.root / 'sidewalk-actors.jsonl').read_text().splitlines()
        for frame, replacement in ((80, {'signal_request': False}),
                                   (85, {'requested_speed_mps': 1.4}),
                                   (110, {'requested_speed_mps': 0.0})):
            with self.subTest(frame=frame, replacement=replacement):
                changed = [json.loads(row) for row in rows]
                changed[frame].update(replacement)
                (self.root / 'sidewalk-actors.jsonl').write_text(''.join(
                    json.dumps(row) + '\n' for row in changed))
                with self.assertRaisesRegex(ValueError, 'source request differs'):
                    self.check()
        (self.root / 'sidewalk-actors.jsonl').write_text('\n'.join(rows) + '\n')
        self.config['signal_frame'] = None
        self.save()
        with self.assertRaisesRegex(ValueError, 'exact pending plan'):
            self.check()

    def test_each_planned_electric_request_has_exact_saved_rows(self):
        for planned in PLAN['cases']:
            with self.subTest(case=planned['case_id']):
                self.case = planned['case_id']
                self.config['case_id'] = self.case
                self.config['selected_case_id'] = self.case
                self.config['device_class'] = planned['device_class']
                self.evidence['device_class_requested'] = planned['device_class']
                self.config['target_request'] = {
                    'signal_requested': planned['requested_signal'],
                    'pause_requested': planned['requested_yield_pause']}
                self.config['signal_frame'] = 80 if planned['requested_signal'] else None
                self.config['pause_window_frames'] = (
                    [80, 110] if planned['requested_yield_pause'] else [0, 0])
                self.result['measured_values']['first_rider_pause_frame'] = (
                    83 if planned['requested_yield_pause'] else None)
                self.result['measured_values']['first_microphone_pulse_video_frame_approx'] = (
                    80 if planned['requested_signal'] else None)
                self.result['measured_values']['first_microphone_pulse_window'] = (
                    100 if planned['requested_signal'] else None)
                overlap, ahead = ((370, 424) if planned['requested_yield_pause']
                                  else (307, 360))
                self.result['measured_values']['first_footprint_overlap_frame'] = overlap
                self.result['measured_values']['first_full_ahead_frame'] = ahead
                self.result['target_checks'][0] = {
                    'requested': dict(self.config['target_request']),
                    'measured': {'pause_observed': planned['requested_yield_pause'],
                                 'audio_pulse_observed': planned['requested_signal'],
                                 'full_pass_frame': ahead},
                    'matched': True}
                self.save()
                (self.root / 'sidewalk-actors.jsonl').write_text(''.join(json.dumps(
                    self.actor_row(i, planned['requested_signal'],
                                   planned['requested_yield_pause'])) + '\n'
                    for i in range(600)))
                self.assertEqual(self.check()['case_id'], self.case)

    def test_rejects_missing_or_late_microphone_pulse(self):
        for pulse in (None, 350, 450, 601):
            with self.subTest(pulse=pulse):
                self.result['measured_values']['first_microphone_pulse_video_frame_approx'] = pulse
                write_json(self.root / 'result.json', self.result)
                with self.assertRaisesRegex(ValueError, 'audible signal not observed before overtaking'):
                    self.check()

    def test_rejects_saved_pass_different_from_native_footprints(self):
        self.result['measured_values']['first_footprint_overlap_frame'] = 371
        write_json(self.root / 'result.json', self.result)
        with self.assertRaisesRegex(ValueError, 'pass differs from original Native footprints'):
            self.check()

    def test_rejects_missing_or_changed_native_footprints(self):
        rows = [self.actor_row(i) for i in range(600)]
        rows[200].pop('pedestrian_bbox_extent_xyz_m')
        (self.root / 'sidewalk-actors.jsonl').write_text(''.join(
            json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'participant footprint missing'):
            self.check()

    def test_rejects_rehashed_silent_pcm_with_saved_signal(self):
        pcm = bytes(512000)
        (self.root / 'pedestrian-microphone.s16le').write_bytes(pcm)
        path = self.root / 'pedestrian-microphone.json'
        metadata = json.loads(path.read_text())
        metadata['pcm_sha256'] = hashlib.sha256(pcm).hexdigest()
        write_json(path, metadata)
        with self.assertRaisesRegex(ValueError, 'pulse differs from original PCM and clock'):
            self.check()

    def test_rejects_changed_microphone_clock_with_same_pcm(self):
        path = self.root / 'pedestrian-microphone.json'
        metadata = json.loads(path.read_text())
        metadata['first_chunk_monotonic_ns'] += 350000000
        write_json(path, metadata)
        with self.assertRaisesRegex(ValueError, 'pulse differs from original PCM and clock'):
            self.check()

    def test_rejects_silent_contrast_with_observed_pulse(self):
        planned = PLAN['cases'][1]
        self.case = planned['case_id']
        self.config['case_id'] = self.case
        self.config['selected_case_id'] = self.case
        self.config['target_request']['signal_requested'] = False
        self.config['signal_frame'] = None
        self.result['target_checks'][0]['requested']['signal_requested'] = False
        self.result['target_checks'][0]['measured']['audio_pulse_observed'] = False
        self.save()
        (self.root / 'sidewalk-actors.jsonl').write_text(''.join(json.dumps(
            self.actor_row(i, signal=False)) + '\n' for i in range(600)))
        with self.assertRaisesRegex(ValueError, 'no-signal contrast includes microphone pulse'):
            self.check()

    def test_rejects_saved_target_check_mismatch(self):
        self.result['target_checks'][0]['matched'] = False
        write_json(self.root / 'result.json', self.result)
        with self.assertRaisesRegex(ValueError, 'target check differs'):
            self.check()

    def test_rejects_missing_or_changed_original_rider_playback(self):
        path = self.root / 'rider-signal-playback.jsonl'
        path.write_text('')
        with self.assertRaisesRegex(ValueError, 'playback review missing'):
            self.check()
        self.save()
        row = json.loads(path.read_text())
        for changed in ({'native_frame': 182}, {'native_frame': 181.0},
                        {'video_frame': 80.0},
                        {'rider_id': 999}, {'rider_id': 71.0},
                        {'ffmpeg_exit_code': 1}, {'ffmpeg_exit_code': False},
                        {'playback_finished_monotonic_ns': 0}):
            with self.subTest(changed=changed):
                path.write_text(json.dumps({**row, **changed}) + '\n')
                self.review['rider_signal_playback_sha256'] = hashlib.sha256(
                    path.read_bytes()).hexdigest()
                write_json(self.root / 'independent-sidewalk-review.json', self.review)
                with self.assertRaisesRegex(ValueError, 'playback source differs'):
                    self.check()
        self.save()
        self.review['rider_signal_playback_reviewed'] = False
        write_json(self.root / 'independent-sidewalk-review.json', self.review)
        with self.assertRaisesRegex(ValueError, 'playback review missing'):
            self.check()

    def test_rejects_playback_outside_original_microphone_frame_interval(self):
        path = self.root / 'rider-signal-playback.jsonl'
        original = json.loads(path.read_text())
        for changed in ({'playback_started_monotonic_ns': 4_900_000_000},
                        {'playback_finished_monotonic_ns': 5_400_000_000}):
            with self.subTest(changed=changed):
                path.write_text(json.dumps({**original, **changed}) + '\n')
                self.review['rider_signal_playback_sha256'] = hashlib.sha256(
                    path.read_bytes()).hexdigest()
                write_json(self.root / 'independent-sidewalk-review.json', self.review)
                with self.assertRaisesRegex(ValueError, 'playback clock differs'):
                    self.check()

    def test_rejects_microphone_pulse_detached_from_live_playback(self):
        pcm_path = self.root / 'pedestrian-microphone.s16le'
        metadata_path = self.root / 'pedestrian-microphone.json'
        result_path = self.root / 'result.json'
        frame_rows = [json.loads(line) for line in
                      (self.root / 'pedestrian-microphone-frames.jsonl').read_text().splitlines()]
        for window in (40, 130):
            with self.subTest(window=window):
                pcm = bytearray(512000)
                pcm[window * 800:(window + 1) * 800] = struct.pack('<h', 10000) * 400
                pcm_path.write_bytes(pcm)
                metadata = json.loads(metadata_path.read_text())
                metadata['pcm_sha256'] = hashlib.sha256(pcm).hexdigest()
                write_json(metadata_path, metadata)
                pulse_ns = (metadata['first_chunk_monotonic_ns'] - 512_000_000 +
                            window * 50_000_000)
                pulse_frame = next((row['video_frame'] for row in frame_rows
                                    if row['monotonic_ns'] >= pulse_ns), 600)
                result = json.loads(result_path.read_text())
                result['measured_values']['first_microphone_pulse_window'] = window
                result['measured_values']['first_microphone_pulse_video_frame_approx'] = pulse_frame
                write_json(result_path, result)
                with self.assertRaisesRegex(ValueError, 'pulse differs from live rider playback clock'):
                    self.check()

    def test_rejects_loud_non_tonal_pcm_at_rider_playback(self):
        pcm_path = self.root / 'pedestrian-microphone.s16le'
        pcm = bytearray(pcm_path.read_bytes())
        pcm[100 * 800:101 * 800] = struct.pack('<h', 10000) * 400
        pcm_path.write_bytes(pcm)
        metadata_path = self.root / 'pedestrian-microphone.json'
        metadata = json.loads(metadata_path.read_text())
        metadata['pcm_sha256'] = hashlib.sha256(pcm).hexdigest()
        write_json(metadata_path, metadata)
        with self.assertRaisesRegex(ValueError, 'lacks rider 1000 Hz tone'):
            self.check()

    def test_rejects_rehashed_speaker_device_substitution(self):
        path = self.root / 'rider-signal-playback.jsonl'
        row = json.loads(path.read_text())
        path.write_text(json.dumps({**row, 'speaker_device_sha256': '2' * 64}) + '\n')
        self.review['rider_signal_playback_sha256'] = hashlib.sha256(
            path.read_bytes()).hexdigest()
        write_json(self.root / 'independent-sidewalk-review.json', self.review)
        with self.assertRaisesRegex(ValueError, 'speaker placement or device review differs'):
            self.check()
        self.save()
        self.review['rider_speaker_placement_reviewed'] = False
        write_json(self.root / 'independent-sidewalk-review.json', self.review)
        with self.assertRaisesRegex(ValueError, 'speaker placement or device review differs'):
            self.check()

    def test_rejects_playback_in_no_signal_case(self):
        planned = PLAN['cases'][1]
        self.case = planned['case_id']
        self.config['case_id'] = self.case
        self.config['selected_case_id'] = self.case
        self.config['target_request']['signal_requested'] = False
        self.config['signal_frame'] = None
        self.result['measured_values']['first_microphone_pulse_video_frame_approx'] = None
        self.result['measured_values']['first_microphone_pulse_window'] = None
        self.result['target_checks'][0]['requested']['signal_requested'] = False
        self.result['target_checks'][0]['measured']['audio_pulse_observed'] = False
        self.save()
        (self.root / 'sidewalk-actors.jsonl').write_text(''.join(json.dumps(
            self.actor_row(i, signal=False)) + '\n' for i in range(600)))
        self.assertEqual(self.check()['original_rider_signal_playback']['playback_rows'], 0)
        path = self.root / 'rider-signal-playback.jsonl'
        path.write_text('{"source_kind":"synthetic"}\n')
        self.review['rider_signal_playback_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        write_json(self.root / 'independent-sidewalk-review.json', self.review)
        with self.assertRaisesRegex(ValueError, 'playback count differs'):
            self.check()

    def test_rejects_synthetic_or_changed_original_microphone(self):
        path = self.root / 'pedestrian-microphone.json'
        original = json.loads(path.read_text())
        changed = dict(original, source_kind='synthetic_cpu')
        write_json(path, changed)
        with self.assertRaisesRegex(ValueError, 'not live raw PCM'):
            self.check()
        write_json(path, original)
        with (self.root / 'pedestrian-microphone.s16le').open('ab') as out:
            out.write(b'\x00\x00')
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            self.check()

    def test_rejects_microphone_clock_and_participant_mismatch(self):
        path = self.root / 'pedestrian-microphone-frames.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[120]['monotonic_ns'] = rows[119]['monotonic_ns']
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'not increasing'):
            self.check()
        rows[120]['monotonic_ns'] = 1000000000 + 120 * 50000000 + 300000000
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        metadata = self.root / 'pedestrian-microphone.json'
        changed = json.loads(metadata.read_text())
        changed['pedestrian_id'] = 999
        write_json(metadata, changed)
        with self.assertRaisesRegex(ValueError, '(participant or encoding differs|microphone participant binding differs)'):
            self.check()

    def test_rejects_microphone_frame_actor_mismatch(self):
        path = self.root / 'pedestrian-microphone-frames.jsonl'
        original = [json.loads(line) for line in path.read_text().splitlines()]
        for key, value in (('pedestrian_id', 999), ('native_frame', 999)):
            with self.subTest(key=key):
                rows = [dict(row) for row in original]
                rows[300][key] = value
                path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                with self.assertRaisesRegex(ValueError, 'microphone (frame participant or Native clock differs|Native frames are not increasing|participant binding differs)'):
                    self.check()

    def test_rejects_short_but_rehashed_original_microphone(self):
        pcm = bytes(80000)
        (self.root / 'pedestrian-microphone.s16le').write_bytes(pcm)
        path = self.root / 'pedestrian-microphone.json'
        metadata = json.loads(path.read_text())
        metadata['pcm_bytes'] = len(pcm)
        metadata['pcm_sha256'] = hashlib.sha256(pcm).hexdigest()
        write_json(path, metadata)
        with self.assertRaisesRegex(ValueError, 'shorter than 600 frames'):
            self.check()

    def test_rejects_pcm_ending_before_final_native_frame(self):
        pcm_path = self.root / 'pedestrian-microphone.s16le'
        pcm = pcm_path.read_bytes()[:480000]
        pcm_path.write_bytes(pcm)
        metadata_path = self.root / 'pedestrian-microphone.json'
        metadata = json.loads(metadata_path.read_text())
        metadata['pcm_bytes'] = len(pcm)
        metadata['pcm_sha256'] = hashlib.sha256(pcm).hexdigest()
        write_json(metadata_path, metadata)
        with self.assertRaisesRegex(ValueError, 'do not cover final Native frame'):
            self.check()

    def test_rejects_requested_pause_without_native_stop(self):
        rows = [self.actor_row(i, pause=False) for i in range(600)]
        (self.root / 'sidewalk-actors.jsonl').write_text(''.join(
            json.dumps(row) + '\n' for row in rows))
        self.result['measured_values']['first_rider_pause_frame'] = None
        self.result['measured_values']['first_footprint_overlap_frame'] = 307
        self.result['measured_values']['first_full_ahead_frame'] = 360
        write_json(self.root / 'result.json', self.result)
        with self.assertRaisesRegex(ValueError, 'not realized'):
            self.check()

    def test_rejects_claimed_pause_that_does_not_match_native_source(self):
        self.result['measured_values']['first_rider_pause_frame'] = 80
        write_json(self.root / 'result.json', self.result)
        with self.assertRaisesRegex(ValueError, 'differs from original Native motion'):
            self.check()

    def test_rejects_motion_during_zero_velocity_pause(self):
        rows = [self.actor_row(i) for i in range(600)]
        rows[90]['rider_xyz_m'][0] += 0.07
        (self.root / 'sidewalk-actors.jsonl').write_text(''.join(
            json.dumps(row) + '\n' for row in rows))
        with self.assertRaisesRegex(ValueError, 'moves during observed pause'):
            self.check()

    def test_rejects_native_time_gap_and_actor_teleports(self):
        original = [json.loads(row) for row in
                    (self.root / 'sidewalk-actors.jsonl').read_text().splitlines()]
        for frame, replacement, error in (
                (0, {'video_frame': False}, 'video frame source differs'),
                (225, {'video_frame': 225.0}, 'video frame source differs'),
                (225, {'native_frame': 999}, 'frame/time discontinuity'),
                (225, {'time_s': 900.0}, 'frame/time discontinuity'),
                (225, {'time_s': original[225]['time_s'] + 0.004},
                 'frame/time discontinuity'),
                (225, {'rider_xyz_m': [999, -4.5, 1.0]}, 'displacement inconsistent'),
                (225, {'pedestrian_xyz_m': [999, -5.7, 1.0]}, 'displacement inconsistent'),
                (225, {'rider_velocity_xyz_mps': [float('nan'), 0, 0]}, 'motion source missing')):
            with self.subTest(replacement=replacement):
                rows = [dict(row) for row in original]
                rows[frame].update(replacement)
                (self.root / 'sidewalk-actors.jsonl').write_text(''.join(
                    json.dumps(row) + '\n' for row in rows))
                with self.assertRaisesRegex(ValueError, error):
                    self.check()

    def test_rejects_sustained_actor_drift_with_plausible_adjacent_steps(self):
        original = [self.actor_row(i) for i in range(600)]
        self.assertEqual(check_original_motion(original), 83)
        for actor in ('rider', 'pedestrian'):
            with self.subTest(actor=actor):
                rows = [dict(row) for row in original]
                key = actor + '_xyz_m'
                for index in range(200, 600):
                    rows[index][key] = [original[index][key][0] -
                                        0.04 * (index - 200),
                                        *original[index][key][1:]]
                with self.assertRaisesRegex(ValueError, actor + ' one-second motion'):
                    check_original_motion(rows)


if __name__ == '__main__':
    unittest.main()
