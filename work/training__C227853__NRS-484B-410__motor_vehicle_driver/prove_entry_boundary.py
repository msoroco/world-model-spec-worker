"""CPU positive and damaging-source checks for the proposed entry branch."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
from entry_boundary import audit


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True) + '\n')


def body(x):
    return [[x + offset, y, z] for offset in (0.0, 0.4)
            for y in (-0.2, 0.2) for z in (0.0, 1.0)]


def shift_traffic(rows, index, distance):
    actor = rows[index]['approaching_traffic'][0]
    actor['center_xy_m'][0] += distance
    for point in actor['body_xy_m']:
        point[0] += distance


def move_traffic_private(rows):
    actor = rows[1]['approaching_traffic'][0]
    actor['center_xy_m'][0] = -1
    for point in actor['body_xy_m']:
        point[0] -= 4


def stall_traffic_before_movement(rows):
    first = rows[0]['approaching_traffic'][0]
    for row in rows[1:]:
        actor = row['approaching_traffic'][0]
        actor['center_xy_m'] = copy.deepcopy(first['center_xy_m'])
        actor['body_xy_m'] = copy.deepcopy(first['body_xy_m'])


def move_center_without_body(rows):
    first = rows[0]['approaching_traffic'][0]
    for row in rows[1:]:
        actor = row['approaching_traffic'][0]
        actor['center_xy_m'] = copy.deepcopy(first['center_xy_m'])
        actor['body_xy_m'] = copy.deepcopy(first['body_xy_m'])
    rows[1]['approaching_traffic'][0]['center_xy_m'][0] -= .1


def main():
    scratch = Path(os.environ['TMPDIR']).resolve()
    with tempfile.TemporaryDirectory(prefix='c227853-entry-', dir=scratch) as name:
        root = Path(name)
        review = {'conclusion': 'undetermined', 'completed_native_frame': 101,
                  'completed_time_s': 0.0, 'reviewer': 'synthetic CPU fixture reviewer'}
        sources = {}
        for label in ('private_origin', 'public_highway', 'boundary', 'pre_movement_review'):
            path = root / (label + '.txt')
            if label == 'boundary':
                write(path, {'state': 'Nevada', 'boundary_kind': 'private_to_public_highway',
                             'point_xy_m': [0, 0], 'toward_public_highway_unit_xy': [1, 0],
                             'diagnostic_fixture': True})
            elif label == 'pre_movement_review':
                write(path, review)
            else:
                path.write_text('Synthetic CPU-only ' + label + ' source; not physical authority.\n')
            sources[label] = {'path': path.name, 'citation': 'software fixture ' + label,
                              'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        manifest = {'format': 'nrs-484b-410-entry-boundary-v1', 'state': 'Nevada',
                    'boundary_coordinate_system': 'local_xy_m', 'sources': sources,
                    'review_conclusion': 'undetermined', 'review_completed_before_movement': True}
        trace = [{'frame': 0, 'native_frame': 101, 'time_s': 0.0,
                  'ego_origin_side': True, 'ego_highway_side': False, 'ego_moving': False,
                  'ego_boundary_signed_distance_m': -4.0,
                  'approaching_traffic_native_frame': 101},
                 {'frame': 1, 'native_frame': 102, 'time_s': 0.05,
                  'ego_origin_side': True, 'ego_highway_side': False, 'ego_moving': True,
                  'ego_boundary_signed_distance_m': -0.5,
                  'approaching_traffic_native_frame': 102},
                 {'frame': 2, 'native_frame': 103, 'time_s': 0.1,
                  'ego_origin_side': False, 'ego_highway_side': True, 'ego_moving': True,
                  'ego_boundary_signed_distance_m': 0.5,
                  'approaching_traffic_native_frame': 103}]
        trace.extend({**trace[2], 'frame': index, 'native_frame': 101 + index,
                      'time_s': index / 20, 'ego_moving': False,
                      'approaching_traffic_native_frame': 101 + index}
                     for index in range(3, 600))
        for row in trace:
            row['ego_body_vertices_m'] = body(row['ego_boundary_signed_distance_m'])
            row['approaching_traffic'] = [
                {'native_frame': row['native_frame'], 'actor_id': identifier,
                 'center_xy_m': [distance - min(row['frame'], 5) * .1, 1],
                 'body_xy_m': [[distance - min(row['frame'], 5) * .1 + dx, 1 + dy]
                               for dx in (-.2, .2) for dy in (-.2, .2)],
                 'velocity_xy_mps': [-2, 0], 'speed_mps': 2}
                for identifier, distance in ((2, 3), (3, 6))]
        mp, tp = root / 'manifest.json', root / 'trace.jsonl'
        tp.write_text(''.join(json.dumps(row, sort_keys=True) + '\n' for row in trace))
        manifest['trace_sha256'] = hashlib.sha256(tp.read_bytes()).hexdigest()
        review['trace_sha256'] = manifest['trace_sha256']
        review['boundary_sha256'] = sources['boundary']['sha256']
        review_path = root / 'pre_movement_review.txt'
        write(review_path, review)
        sources['pre_movement_review']['sha256'] = hashlib.sha256(review_path.read_bytes()).hexdigest()
        write(mp, manifest)
        positive = audit(mp, tp)
        assert set(positive['bound_sources']) == set(sources)
        positive['bound_sources'] = {label: item['sha256'] for label, item in sources.items()}
        failures = {}
        variants = {
            'missing_origin': ('manifest', lambda x: x['sources'].pop('private_origin')),
            'blank_boundary_citation': ('manifest', lambda x: x['sources']['boundary'].update(citation='  ')),
            'reused_independent_source': ('manifest', lambda x: x['sources'].update(
                public_highway=copy.deepcopy(x['sources']['private_origin']))),
            'stale_trace_binding': ('manifest', lambda x: x.update(trace_sha256='0' * 64)),
            'stale_boundary': ('manifest', lambda x: x['sources']['boundary'].update(sha256='0' * 64)),
            'late_review': ('manifest', lambda x: x.update(review_completed_before_movement=False)),
            'review_at_movement': ('review', lambda x: x.update(completed_native_frame=102)),
            'review_after_movement_time': ('review', lambda x: x.update(completed_time_s=0.1)),
            'review_conclusion_mismatch': ('review', lambda x: x.update(conclusion='reviewed_safe')),
            'review_boundary_mismatch': ('review', lambda x: x.update(boundary_sha256='0' * 64)),
            'review_trace_mismatch': ('review', lambda x: x.update(trace_sha256='0' * 64)),
            'reviewer_missing': ('review', lambda x: x.update(reviewer='')),
            'starts_highway': ('trace', lambda x: x[0].update(
                ego_origin_side=False, ego_highway_side=True,
                ego_boundary_signed_distance_m=0.5, ego_body_vertices_m=body(0.5))),
            'no_crossing': ('trace', lambda x: x[2].update(
                ego_origin_side=True, ego_highway_side=False,
                ego_boundary_signed_distance_m=-0.5, ego_body_vertices_m=body(-0.5))),
            'missing_traffic_join': ('trace', lambda x: [r.pop('approaching_traffic_native_frame') for r in x]),
            'partial_traffic_join': ('trace', lambda x: x[2].pop('approaching_traffic_native_frame')),
            'missing_traffic_body': ('trace', lambda x: x[2]['approaching_traffic'][0].pop('body_xy_m')),
            'changed_traffic_identity': ('trace', lambda x: x[2]['approaching_traffic'][0].update(actor_id=9)),
            'changed_traffic_time': ('trace', lambda x: x[2]['approaching_traffic'][0].update(native_frame=999)),
            'changed_traffic_velocity': ('trace', lambda x: x[2]['approaching_traffic'][0].update(speed_mps=99)),
            'traffic_moving_away_before_entry': ('trace', lambda x: x[0]['approaching_traffic'][0].update(
                velocity_xy_mps=[2, 0])),
            'stalled_traffic_with_approach_velocity': ('trace', stall_traffic_before_movement),
            'center_moves_but_body_does_not': ('trace', move_center_without_body),
            'traffic_center_outside_body': ('trace', lambda x: x[2]['approaching_traffic'][0].update(center_xy_m=[999, 1])),
            'traffic_body_collapsed': ('trace', lambda x: x[2]['approaching_traffic'][0].update(body_xy_m=[[3, 1]] * 4)),
            'traffic_teleport': ('trace', lambda x: shift_traffic(x, 2, 20)),
            'private_side_traffic': ('trace', move_traffic_private),
            'bad_time': ('trace', lambda x: x[2].update(time_s=0.04)),
            'missing_last_frame': ('trace', lambda x: x.pop()),
            'skipped_native_frame': ('trace', lambda x: x[300].update(native_frame=999)),
            'nonfinite_time': ('trace', lambda x: x[2].update(time_s=float('nan'))),
            'missing_movement_observation': ('trace', lambda x: x[1].pop('ego_moving')),
            'delayed_movement_flag': ('trace', lambda x: x[1].update(ego_moving=False)),
            'false_initial_movement': ('trace', lambda x: x[0].update(ego_moving=True)),
            'side_distance_mismatch': ('trace', lambda x: x[2].update(ego_boundary_signed_distance_m=-0.5)),
            'return_off_highway': ('trace', lambda x: x[-1].update(
                ego_origin_side=True, ego_highway_side=False, ego_moving=True,
                ego_boundary_signed_distance_m=-0.5,
                ego_body_vertices_m=body(-0.5))),
            'missing_body': ('trace', lambda x: x[2].pop('ego_body_vertices_m')),
            'changed_body': ('trace', lambda x: x[2]['ego_body_vertices_m'][0].__setitem__(0, -1.0)),
            'changed_origin_side': ('trace', lambda x: x[0].update(ego_origin_side=False)),
        }
        for label, (target, mutate) in variants.items():
            m, t, rv = copy.deepcopy(manifest), copy.deepcopy(trace), copy.deepcopy(review)
            mutate(m if target == 'manifest' else t if target == 'trace' else rv)
            review_path = root / 'pre_movement_review.txt'
            tp.write_text(''.join(json.dumps(row, sort_keys=True) + '\n' for row in t))
            if label != 'stale_trace_binding':
                m['trace_sha256'] = hashlib.sha256(tp.read_bytes()).hexdigest()
            if label != 'review_trace_mismatch':
                rv['trace_sha256'] = m['trace_sha256']
            if label != 'review_boundary_mismatch':
                rv['boundary_sha256'] = sources['boundary']['sha256']
            write(review_path, rv)
            m['sources']['pre_movement_review']['sha256'] = hashlib.sha256(review_path.read_bytes()).hexdigest()
            write(mp, m)
            try:
                audit(mp, tp)
            except ValueError as error:
                failures[label] = str(error)
            else:
                raise AssertionError(label + ' unexpectedly passed')
        print(json.dumps({'positive': positive, 'negative_rejections': failures,
                          'diagnostic_only': True}, sort_keys=True))


if __name__ == '__main__':
    main()
