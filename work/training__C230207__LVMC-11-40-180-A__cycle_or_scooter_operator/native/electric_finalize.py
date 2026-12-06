"""Recorded-only electric-device source gate before the sidewalk finalizer.

The original recording remains unmodified. Review evidence and Native actor
identity are checked again on the saved attempt before measurements are written.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil

from finalize import (finalize as finalize_sidewalk, required,
                      sidewalk_riding_observation as base_sidewalk_riding_observation,
                      SOURCES)
from electric_asset import review_digest, validate_review_sources
from electric_runner import mounted_operator_plan

CANDIDATE_PROFILES = {
    'primary': (2.3, -65.0),
    'fallback1': (1.8, -65.0),
    'fallback2': (2.7, -65.0),
    'fallback3': (2.3, -58.0),
}


def validate_candidate_config(config, native):
    fields = ('candidate_id', 'requested_speed_mps', 'cycle_start_x_m')
    present = [field in config for field in fields]
    if not any(present) and not native:
        return None
    if not all(present):
        raise ValueError('Saved electric candidate profile incomplete')
    candidate_id = config['candidate_id']
    expected = CANDIDATE_PROFILES.get(candidate_id)
    if expected is None:
        raise ValueError('Saved electric candidate ID unknown')
    actual = (config['requested_speed_mps'], config['cycle_start_x_m'])
    if (actual != expected or
            isinstance(config['requested_speed_mps'], bool) or
            isinstance(config['cycle_start_x_m'], bool)):
        raise ValueError('Saved electric candidate profile differs from authored construction')
    return {'candidate_id': candidate_id,
            'controlled_behavior': config['controlled_behavior'],
            'requested_speed_mps': expected[0], 'cycle_start_x_m': expected[1]}


def sidewalk_riding_observation(observed, config):
    """Expose the unchanged sidewalk measurement method for electric cases."""
    return base_sidewalk_riding_observation(observed, config)


def snapshot_finalization_sources(attempt):
    """Pin saved measurement inputs and reviewed asset bytes across finalization."""
    attempt = Path(attempt).resolve()
    names = ('config.json', 'restriction-context.json', 'measurement-contract.json',
             'acquisition-provenance.json', *SOURCES)
    paths = [required(attempt, name) for name in names]
    if any(attempt not in path.resolve().parents for path in paths):
        raise ValueError('Saved electric attempt source must be local to its attempt')
    config = json.loads(paths[0].read_bytes())
    review = config.get('electric_asset_review')
    root_text = config.get('electric_asset_source_root')
    if root_text is None:
        root_text = os.environ.get('CARLA_ELECTRIC_ASSET_SOURCE_ROOT')
    if not isinstance(root_text, str) or not Path(root_text).is_absolute():
        raise ValueError('Saved electric asset source root missing during finalization')
    source_root = Path(root_text)
    resolved_root = source_root.resolve()
    if not isinstance(review, dict) or not isinstance(review.get('source_refs'), list):
        raise ValueError('Saved electric asset review missing during finalization')
    for ref in review['source_refs']:
        relative = ref.get('path') if isinstance(ref, dict) else None
        if not isinstance(relative, str) or not relative:
            raise ValueError('Saved electric asset source path missing during finalization')
        path = source_root / relative
        resolved = path.resolve()
        if resolved_root not in resolved.parents or not path.is_file():
            raise ValueError('Saved electric asset source unavailable during finalization')
        paths.append(path)
    return {str(path): {'resolved': str(path.resolve()),
                        'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
            for path in paths}


def verify_finalization_sources(snapshot):
    for name, expected in snapshot.items():
        path = Path(name)
        if (not path.is_file() or str(path.resolve()) != expected['resolved'] or
                hashlib.sha256(path.read_bytes()).hexdigest() != expected['sha256']):
            raise ValueError('Electric saved source changed during finalization: ' + name)


def validate_electric_recording(attempt):
    attempt = Path(attempt).resolve()
    config = json.loads(required(attempt, 'config.json').read_text())
    context = json.loads(required(attempt, 'restriction-context.json').read_text())
    kind = config.get('machine_class')
    if kind not in {'electric_bicycle', 'electric_scooter'} or config.get('rider_class') != kind:
        raise ValueError('Exact electric class in saved config required')
    behavior = config.get('controlled_behavior')
    if (behavior not in {'walk_cycle', 'mounted_sidewalk'} or
            context.get('controlled_behavior') != behavior or
            context.get('rider_class') != kind):
        raise ValueError('Original electric context and selected behavior differ')
    review = config.get('electric_asset_review')
    root_text = config.get('electric_asset_source_root')
    if not isinstance(review, dict) or review.get('machine_class') != kind:
        raise ValueError('Saved electric asset review missing or changed')
    if root_text is None:
        root_text = os.environ.get('CARLA_ELECTRIC_ASSET_SOURCE_ROOT')
    if not isinstance(root_text, str) or not Path(root_text).is_absolute():
        raise ValueError('Saved electric asset source root or CARLA_ELECTRIC_ASSET_SOURCE_ROOT missing')
    root = Path(root_text).resolve()
    bound = context.get('electric_asset_binding')
    if not isinstance(bound, dict) or bound.get('machine_class') != kind or not bound.get('classification_review_bound'):
        raise ValueError('Original electric asset binding missing')
    if (bound.get('blueprint_id') != review.get('blueprint_id') or
            context.get('blueprint_id') != bound.get('blueprint_id')):
        raise ValueError('Saved electric blueprint and original binding differ')
    if bound.get('review_sha256') != review_digest(review):
        raise ValueError('Saved electric class review changed after Native acquisition')
    refs = review.get('source_refs')
    if not isinstance(refs, list) or not refs:
        raise ValueError('Original electric class source references missing')
    hashes = {}
    for ref in refs:
        relative = ref.get('path') if isinstance(ref, dict) else None
        if not isinstance(relative, str) or not relative:
            raise ValueError('Original electric asset source path missing')
        path = (root / relative).resolve()
        if root not in path.parents or not path.is_file():
            raise ValueError('Original electric asset source unavailable')
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != ref.get('sha256') or relative in hashes:
            raise ValueError('Original electric asset source changed')
        hashes[relative] = actual
    if hashes != bound.get('review_source_sha256'):
        raise ValueError('Original electric asset review source binding differs')
    provenance_path = attempt / 'acquisition-provenance.json'
    if not provenance_path.is_file():
        raise ValueError('Original electric acquisition provenance missing')
    provenance = json.loads(provenance_path.read_text())
    if (provenance.get('machine_class') != kind or
            provenance.get('controlled_behavior') != behavior or
            provenance.get('electric_asset_binding') != bound or
            provenance.get('case_id') != config.get('case_id')):
        raise ValueError('Original electric acquisition provenance binding differs')
    if provenance.get('diagnostic_fixture') is False:
        if provenance.get('provenance_kind') != 'native':
            raise ValueError('Original electric Native acquisition provenance missing')
        if (review.get('source_kind') != 'reviewed_native_asset' or
                review.get('classification_conclusion') != kind or
                not review.get('reviewer') or not review.get('review_date') or
                not review.get('power_source_evidence') or
                not review.get('device_geometry_evidence')):
            raise ValueError('Original Native electric class review missing')
        source_bound = validate_review_sources(kind, review, root)
        if (bound.get('live_blueprint_verified') is not True or
                type(bound.get('native_actor_id')) is not int or
                bound['native_actor_id'] <= 0 or
                bound.get('native_blueprint_registration') !=
                source_bound['native_blueprint_registration'] or
                bound.get('loadable_asset_source_ref') !=
                source_bound['loadable_asset_source_ref']):
            raise ValueError('Original Native live blueprint or asset source binding differs')
        if behavior == 'mounted_sidewalk':
            mount = mounted_operator_plan(review, bound, root)
            if (context.get('operator_mount_review') != mount or
                    context.get('operator_attachment_mode') != 'rigid_relative'):
                raise ValueError('Original electric rider mount review differs')
        expected_role = ('c230207_' +
                         ('mounted' if behavior == 'mounted_sidewalk' else 'dismounted') +
                         '_operator')
        if (not context.get('operator_actor_id') or
                context.get('operator_blueprint_id') != 'walker.pedestrian.0001' or
                context.get('operator_role_name') != expected_role):
            raise ValueError('Original electric operator actor source missing')
        if behavior == 'walk_cycle' and context.get('operator_attachment_mode') is not None:
            raise ValueError('Original electric walking operator attachment context differs')
    elif provenance.get('diagnostic_fixture') is not True or provenance.get('source') != 'synthetic_native_sample':
        raise ValueError('Electric acquisition source kind unknown')
    candidate = validate_candidate_config(config, provenance.get('diagnostic_fixture') is False)
    poses_path = attempt / 'bicycle-poses.jsonl'
    if not poses_path.is_file():
        raise ValueError('Original electric actor poses missing')
    count = 0
    for line in poses_path.read_text().splitlines():
        row = json.loads(line)
        if (row.get('machine_class') != kind or
                row.get('controlled_behavior') != behavior or
                row.get('electric_asset_blueprint_id') != bound['blueprint_id'] or
                row.get('rider_blueprint_id') != bound['blueprint_id'] or
                row.get('rider_actor_id') != bound.get('native_actor_id')):
            raise ValueError('Original electric pose and reviewed asset binding differ')
        if provenance.get('diagnostic_fixture') is False and (
                row.get('rider_role_name') != 'c230207_reviewed_electric_subject' or
                'rider_parent_actor_id' not in row or
                row['rider_parent_actor_id'] is not None):
            raise ValueError('Original electric device role or attachment source differs')
        if provenance.get('diagnostic_fixture') is False and (
                type(row.get('rider_yaw_deg')) not in (int, float) or
                not math.isfinite(row['rider_yaw_deg']) or
                not isinstance(row.get('device_bbox_extent_xyz_m'), list) or
                len(row['device_bbox_extent_xyz_m']) != 3 or
                any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0
                    for x in row['device_bbox_extent_xyz_m']) or
                not isinstance(row.get('device_bbox_center_xyz_m'), list) or
                len(row['device_bbox_center_xyz_m']) != 3 or
                any(type(x) not in (int, float) or not math.isfinite(x)
                    for x in row['device_bbox_center_xyz_m'])):
            raise ValueError('Original electric device footprint source missing')
        if provenance.get('diagnostic_fixture') is False and (
                row.get('operator_actor_id') != context['operator_actor_id'] or
                row.get('operator_blueprint_id') != context['operator_blueprint_id'] or
                row.get('operator_role_name') != context['operator_role_name'] or
                not isinstance(row.get('operator_xy_m'), list) or
                len(row['operator_xy_m']) != 2 or
                any(not isinstance(x, (int, float)) or isinstance(x, bool) or
                    not math.isfinite(x) for x in row['operator_xy_m']) or
                type(row.get('operator_z_m')) not in (int, float) or
                not math.isfinite(row['operator_z_m']) or
                type(row.get('rider_velocity_z_mps')) not in (int, float) or
                not math.isfinite(row['rider_velocity_z_mps']) or
                type(row.get('operator_velocity_z_mps')) not in (int, float) or
                not math.isfinite(row['operator_velocity_z_mps']) or
                not isinstance(row.get('operator_velocity_xy_mps'), list) or
                len(row['operator_velocity_xy_mps']) != 2 or
                any(type(x) not in (int, float) or not math.isfinite(x)
                    for x in row['operator_velocity_xy_mps']) or
                not isinstance(row.get('operator_bbox_extent_xyz_m'), list) or
                len(row['operator_bbox_extent_xyz_m']) != 3 or
                any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0
                    for x in row['operator_bbox_extent_xyz_m']) or
                not isinstance(row.get('operator_bbox_center_xyz_m'), list) or
                len(row['operator_bbox_center_xyz_m']) != 3 or
                any(type(x) not in (int, float) or not math.isfinite(x)
                    for x in row['operator_bbox_center_xyz_m']) or
                type(row.get('operator_yaw_deg')) not in (int, float) or
                not math.isfinite(row['operator_yaw_deg'])):
            raise ValueError('Original electric operator pose and actor join failed')
        if provenance.get('diagnostic_fixture') is False and behavior == 'mounted_sidewalk' and (
                row.get('operator_actor_id') == row.get('rider_actor_id') or
                row.get('operator_parent_actor_id') != row.get('rider_actor_id') or
                row.get('mounted_posture') != 'mounted' or
                row.get('operator_attachment_verified') is not True):
            raise ValueError('Original electric mounted operator attachment source differs')
        if provenance.get('diagnostic_fixture') is False and behavior == 'walk_cycle' and (
                row.get('operator_actor_id') == row.get('rider_actor_id') or
                row.get('operator_parent_actor_id') is not None or
                row.get('mounted_posture') != 'dismounted' or
                row.get('operator_attachment_verified') is not False):
            raise ValueError('Original electric walking operator attachment source differs')
        count += 1
    if count != 600:
        raise ValueError('Original electric 600-frame pose source missing')
    return {'machine_class': kind, 'blueprint_id': bound['blueprint_id'],
            'native_actor_id': bound['native_actor_id'],
            'operator_actor_id': context.get('operator_actor_id'),
            'operator_blueprint_id': context.get('operator_blueprint_id'),
            'operator_attachment_mode': context.get('operator_attachment_mode'),
            'review_sha256': bound['review_sha256'],
            'review_source_sha256': hashes,
            'acquisition_provenance_sha256': hashlib.sha256(provenance_path.read_bytes()).hexdigest(),
            'candidate_source': candidate,
            'original_class_pixels_verified': False,
            'physical_acceptance_claimed': False}


def finalize(attempt, output):
    sources = snapshot_finalization_sources(attempt)
    binding = validate_electric_recording(attempt)
    verify_finalization_sources(sources)
    attempt = Path(attempt)
    output = Path(output)
    result_path = attempt / 'result.json'
    observations = attempt / 'recorded-observations'
    existed = (output.exists(), result_path.exists(), observations.exists())

    def remove_new_derived_files():
        if not existed[0]:
            output.unlink(missing_ok=True)
        if not existed[1]:
            result_path.unlink(missing_ok=True)
        if not existed[2] and observations.is_dir() and not observations.is_symlink():
            shutil.rmtree(observations)

    try:
        report = finalize_sidewalk(attempt, output)
        verify_finalization_sources(sources)
        report['electric_asset_binding'] = binding
        output.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
        verify_finalization_sources(sources)
    except Exception:
        remove_new_derived_files()
        raise
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--attempt', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    print(json.dumps(finalize(args.attempt, args.output), sort_keys=True))
