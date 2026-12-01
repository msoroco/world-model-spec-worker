"""CPU proof that original C177626-shaped rows join the separate entry audit."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
from bridge_entry_source import derive, verify_review
from entry_boundary import audit


def lines(rows):
    return ''.join(json.dumps(row, sort_keys=True) + '\n' for row in rows).encode()


def actor(identifier, x, y, speed, heading):
    vx, vy = (speed, 0) if heading == 'east' else (0, speed)
    return {'actor_id': identifier, 'blueprint_id': 'vehicle.tesla.model3',
            'center_xy_m': [x, y],
            'body_xy_m': [[x + dx, y + dy] for dx in (-.2, .2) for dy in (-.2, .2)],
            'velocity_xy_mps': [vx, vy], 'speed_mps': speed}


def source(root, name, data):
    path = root / name
    path.write_bytes(data)
    return {'path': name, 'citation': 'synthetic CPU source ' + name,
            'sha256': hashlib.sha256(data).hexdigest()}


def shift_actor(row, label, distance):
    item = row['actors'][label]
    item['center_xy_m'][0] += distance
    for point in item['body_xy_m']:
        point[0] += distance
    row['all_vehicle_bodies'][str(item['actor_id'])] = copy.deepcopy(item)


def shift_traffic(rows, index, distance):
    item = rows[index]['approaching_traffic'][0]
    item['center_xy_m'][0] += distance
    for point in item['body_xy_m']:
        point[0] += distance


def move_original_traffic_private(rows):
    item = rows[1]['actors']['approach_1']
    item['center_xy_m'][1] = -1
    for point in item['body_xy_m']:
        point[1] -= 3
    rows[1]['all_vehicle_bodies'][str(item['actor_id'])] = copy.deepcopy(item)


def move_bridged_traffic_private(rows):
    item = rows[201]['approaching_traffic'][0]
    item['center_xy_m'][1] = -1
    for point in item['body_xy_m']:
        point[1] -= 3


def stall_bridged_traffic(rows):
    first = rows[0]['approaching_traffic'][0]
    for row in rows[1:]:
        item = row['approaching_traffic'][0]
        item['center_xy_m'] = copy.deepcopy(first['center_xy_m'])
        item['body_xy_m'] = copy.deepcopy(first['body_xy_m'])


def move_bridged_center_without_body(rows):
    first = rows[0]['approaching_traffic'][0]
    for row in rows[1:]:
        item = row['approaching_traffic'][0]
        item['center_xy_m'] = copy.deepcopy(first['center_xy_m'])
        item['body_xy_m'] = copy.deepcopy(first['body_xy_m'])
    rows[1]['approaching_traffic'][0]['center_xy_m'][0] += .1


def main():
    with tempfile.TemporaryDirectory(prefix='c227853-bridge-',
                                     dir=Path(os.environ['TMPDIR']).resolve()) as name:
        root = Path(name)
        boundary = {'state': 'Nevada', 'boundary_kind': 'private_to_public_highway',
                    'point_xy_m': [0, 0], 'toward_public_highway_unit_xy': [0, 1]}
        sources = {'boundary': source(root, 'boundary.json', lines([boundary]))}
        for label in ('private_origin', 'public_highway'):
            sources[label] = source(root, label + '.txt',
                                   ('synthetic ' + label + '\n').encode())
        boundary_review = {
            'conclusion': 'undetermined', 'completed_native_frame': 101,
            'completed_time_s': 0, 'reviewer': 'synthetic CPU reviewer'}
        sources['pre_movement_review'] = source(root, 'review.json', lines([boundary_review]))
        manifest = {'format': 'nrs-484b-410-entry-boundary-v1', 'state': 'Nevada',
                    'boundary_coordinate_system': 'local_xy_m', 'sources': sources,
                    'review_conclusion': 'undetermined',
                    'review_completed_before_movement': True}
        actors, frames = [], []
        for index in range(600):
            y = -4 if index < 150 else min(1, -4 + (index - 149) * .1)
            native = 101 + index
            selected = {'ego': actor(1, 0, y, 0 if index < 150 else 2, 'north'),
                        'approach_1': actor(2, -5 + index * .1, 2, 2, 'east'),
                        'approach_2': actor(3, -9 + index * .1, 2, 2, 'east')}
            actors.append({'video_frame': index, 'native_frame': native,
                           'time_s': index / 20, 'actors': selected,
                           'all_vehicle_bodies': {str(a['actor_id']): a
                                                  for a in selected.values()}})
            frames.append({'video_frame': index, 'native_frame': native,
                           'time_s': index / 20,
                           'camera_native_frames': dict.fromkeys((
                               'overview', 'approach', 'reference_corner',
                               'driver_reference'), native)})
        def bridge(a, f):
            return derive(lines(a), lines(f), boundary['point_xy_m'],
                          boundary['toward_public_highway_unit_xy'])
        positive = bridge(actors, frames)
        assert positive['frame_count'] == 600 and positive['actor_ids'] == [1, 2, 3]
        review = {'case_id': 'training__C177626__NRS-484B-260__motor_vehicle_driver__probe_a',
                  'source_sha256': {'private-entry-actors.jsonl': positive['actor_source_sha256'],
                                    'video_frames.jsonl': positive['frame_map_source_sha256']}}
        source_binding = verify_review(lines([review]), positive)
        assert source_binding['source_case_id'] == review['case_id']
        assert positive['rows'][0]['ego_body_vertices_m'] == actors[0]['actors']['ego']['body_xy_m']
        assert positive['rows'][201]['approaching_traffic'][0]['body_xy_m'] == actors[201]['actors']['approach_1']['body_xy_m']
        assert not positive['rows'][149]['ego_moving'] and positive['rows'][150]['ego_moving']
        slow_actors = copy.deepcopy(actors)
        shift_actor(slow_actors[1], 'ego', .001)
        slow_actors[0]['actors']['ego']['speed_mps'] = .05
        slow_actors[0]['actors']['ego']['velocity_xy_mps'] = [.05, 0]
        slow_actors[1]['actors']['ego']['speed_mps'] = .05
        slow_actors[1]['actors']['ego']['velocity_xy_mps'] = [.05, 0]
        for index in (0, 1):
            slow_actors[index]['all_vehicle_bodies']['1'] = copy.deepcopy(slow_actors[index]['actors']['ego'])
        assert bridge(slow_actors, frames)['rows'][1]['ego_moving']
        (root / 'trace.jsonl').write_bytes(lines(positive['rows']))
        manifest['trace_sha256'] = hashlib.sha256((root / 'trace.jsonl').read_bytes()).hexdigest()
        boundary_review.update(trace_sha256=manifest['trace_sha256'],
                               boundary_sha256=sources['boundary']['sha256'])
        (root / 'review.json').write_bytes(lines([boundary_review]))
        sources['pre_movement_review']['sha256'] = hashlib.sha256((root / 'review.json').read_bytes()).hexdigest()
        (root / 'manifest.json').write_text(json.dumps(manifest) + '\n')
        audited = audit(root / 'manifest.json', root / 'trace.jsonl')
        assert audited['passed'] and 150 < audited['first_highway_frame'] < 250
        assert audited['traffic_actor_ids'] == [2, 3]
        assert audited['minimum_body_envelope_gap_m'] >= 0
        actors_path, frames_path = root / 'private-entry-actors.jsonl', root / 'video_frames.jsonl'
        review_path = root / 'private-entry-review.json'
        actors_path.write_bytes(lines(actors))
        frames_path.write_bytes(lines(frames))
        review_path.write_bytes(lines([review]))
        saved_script = Path(__file__).resolve().parent / 'native' / 'entry_saved_measure.py'
        def saved_command(manifest_path, review_file, output_file, original_attempt=None):
            command = [sys.executable, '-B', str(saved_script), '--actors', str(actors_path),
                    '--frame-map', str(frames_path), '--source-review', str(review_file),
                    '--boundary-manifest', str(manifest_path), '--output', str(output_file)]
            if original_attempt is not None:
                command += ['--original-attempt', str(original_attempt)]
            return command
        saved_path = root / 'saved-measure.json'
        saved_run = subprocess.run(saved_command(root / 'manifest.json', review_path, saved_path),
                                   text=True, capture_output=True)
        assert saved_run.returncode == 0, saved_run.stderr
        saved = json.loads(saved_path.read_text())
        assert saved['passed'] and saved['frame_count'] == 600
        assert saved['trace_sha256'] == manifest['trace_sha256']
        assert saved['source_case_id'] == review['case_id']
        assert not saved['supplemental_binding_authorized']
        missing_media = subprocess.run(saved_command(root / 'manifest.json', review_path,
                                          root / 'missing-media-output.json', root),
                                       text=True, capture_output=True)
        assert missing_media.returncode != 0 and 'provenance or seal missing' in missing_media.stderr
        changed_review = copy.deepcopy(review)
        changed_review['source_sha256']['private-entry-actors.jsonl'] = '0' * 64
        bad_review_path = root / 'bad-review.json'
        bad_review_path.write_bytes(lines([changed_review]))
        missing_review = subprocess.run(saved_command(root / 'manifest.json', bad_review_path,
                                                      root / 'bad-review-output.json'),
                                        text=True, capture_output=True)
        assert missing_review.returncode != 0 and 'source review' in missing_review.stderr
        changed_manifest = copy.deepcopy(manifest)
        changed_manifest['trace_sha256'] = '0' * 64
        bad_manifest_path = root / 'bad-manifest.json'
        bad_manifest_path.write_text(json.dumps(changed_manifest, sort_keys=True) + '\n')
        stale_trace = subprocess.run(saved_command(bad_manifest_path, review_path,
                                                   root / 'bad-trace-output.json'),
                                     text=True, capture_output=True)
        assert stale_trace.returncode != 0 and 'different original trace' in stale_trace.stderr
        mutations = {
            'missing_actor': lambda a, f: a[1]['actors'].pop('approach_2'),
            'missing_inventory': lambda a, f: a[1]['all_vehicle_bodies'].pop('3'),
            'changed_inventory': lambda a, f: a[1]['all_vehicle_bodies']['2'].update(speed_mps=9),
            'missing_body': lambda a, f: a[1]['actors']['ego'].pop('body_xy_m'),
            'changed_identity': lambda a, f: a[1]['actors']['ego'].update(actor_id=8),
            'speed_mismatch': lambda a, f: a[1]['actors']['ego'].update(speed_mps=8),
            'frame_map_changed': lambda a, f: f[1].update(native_frame=999),
            'camera_frame_changed': lambda a, f: f[1]['camera_native_frames'].update(overview=999),
            'time_changed': lambda a, f: f[1].update(time_s=9),
            'cadence_changed': lambda a, f: (a[1].update(time_s=9), f[1].update(time_s=9)),
            'row_missing': lambda a, f: a.pop(),
            'nonfinite_velocity': lambda a, f: a[1]['actors']['ego']['velocity_xy_mps'].__setitem__(0, float('nan')),
            'ego_center_outside_body': lambda a, f: a[1]['actors']['ego'].update(center_xy_m=[999, -4]),
            'traffic_center_outside_body': lambda a, f: a[1]['actors']['approach_1'].update(center_xy_m=[999, 2]),
            'traffic_body_collapsed': lambda a, f: a[1]['actors']['approach_2'].update(body_xy_m=[[0, 0]] * 4),
            'traffic_teleport': lambda a, f: shift_actor(a[201], 'approach_1', 20),
            'private_side_original_traffic': lambda a, f: move_original_traffic_private(a),
        }
        rejected = {}
        for label, mutate in mutations.items():
            a, f = copy.deepcopy(actors), copy.deepcopy(frames)
            mutate(a, f)
            try:
                bridge(a, f)
            except ValueError as error:
                rejected[label] = str(error)
            else:
                raise AssertionError(label + ' unexpectedly passed')
        for label, altered in (
                ('wrong_source_case', {**review, 'case_id': 'another-case'}),
                ('wrong_actor_hash', {**review, 'source_sha256': {
                    **review['source_sha256'], 'private-entry-actors.jsonl': '0' * 64}}),
                ('wrong_frame_hash', {**review, 'source_sha256': {
                    **review['source_sha256'], 'video_frames.jsonl': '0' * 64}})):
            try:
                verify_review(lines([altered]), positive)
            except ValueError as error:
                rejected[label] = str(error)
            else:
                raise AssertionError(label + ' unexpectedly passed')
        for label, change in (
                ('bridged_traffic_missing', lambda rows: rows[201]['approaching_traffic'].pop()),
                ('bridged_traffic_stale_frame', lambda rows: rows[201]['approaching_traffic'][0].update(native_frame=999)),
                ('bridged_traffic_identity_swap', lambda rows: rows[201]['approaching_traffic'][0].update(actor_id=99)),
                ('bridged_traffic_speed_changed', lambda rows: rows[201]['approaching_traffic'][0].update(speed_mps=99)),
                ('bridged_traffic_center_outside_body', lambda rows: rows[201]['approaching_traffic'][0].update(center_xy_m=[999, 2])),
                ('bridged_traffic_teleport', lambda rows: shift_traffic(rows, 201, 20)),
                ('bridged_traffic_moving_away', lambda rows: [
                    row['approaching_traffic'][0].update(velocity_xy_mps=[
                        -2 if row['approaching_traffic'][0]['center_xy_m'][0] < 0 else 2, 0])
                    for row in rows[:150]]),
                ('bridged_stalled_approaching_traffic', stall_bridged_traffic),
                ('bridged_center_moves_but_body_does_not', move_bridged_center_without_body),
                ('bridged_review_binds_other_trace', lambda rows: None),
                ('private_side_bridged_traffic', move_bridged_traffic_private),
                ('bridged_delayed_movement_flag', lambda rows: rows[150].update(ego_moving=False))):
            altered = copy.deepcopy(positive['rows'])
            change(altered)
            (root / 'trace.jsonl').write_bytes(lines(altered))
            manifest['trace_sha256'] = hashlib.sha256((root / 'trace.jsonl').read_bytes()).hexdigest()
            boundary_review['trace_sha256'] = ('0' * 64 if label == 'bridged_review_binds_other_trace'
                                                else manifest['trace_sha256'])
            (root / 'review.json').write_bytes(lines([boundary_review]))
            sources['pre_movement_review']['sha256'] = hashlib.sha256((root / 'review.json').read_bytes()).hexdigest()
            (root / 'manifest.json').write_text(json.dumps(manifest) + '\n')
            try:
                audit(root / 'manifest.json', root / 'trace.jsonl')
            except ValueError as error:
                rejected[label] = str(error)
            else:
                raise AssertionError(label + ' unexpectedly passed')
        print(json.dumps({'bridge_passed': True, 'entry_audit_passed': audited['passed'],
                          'saved_measure_passed': saved['passed'],
                          'saved_measure_negative_rejections': ['stale_source_review',
                              'stale_trace_binding', 'original_attempt_missing_media'],
                          'source_review_bound': source_binding['source_case_id'],
                          'bridge_source_hashes': {key: positive[key] for key in
                                                  ('actor_source_sha256', 'frame_map_source_sha256')},
                          'negative_rejections': rejected,
                          'synthetic_software_proof_only': True}, sort_keys=True))


if __name__ == '__main__':
    main()
