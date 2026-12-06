"""Independent electric walking/riding source comparison, before physical review."""
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'native'))
from electric_finalize import validate_electric_recording
from electric_delivery_audit import audit as electric_delivery_audit
from delivery_audit import SOURCES

CAMERAS = ({'name': 'overview', 'width': 1920, 'height': 1080},
           {'name': 'approach', 'width': 1280, 'height': 720},
           {'name': 'reference_corner', 'width': 1280, 'height': 720},
           {'name': 'driver_reference', 'width': 1280, 'height': 720})


def ordinary_pre_audit():
    spec = importlib.util.spec_from_file_location('ordinary_comparison_audit',
                                                  HERE / 'comparison-audit.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.audit


def attempt_source(root, name):
    """Keep each electric comparison input inside its own saved attempt."""
    root = Path(root).resolve()
    path = root / name
    resolved = path.resolve()
    if path.is_symlink() or root not in resolved.parents or not resolved.is_file():
        raise ValueError('Electric comparison attempt-local source missing: ' + name)
    return resolved


def strict_json(data):
    """Reject duplicate fields in saved electric comparison sources."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate electric comparison source field: ' + key)
            result[key] = value
        return result

    return json.loads(data, object_pairs_hook=unique_object)


def snapshot_attempt(root):
    """Pin the original bytes consumed by the electric comparison."""
    names = ('config.json', 'restriction-context.json', 'measurement-contract.json',
             'acquisition-provenance.json', 'bicycle-poses.jsonl', 'video_frames.jsonl')
    paths = [attempt_source(root, name) for name in names]
    road = Path(root) / 'road.xodr'
    if road.exists():
        paths.append(attempt_source(root, 'road.xodr'))
    provenance = strict_json(attempt_source(root, 'acquisition-provenance.json').read_text())
    if provenance.get('diagnostic_fixture') is False:
        paths.extend(attempt_source(root, name) for name in
                     ('trace.jsonl', 'result.json', 'capture-seal.json',
                      'fremont-original-review.json'))
        paths.extend(attempt_source(root, camera['name'] + '.mkv')
                     for camera in CAMERAS)
    config = strict_json(paths[0].read_text())
    review = config.get('electric_asset_review')
    root_text = config.get('electric_asset_source_root') or os.environ.get(
        'CARLA_ELECTRIC_ASSET_SOURCE_ROOT')
    if isinstance(review, dict) and isinstance(root_text, str):
        asset_root = Path(root_text).resolve()
        for ref in review.get('source_refs', []):
            relative = ref.get('path') if isinstance(ref, dict) else None
            if not isinstance(relative, str) or not relative:
                raise ValueError('Electric comparison asset source path missing')
            path = (asset_root / relative).resolve()
            if asset_root not in path.parents or not path.is_file():
                raise ValueError('Electric comparison asset source unavailable')
            paths.append(path)
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def snapshot_source_identities(snapshot):
    """Pin each saved source file, including identical-byte replacements."""
    return {name: (str(Path(name).resolve()), Path(name).stat().st_dev,
                   Path(name).stat().st_ino) for name in snapshot}


def verify_attempt_snapshot(snapshot, attempt_root=None, identities=None):
    attempt_root = Path(attempt_root).resolve() if attempt_root is not None else None
    for name, expected in snapshot.items():
        path = Path(name)
        if (attempt_root is not None and path.parent == attempt_root and path.is_symlink()) or \
                not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('Electric comparison saved source changed during audit: ' + name)
        if identities is not None and (str(path.resolve()), path.stat().st_dev,
                                       path.stat().st_ino) != tuple(identities[name]):
            raise ValueError('Electric comparison saved source identity changed during audit: ' + name)


def snapshot_asset_identities(root):
    """Pin reviewed asset path entries as well as their saved bytes."""
    config = strict_json(attempt_source(root, 'config.json').read_text())
    review = config.get('electric_asset_review')
    root_text = config.get('electric_asset_source_root') or os.environ.get(
        'CARLA_ELECTRIC_ASSET_SOURCE_ROOT')
    if not isinstance(review, dict) or not isinstance(root_text, str):
        return {}
    asset_root = Path(root_text)
    resolved_root = asset_root.resolve()
    identities = {}
    for ref in review.get('source_refs', []):
        relative = ref.get('path') if isinstance(ref, dict) else None
        if not isinstance(relative, str) or not relative:
            raise ValueError('Electric comparison asset source path missing')
        path = asset_root / relative
        resolved = path.resolve()
        if resolved_root not in resolved.parents or not path.is_file():
            raise ValueError('Electric comparison asset source unavailable')
        identities[str(path)] = asset_source_identity(path)
    return identities


def asset_source_identity(path):
    """Bind a reviewed link entry and its target through a source read."""
    path = Path(path)
    if not path.is_file():
        raise ValueError('Electric comparison reviewed asset target changed during audit: ' + str(path))
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    resolved = str(path.resolve())
    before_link, before_file = path.lstat(), path.stat()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    after_link, after_file = path.lstat(), path.stat()
    if (str(path.resolve()) != resolved or
            any(getattr(before_link, field) != getattr(after_link, field) or
                getattr(before_file, field) != getattr(after_file, field)
                for field in fields)):
        raise ValueError('Electric comparison reviewed asset target changed during audit: ' + str(path))
    return {'resolved': resolved, 'sha256': digest,
            'link': {field: getattr(after_link, field) for field in fields},
            'file': {field: getattr(after_file, field) for field in fields}}


def verify_asset_identities(identities):
    for name, expected in identities.items():
        path = Path(name)
        if asset_source_identity(path) != expected:
            raise ValueError('Electric comparison reviewed asset target changed during audit: ' + name)


def fixed_candidate_profile(binding):
    source = binding.get('candidate_source')
    if not isinstance(source, dict):
        return None
    return {key: source.get(key) for key in
            ('candidate_id', 'requested_speed_mps', 'cycle_start_x_m')}


def fixed_operator_approach(walk_attempt, ride_attempt):
    approaches = []
    for root in (walk_attempt, ride_attempt):
        path = attempt_source(root, 'bicycle-poses.jsonl')
        with path.open() as rows:
            poses = [strict_json(rows.readline()) for _ in range(80)]
        points = [pose.get('operator_xy_m') for pose in poses]
        if any(not isinstance(point, list) or len(point) != 2 or
               any(type(value) not in (int, float) or not math.isfinite(value)
                   for value in point) for point in points):
            raise ValueError('Electric comparison original operator approach source invalid')
        approaches.append(points)
    differences = [abs(walk[0] - ride[0]) for walk, ride in zip(*approaches)]
    lateral_offsets = [walk[1] - ride[1] for walk, ride in zip(*approaches)]
    lateral_drift = max(abs(offset - lateral_offsets[0]) for offset in lateral_offsets)
    if differences[0] > 0.25:
        raise ValueError('Electric comparison original operator start station differs')
    if max(differences) > 0.25:
        raise ValueError('Electric comparison original operator shared approach differs')
    if lateral_drift > 0.25:
        raise ValueError('Electric comparison original walking lateral offset drifts')
    return differences[0], max(differences), lateral_drift


def audit(walk_attempt, ride_attempt, machine_class):
    if machine_class not in {'electric_bicycle', 'electric_scooter'}:
        raise ValueError('Exact electric comparison class required')
    walk_attempt, ride_attempt = Path(walk_attempt).resolve(), Path(ride_attempt).resolve()
    if walk_attempt == ride_attempt:
        raise ValueError('Electric comparison requires independent attempts')
    input_snapshots = [snapshot_attempt(root) for root in (walk_attempt, ride_attempt)]
    source_identities = [snapshot_source_identities(snapshot)
                         for snapshot in input_snapshots]
    asset_identities = [snapshot_asset_identities(root) for root in
                        (walk_attempt, ride_attempt)]
    walk_binding = validate_electric_recording(walk_attempt)
    ride_binding = validate_electric_recording(ride_attempt)
    if walk_binding['machine_class'] != machine_class or ride_binding['machine_class'] != machine_class:
        raise ValueError('Electric comparison class source differs')
    if (walk_binding['blueprint_id'] != ride_binding['blueprint_id'] or
            walk_binding['review_sha256'] != ride_binding['review_sha256'] or
            walk_binding['review_source_sha256'] != ride_binding['review_source_sha256']):
        raise ValueError('Electric comparison fixed reviewed asset differs')
    candidate_profile = fixed_candidate_profile(walk_binding)
    if (candidate_profile is None or
            candidate_profile != fixed_candidate_profile(ride_binding)):
        raise ValueError('Electric comparison fixed candidate source differs')
    walk_context = strict_json(attempt_source(walk_attempt, 'restriction-context.json').read_text())
    ride_context = strict_json(attempt_source(ride_attempt, 'restriction-context.json').read_text())
    for key in ('native_sign_survey', 'native_sidewalk_survey', 'sign_orientation',
                'sidewalk_xy_m', 'street_name', 'west_boundary', 'east_boundary'):
        if walk_context.get(key) != ride_context.get(key):
            raise ValueError('Electric comparison fixed Native context differs: ' + key)
    walk_config = strict_json(attempt_source(walk_attempt, 'config.json').read_text())
    ride_config = strict_json(attempt_source(ride_attempt, 'config.json').read_text())
    for root, config, behavior in ((walk_attempt, walk_config, 'walk_cycle'),
                                   (ride_attempt, ride_config, 'mounted_sidewalk')):
        expected_id = HERE.name + '__' + machine_class + '_' + behavior
        if (config.get('case_id') != expected_id or
                config.get('machine_class') != machine_class or
                config.get('controlled_behavior') != behavior or
                (config.get('law_id'), config.get('cell_id'), config.get('actor')) !=
                ('LVMC-11-40-180-A', 'C230207', 'cycle_or_scooter_operator')):
            raise ValueError('Electric comparison exact authored case scope differs')
        if (config.get('rate_hz') != 20 or config.get('duration_s') != 30 or
                config.get('cameras') != list(CAMERAS)):
            raise ValueError('Electric comparison exact authored capture plan differs')
    provenance = [strict_json(attempt_source(root, 'acquisition-provenance.json').read_text())
                  for root in (walk_attempt, ride_attempt)]
    if provenance[0].get('diagnostic_fixture') != provenance[1].get('diagnostic_fixture'):
        raise ValueError('Electric comparison original and diagnostic sources mixed')
    road_paths = [root / 'road.xodr' for root in (walk_attempt, ride_attempt)]
    if provenance[0].get('diagnostic_fixture') is False or any(path.exists() for path in road_paths):
        if not all(path.is_file() for path in road_paths):
            raise ValueError('Electric comparison saved road source missing')
        road_paths = [attempt_source(root, 'road.xodr')
                      for root in (walk_attempt, ride_attempt)]
        road_hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in road_paths]
        if road_hashes[0] != road_hashes[1]:
            raise ValueError('Electric comparison fixed saved road differs')
    for key in ('law_id', 'cell_id', 'actor', 'rate_hz', 'duration_s',
                'cameras', 'requested_speed_mps', 'cycle_start_x_m'):
        if walk_config.get(key) != ride_config.get(key):
            raise ValueError('Electric comparison fixed capture policy differs: ' + key)
    def sources(root):
        return (attempt_source(root, 'bicycle-poses.jsonl'),
                attempt_source(root, 'restriction-context.json'),
                attempt_source(root, 'video_frames.jsonl'))
    (operator_start_difference, operator_approach_difference,
     operator_lateral_drift) = fixed_operator_approach(
        walk_attempt, ride_attempt)
    ordinary = ordinary_pre_audit()(sources(walk_attempt), sources(ride_attempt))
    for attempt, snapshot, identities in zip((walk_attempt, ride_attempt),
                                             input_snapshots, source_identities):
        verify_attempt_snapshot(snapshot, attempt, identities)
    for identities in asset_identities:
        verify_asset_identities(identities)
    return {**ordinary, 'format': 'worker-electric-comparison-source-preaudit-v1',
            'preaudit_only': True,
            'machine_class': machine_class,
            'comparison_id': machine_class + '_walk_versus_ride',
            'fixed_reviewed_asset_blueprint_id': walk_binding['blueprint_id'],
            'fixed_review_sha256': walk_binding['review_sha256'],
            'fixed_review_source_sha256': walk_binding['review_source_sha256'],
            'fixed_candidate_source': candidate_profile,
            'fixed_native_context_checked': True,
            'fixed_saved_road_checked': all(path.is_file() for path in road_paths),
            'fixed_capture_policy_checked': True,
            'original_operator_start_station_difference_m': operator_start_difference,
            'original_operator_shared_approach_max_station_difference_m':
                operator_approach_difference,
            'original_walking_lateral_offset_max_drift_m': operator_lateral_drift,
            'exact_authored_case_plan_checked': True,
            'diagnostic_fixture': provenance[0]['diagnostic_fixture'],
            'input_source_sha256': input_snapshots,
            'input_source_identity': source_identities,
            'input_asset_source_identity': asset_identities,
            'physical_acceptance_claimed': False,
            'legal_verdict_claimed': False}


def audit_reviewed(walk_attempt, ride_attempt, machine_class):
    """Require independent original delivery review on both compared attempts."""
    comparison = audit(walk_attempt, ride_attempt, machine_class)
    if comparison['diagnostic_fixture'] is not False:
        raise ValueError('Reviewed electric comparison requires original Native attempts')
    receipts = []
    for attempt, behavior in ((walk_attempt, 'walk_cycle'),
                              (ride_attempt, 'mounted_sidewalk')):
        case = HERE.name + '__' + machine_class + '_' + behavior
        receipt = electric_delivery_audit(attempt, case)
        binding = receipt.get('electric_asset_binding', {})
        if (receipt.get('passed') is not True or
                receipt.get('native_executed') is not True or
                receipt.get('case_id') != case or
                binding.get('blueprint_id') != comparison['fixed_reviewed_asset_blueprint_id'] or
                binding.get('review_sha256') != comparison['fixed_review_sha256'] or
                binding.get('review_source_sha256') != comparison['fixed_review_source_sha256']):
            raise ValueError('Reviewed electric comparison individual delivery missing')
        videos = receipt.get('video_decode', {})
        sources = receipt.get('source_sha256', {})
        pixel_binding = receipt.get('camera_pixel_binding', {})
        if (set(sources) != set(SOURCES) or
                any(not isinstance(value, str) or len(value) != 64
                    for value in sources.values())):
            raise ValueError('Reviewed electric comparison original source hashes missing')
        if (set(videos) != {row['name'] for row in CAMERAS} or
                any(not isinstance(videos[name].get('sha256'), str) or
                    len(videos[name]['sha256']) != 64 or
                    not isinstance(videos[name].get('first_frame_rgb_sha256'), str) or
                    len(videos[name]['first_frame_rgb_sha256']) != 64
                    for name in videos)):
            raise ValueError('Reviewed electric comparison original videos missing')
        if (not isinstance(pixel_binding, dict) or
                set(pixel_binding) != {row['name'] for row in CAMERAS} or
                any(not isinstance(pixel_binding[name], dict) or
                    pixel_binding[name].get('camera') != name or
                    pixel_binding[name].get('checked_frames') != 600 or
                    not isinstance(pixel_binding[name].get('acquisition_hashes_sha256'), str) or
                    len(pixel_binding[name]['acquisition_hashes_sha256']) != 64
                    for name in pixel_binding)):
            raise ValueError('Reviewed electric comparison full camera pixel binding missing')
        receipts.append(receipt)
    if (fixed_candidate_profile(receipts[0]) != comparison['fixed_candidate_source'] or
            fixed_candidate_profile(receipts[1]) != comparison['fixed_candidate_source']):
        raise ValueError('Reviewed electric comparison fixed candidate differs')
    source_identities = comparison.get('input_source_identity', [{}, {}])
    for attempt, snapshot, identities in zip((walk_attempt, ride_attempt),
                                             comparison['input_source_sha256'],
                                             source_identities):
        verify_attempt_snapshot(snapshot, attempt, identities or None)
    for identities in comparison.get('input_asset_source_identity', []):
        verify_asset_identities(identities)
    return {'format': 'worker-c230207-reviewed-electric-comparison-v1',
            'passed': True, 'preaudit_only': False, 'native_executed': True,
            'case_ids': [row['case_id'] for row in receipts],
            'source_comparison': comparison,
            'delivery_review_sha256': [row['review_sha256'] for row in receipts],
            'original_source_sha256': [row['source_sha256'] for row in receipts],
            'original_video_sha256': [
                {name: video['sha256'] for name, video in row['video_decode'].items()}
                for row in receipts],
            'first_frame_rgb_sha256': [
                {name: video['first_frame_rgb_sha256']
                 for name, video in row['video_decode'].items()}
                for row in receipts],
            'camera_pixel_binding': [row['camera_pixel_binding'] for row in receipts],
            'legal_verdict_claimed': False}


def audit_cli(walk_attempt, ride_attempt, machine_class, reviewed):
    if reviewed:
        return audit_reviewed(walk_attempt, ride_attempt, machine_class)
    receipt = audit(walk_attempt, ride_attempt, machine_class)
    if receipt['diagnostic_fixture'] is False:
        raise ValueError('Original electric comparison requires --reviewed')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--walk-attempt', required=True)
    parser.add_argument('--ride-attempt', required=True)
    parser.add_argument('--machine-class', required=True)
    parser.add_argument('--reviewed', action='store_true')
    args = parser.parse_args()
    print(json.dumps(audit_cli(args.walk_attempt, args.ride_attempt,
                              args.machine_class, args.reviewed), sort_keys=True))
