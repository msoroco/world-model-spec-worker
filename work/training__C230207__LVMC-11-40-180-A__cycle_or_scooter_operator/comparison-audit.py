"""Independent source-bound comparison pre-audit for the two exact cases."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'native'))
from measure import measure
from delivery_audit import audit as delivery_audit

FIXED = ('street_name', 'west_boundary', 'east_boundary', 'sidewalk_xy_m',
         'sign_text', 'sign_id', 'rider_class', 'blueprint_id')
CAPTURE_FIXED = ('law_id', 'cell_id', 'actor', 'rate_hz', 'duration_s',
                 'cameras', 'requested_speed_mps', 'bicycle_blueprint_id')
CAMERAS = ({'name': 'overview', 'width': 1920, 'height': 1080},
           {'name': 'approach', 'width': 1280, 'height': 720},
           {'name': 'reference_corner', 'width': 1280, 'height': 720},
           {'name': 'driver_reference', 'width': 1280, 'height': 720})


def attempt_source(root, name):
    """Bind a saved comparison source to its own attempt directory."""
    root = Path(root).resolve()
    path = root / name
    resolved = path.resolve()
    if path.is_symlink() or root not in resolved.parents or not resolved.is_file():
        raise ValueError('comparison attempt-local source missing: ' + name)
    return resolved


def source_snapshot(paths):
    """Pin both source bytes and file identities during a comparison."""
    return [(str(Path(path).resolve()), Path(path).stat().st_dev,
             Path(path).stat().st_ino,
             hashlib.sha256(Path(path).read_bytes()).hexdigest())
            for path in paths]


def selected_candidate(config):
    """Bind a saved attempt to one exact source-hashed selected construction."""
    manifest = json.loads((HERE / 'execution-manifest.json').read_text())
    matches = [row for row in manifest['cases']
               if row.get('case_id') == config.get('case_id')]
    if len(matches) != 1:
        raise ValueError('comparison selected candidate case missing')
    case = matches[0]
    choices = [dict(id='primary', construction=case['construction'],
                    construction_sha256=case['construction_sha256']),
               *case.get('candidates', [])]
    matches = [row for row in choices if row.get('id') == config.get('candidate_id')]
    if len(matches) != 1:
        raise ValueError('comparison selected candidate ID missing')
    choice = matches[0]
    path = HERE / choice['construction']
    if (path.is_symlink() or not path.is_file() or
            hashlib.sha256(path.read_bytes()).hexdigest() != choice['construction_sha256']):
        raise ValueError('comparison selected construction source changed')
    construction = json.loads(path.read_text())
    expected = [json.loads(row['content']) for row in construction['files']
                if row['path'] == 'config.json']
    if len(expected) != 1 or config != expected[0]:
        raise ValueError('comparison saved config differs from selected candidate')
    return choice['id'], choice['construction_sha256']


def selected_captured_candidate(root, selected):
    """Bind the manifest choice to the construction sealed in this attempt."""
    construction = attempt_source(root, 'construction.json')
    seal = json.loads(attempt_source(root, 'capture-seal.json').read_text())
    construction_hash = hashlib.sha256(construction.read_bytes()).hexdigest()
    revision = seal.get('native_revision')
    if (seal.get('format') != 'worker-sealed-capture' or
            seal.get('provenance_kind') != 'native' or
            seal.get('diagnostic_fixture') is not False or
            not isinstance(revision, dict) or
            revision.get('construction_sha256') != construction_hash):
        raise ValueError('comparison captured construction seal differs')
    if construction_hash != selected[1]:
        raise ValueError('comparison captured construction differs from selected candidate')


def audit(walk_sources, ride_sources):
    paths = [Path(path) for sources in (walk_sources, ride_sources) for path in sources]
    original_snapshot = source_snapshot(paths)
    contexts = [json.loads(Path(sources[1]).read_text()) for sources in
                (walk_sources, ride_sources)]
    walk_context, ride_context = contexts
    if any(walk_context.get(key) != ride_context.get(key) for key in FIXED):
        raise ValueError('comparison fixed source condition differs')
    if (walk_context.get('controlled_behavior') != 'walk_cycle' or
            ride_context.get('controlled_behavior') != 'mounted_sidewalk'):
        raise ValueError('comparison deliberate behavior source missing')
    outputs = [measure(*sources) for sources in (walk_sources, ride_sources)]
    if source_snapshot(paths) != original_snapshot:
        raise ValueError('comparison saved source changed during measurement')
    walk, ride = outputs
    pose_rows = [[json.loads(line) for line in Path(sources[0]).read_text().splitlines()]
                 for sources in (walk_sources, ride_sources)]
    if source_snapshot(paths) != original_snapshot:
        raise ValueError('comparison saved source changed during comparison')
    start_separation_m = math.dist(pose_rows[0][0]['rider_xy_m'],
                                   pose_rows[1][0]['rider_xy_m'])
    if start_separation_m > 0.25:
        raise ValueError('comparison original bicycle start geometry differs')
    shared_approach_max_m = 0.0
    for frame, (walk_pose, ride_pose) in enumerate(zip(*pose_rows)):
        for key in ('rider_bbox_extent_xyz_m', 'rider_bbox_center_xyz_m'):
            values = (walk_pose.get(key), ride_pose.get(key))
            if (any(not isinstance(value, list) or len(value) != 3 or
                    any(type(v) not in (int, float) or not math.isfinite(v)
                        for v in value) for value in values) or
                    math.dist(*values) > .1):
                raise ValueError('comparison original bicycle footprint source differs')
        headings = (walk_pose.get('rider_yaw_deg'), ride_pose.get('rider_yaw_deg'))
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in headings):
            raise ValueError('comparison original bicycle heading source invalid')
        if frame < 80 and abs((headings[0] - headings[1] + 180) % 360 - 180) > 5:
            raise ValueError('comparison original shared approach heading differs')
        if frame >= 80:
            continue
        points = [row.get('rider_xy_m') for row in (walk_pose, ride_pose)]
        if any(not isinstance(point, list) or len(point) != 2 or
               any(type(value) not in (int, float) or not math.isfinite(value)
                   for value in point) for point in points):
            raise ValueError('comparison original shared approach source invalid')
        shared_approach_max_m = max(shared_approach_max_m, math.dist(*points))
    if shared_approach_max_m > 0.5:
        raise ValueError('comparison original shared approach differs')
    if walk['frames'] != ride['frames'] or walk['frames'] != 600:
        raise ValueError('comparison capture duration differs')
    if not walk['operator_cycle_association_source_complete']:
        raise ValueError('comparison walking operator association missing')
    if (walk['moving_sidewalk_frames'] <= 0 or
            ride['moving_sidewalk_frames'] <= 0 or
            walk['dismounted_moving_sidewalk_frames'] != walk['moving_sidewalk_frames'] or
            walk['mounted_moving_sidewalk_frames'] != 0 or
            ride['mounted_moving_sidewalk_frames'] != ride['moving_sidewalk_frames'] or
            ride['dismounted_moving_sidewalk_frames'] != 0):
        raise ValueError('comparison observed posture contrast differs')
    return {'format': 'worker-comparison-source-preaudit', 'passed': True,
            'physical_acceptance_claimed': False,
            'fixed_conditions': list(FIXED) + ['600 frames', '20 Hz', 'four synchronized cameras',
                                                'first 80 source-measured approach frames',
                                                'recorded bicycle bounding box extents and center offsets',
                                                'first 80 source-measured bicycle headings'],
            'deliberate_difference': 'walk_cycle versus mounted_sidewalk',
            'walk_mounted_moving_sidewalk_frames': walk['mounted_moving_sidewalk_frames'],
            'ride_mounted_moving_sidewalk_frames': ride['mounted_moving_sidewalk_frames'],
            'walk_operator_cycle_max_separation_m': walk['operator_cycle_separation_max_m'],
            'original_bicycle_start_separation_m': start_separation_m,
            'original_shared_approach_max_separation_m': shared_approach_max_m,
            'physical_review_required': True,
            'visual_posture_source_required': True,
            'geographic_identity_source_required': True}


def audit_pair_policy(walk_root, ride_root):
    """Check the exact controlled plan before physical delivery review."""
    roots = (Path(walk_root).resolve(), Path(ride_root).resolve())
    if roots[0] == roots[1]:
        raise ValueError('comparison requires independent original attempts')
    source_names = ('config.json', 'construction.json', 'capture-seal.json',
                    'restriction-context.json', 'bicycle-poses.jsonl',
                    'video_frames.jsonl')
    source_specs = [(root, name) for root in roots for name in source_names]
    policy_snapshot = source_snapshot([attempt_source(root, name)
                                       for root, name in source_specs])
    configs = [json.loads(attempt_source(root, 'config.json').read_text()) for root in roots]
    contexts = [json.loads(attempt_source(root, 'restriction-context.json').read_text())
                for root in roots]
    for i, config in enumerate(configs, start=1):
        if (config.get('case_id') != HERE.name + f'__controlled_{i}' or
                config.get('controlled_behavior') !=
                ('walk_cycle' if i == 1 else 'mounted_sidewalk')):
            raise ValueError('comparison exact controlled case differs')
        if (config.get('law_id'), config.get('cell_id'), config.get('actor')) != (
                'LVMC-11-40-180-A', 'C230207', 'cycle_or_scooter_operator'):
            raise ValueError('comparison frozen assignment scope differs')
        if (config.get('rate_hz') != 20 or config.get('duration_s') != 30 or
                config.get('cameras') != list(CAMERAS)):
            raise ValueError('comparison full camera and duration plan differs')
        if config.get('bicycle_blueprint_id') != contexts[i-1].get('blueprint_id'):
            raise ValueError('comparison selected bicycle and original actor differ')
    candidates = [selected_candidate(config) for config in configs]
    if candidates[0][0] != candidates[1][0]:
        raise ValueError('comparison fixed selected candidate differs')
    for root, selected in zip(roots, candidates):
        selected_captured_candidate(root, selected)
    if any(configs[0].get(key) != configs[1].get(key) for key in CAPTURE_FIXED):
        raise ValueError('comparison fixed capture policy differs')
    roads = [root / 'road.xodr' for root in roots]
    if any(path.exists() or path.is_symlink() for path in roads):
        if not all(path.exists() or path.is_symlink() for path in roads):
            raise ValueError('comparison paired saved road source missing')
        roads = [attempt_source(root, 'road.xodr') for root in roots]
        if (hashlib.sha256(roads[0].read_bytes()).digest() !=
                hashlib.sha256(roads[1].read_bytes()).digest()):
            raise ValueError('comparison fixed saved road differs')
    for key in ('native_sign_survey', 'native_sidewalk_survey',
                'sign_orientation', 'sign_x_m'):
        if (contexts[0].get(key) is None or contexts[1].get(key) is None or
                contexts[0][key] != contexts[1][key]):
            raise ValueError('comparison fixed Native survey differs: ' + key)
    paths = [(attempt_source(root, 'bicycle-poses.jsonl'),
              attempt_source(root, 'restriction-context.json'),
              attempt_source(root, 'video_frames.jsonl')) for root in roots]
    source_check = audit(*paths)
    if source_snapshot([attempt_source(root, name) for root, name in source_specs]) != policy_snapshot:
        raise ValueError('comparison saved source changed during policy review')
    return {'source_comparison': source_check,
            'fixed_selected_candidate_id': candidates[0][0],
            'selected_construction_sha256': [row[1] for row in candidates],
            'fixed_capture_policy_checked': True,
            'fixed_saved_road_checked': all(path.is_file() for path in roads),
            'fixed_native_survey_checked': True,
            'physical_acceptance_claimed': False}


def audit_reviewed(walk_root, ride_root):
    """Require both independent original delivery audits for final comparison."""
    policy = audit_pair_policy(walk_root, ride_root)
    roots = (Path(walk_root).resolve(), Path(ride_root).resolve())
    names = ('config.json', 'construction.json', 'capture-seal.json',
             'restriction-context.json', 'bicycle-poses.jsonl', 'video_frames.jsonl')
    source_specs = [(root, name) for root in roots for name in names]
    if all((root / 'road.xodr').exists() for root in roots):
        source_specs.extend((root, 'road.xodr') for root in roots)
    def source_state():
        return source_snapshot([attempt_source(root, name) for root, name in source_specs])
    policy_source_state = source_state()
    receipts = [delivery_audit(root, HERE.name + f'__controlled_{i}')
                for i, root in enumerate(roots, start=1)]
    if source_state() != policy_source_state:
        raise ValueError('comparison saved source changed during delivery review')
    if not all(row.get('passed') is True and row.get('native_executed') is True
               for row in receipts):
        raise ValueError('comparison original delivery review not accepted')
    return {'format': 'worker-c230207-reviewed-comparison-v1',
            'passed': True, 'case_ids': [row['case_id'] for row in receipts],
            'source_comparison': policy['source_comparison'],
            'delivery_review_sha256': [row['review_sha256'] for row in receipts],
            'original_video_sha256': [
                {name: video['sha256'] for name, video in row['video_decode'].items()}
                for row in receipts],
            'legal_verdict_claimed': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--walk-poses')
    parser.add_argument('--walk-context')
    parser.add_argument('--walk-frame-map')
    parser.add_argument('--ride-poses')
    parser.add_argument('--ride-context')
    parser.add_argument('--ride-frame-map')
    parser.add_argument('--walk-attempt')
    parser.add_argument('--ride-attempt')
    args = parser.parse_args()
    if args.walk_attempt or args.ride_attempt:
        if not args.walk_attempt or not args.ride_attempt:
            raise ValueError('both original attempts required')
        result = audit_reviewed(args.walk_attempt, args.ride_attempt)
    else:
        if any(value is None for value in (args.walk_poses, args.walk_context,
                args.walk_frame_map, args.ride_poses, args.ride_context,
                args.ride_frame_map)):
            raise ValueError('both source comparison triples required')
        result = audit(
            (args.walk_poses, args.walk_context, args.walk_frame_map),
            (args.ride_poses, args.ride_context, args.ride_frame_map))
    print(json.dumps(result, sort_keys=True))
