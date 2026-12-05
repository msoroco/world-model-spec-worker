"""Source-bound diagnostic saved exit pair; never original physical evidence."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'native'))
from exit_candidate import CAMERAS, FRAMES, measure, target
from exit_comparison import compare_facts
from exit_finalize import AUTHORITY
from exit_geometry import open_drive


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(rows):
    return ''.join(json.dumps(row, sort_keys=True) + '\n' for row in rows).encode()


def sources(mode, road):
    context = {'source_kind': 'synthetic_cpu', 'exit_mode': mode,
               'road_source_sha256': digest(road),
               'controlled_access_highway': True, 'device_official': True,
               'device_erected': True, 'device_indicates_exit': True,
               'highway_edge_y_m': -3.5,
               'indicated_exit_x_interval_m': [-1, 1]}
    authority = {'controlled_access_designation_sha256': digest(b'synthetic designation'),
                 'official_device_authority_sha256': digest(b'synthetic authority'),
                 'device_content_sha256': digest(b'synthetic indication'),
                 'device_erection_sha256': digest(b'synthetic erection'),
                 'exit_extent_source_sha256': digest(b'synthetic exit extent')}
    context.update(authority)
    poses, frames = [], []
    for index in range(FRAMES):
        request = target(mode, index)
        x, y = request['x_m'], request['y_m']
        native = index + 1000
        camera_frames = {name: native for name in CAMERAS}
        poses.append({'video_frame': index, 'native_frame': native,
                      'time_s': index / 20, 'vehicle_id': 37,
                      'center_xy_m': [x, y], 'footprint_half_width_m': 1,
                      'footprint_half_length_m': 2,
                      'footprint_m': {'min_x': x - 2, 'max_x': x + 2,
                                      'min_y': y - 1, 'max_y': y + 1},
                      'camera_native_frames': camera_frames})
        frames.append({'video_frame': index, 'native_frame': native,
                       'time_s': index / 20, 'camera_native_frames': camera_frames})
    return encoded(poses), encoded(frames), json.dumps(context, sort_keys=True).encode(), road


def reviewed_facts(mode, source):
    facts = measure(*source)
    facts['access_review_status'] = 'synthetic_diagnostic'
    facts['device_review_status'] = 'synthetic_diagnostic'
    facts['source_sha256'] = {'road.xodr': digest(source[3])}
    facts['source_sha256'].update({name: digest(('synthetic ' + name).encode())
                                   for name in AUTHORITY})
    facts['source_sha256']['overview.mkv'] = digest(
        ('synthetic camera placeholder ' + mode).encode())
    facts['device_visual_review'] = {
        'video_frame': 100, 'native_frame': 1100,
        'device_visible': True, 'exit_indication_visible': True,
        'overview_sha256': facts['source_sha256']['overview.mkv']}
    return facts


def main():
    road = open_drive().encode()
    indicated = sources('indicated_exit', road)
    outside = sources('outside_exit', road)
    first = reviewed_facts('indicated_exit', indicated)
    second = reviewed_facts('outside_exit', outside)
    comparison = compare_facts(first, second)
    negative = []
    for label, changed in (
            ('changed authored road', (indicated[0], indicated[1], indicated[2], road + b' ')),
            ('missing final frame', (indicated[0], b'\n'.join(indicated[1].splitlines()[:-1]) + b'\n', indicated[2], road)),
            ('altered camera frame join', (indicated[0], indicated[1].replace(b'"overview": 1100', b'"overview": 9999', 1), indicated[2], road))):
        try:
            measure(*changed)
        except ValueError as exc:
            negative.append({'source_change': label, 'rejected': str(exc)})
        else:
            raise AssertionError(label + ' accepted')
    changed_facts = dict(second)
    changed_facts['source_sha256'] = dict(second['source_sha256'], **{'road.xodr': '0' * 64})
    try:
        compare_facts(first, changed_facts)
    except ValueError as exc:
        negative.append({'source_change': 'mismatched pair road', 'rejected': str(exc)})
    else:
        raise AssertionError('mismatched pair road accepted')
    changed_facts = dict(second, fixed_exit_geometry=dict(
        second['fixed_exit_geometry'], highway_edge_y_m=-4.0))
    try:
        compare_facts(first, changed_facts)
    except ValueError as exc:
        negative.append({'source_change': 'mismatched reviewed highway edge',
                         'rejected': str(exc)})
    else:
        raise AssertionError('mismatched reviewed highway edge accepted')
    changed_facts = dict(second, exit_events=[dict(
        second['exit_events'][0], within_indicated_exit=True)])
    try:
        compare_facts(first, changed_facts)
    except ValueError as exc:
        negative.append({'source_change': 'false indicated exit classification',
                         'rejected': str(exc)})
    else:
        raise AssertionError('false indicated exit classification accepted')
    receipt = {'format': 'c62507-exit-saved-pair-diagnostic-v1',
               'selected_package_proof': False, 'source_kind': 'synthetic_cpu',
               'authored_road_sha256': digest(road),
               'media_status': 'synthetic frame joins only; separate full-decode proof exists',
               'cases': {mode: {'pose_sha256': facts['pose_sha256'],
                                'frame_map_sha256': facts['frame_map_sha256'],
                                'context_sha256': facts['context_sha256'],
                                'fixed_exit_geometry': facts['fixed_exit_geometry'],
                                'exit_event': facts['exit_events'][0],
                                'four_camera_joins': facts['four_camera_joins']}
                         for mode, facts in (('indicated_exit', first), ('outside_exit', second))},
               'comparison': comparison, 'negative_rejections': negative,
               'original_native_observed': False, 'official_authority_reviewed': False,
               'physical_or_legal_acceptance_claimed': False}
    (HERE / 'exit-saved-pair-proof.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print('two synthetic saved exits and pairwise comparison passed; six altered-source negatives rejected')


if __name__ == '__main__':
    main()
