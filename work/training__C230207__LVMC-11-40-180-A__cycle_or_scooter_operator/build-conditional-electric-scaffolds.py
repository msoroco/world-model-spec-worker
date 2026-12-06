"""Materialize four unselected electric-device Native CPU construction bundles.

These bundles contain no real electric asset or review. Their offline proof checks
code closure and missing-source rejection; it cannot establish delivery readiness.
"""
import hashlib
import json
from pathlib import Path
import stat
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ASSIGNMENT = HERE.name
TEMPLATE = HERE / 'draft-mounted-sidewalk/walk_cycle/primary/construction.json'
OUT = HERE / 'conditional-electric-scaffolds'
CLASSES = ('electric_bicycle', 'electric_scooter')
BEHAVIORS = ('walk_cycle', 'mounted_sidewalk')
FALLBACKS = (
    ('fallback1', 1.8, -65, 'original approach overshoots the sidewalk restriction'),
    ('fallback2', 2.7, -65, 'original approach does not reach the restriction within 600 frames'),
    ('fallback3', 2.3, -58, 'original starting position leaves the restriction outside the review window'),
)
SOURCES = ('geometry.py', 'electric_asset.py', 'electric_runner.py',
           'electric_source_preflight.py', 'electric_case_plan.py',
           'measure.py', 'finalize.py', 'electric_finalize.py',
           'delivery_audit.py', 'electric_delivery_audit.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def content_digest(content):
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def strict_json(data):
    """Reject ambiguous construction fields, including nested config fields."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate conditional construction source field: ' + key)
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError('Nonfinite conditional construction source number: ' + value)

    return json.loads(data, object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def source_identity(path):
    path = Path(path)
    before_link = path.lstat()
    before = path.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('Conditional construction source is not a regular file')
    data = path.read_bytes()
    after_link = path.lstat()
    after = path.stat()
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    if (tuple(getattr(before_link, field) for field in fields) !=
            tuple(getattr(after_link, field) for field in fields) or
            tuple(getattr(before, field) for field in fields) !=
            tuple(getattr(after, field) for field in fields)):
        raise ValueError('Conditional construction source changed during read')
    return (str(path.resolve()), hashlib.sha256(data).hexdigest(),
            tuple(getattr(after_link, field) for field in fields),
            tuple(getattr(after, field) for field in fields))


def construction_sources():
    return [HERE / 'build-conditional-electric-scaffolds.py', TEMPLATE,
            *(HERE / 'native' / name for name in SOURCES)]


def verify_sources(snapshot):
    if [source_identity(path) for path in construction_sources()] != snapshot:
        raise ValueError('Conditional construction source changed during build')


TEST_SOURCE = '''"""Offline closure and missing reviewed electric source checks."""
import json
from pathlib import Path
import unittest

from electric_asset import validate_review_sources
from runner import check, electric_config, behavior_plan, validate_camera_plan, verify_capture_end


class ConditionalScaffold(unittest.TestCase):
    def test_native_geometry_and_source_gate(self):
        config = json.loads(Path('config.json').read_text())
        self.assertEqual(check()['frames'], 600)
        self.assertEqual(len(check()['cameras']), 4)
        self.assertEqual(len(validate_camera_plan(config)), 4)
        self.assertFalse(config['selected_for_delivery'])
        plan = behavior_plan(config['controlled_behavior'],
                             config['requested_speed_mps'], config['cycle_start_x_m'])
        self.assertEqual(plan['target_speed_mps'], config['requested_speed_mps'])
        self.assertEqual(plan['cycle_start_xy_m'][0], config['cycle_start_x_m'])
        with self.assertRaisesRegex(ValueError, 'Exact electric asset review required'):
            electric_config(config)
        with self.assertRaisesRegex(RuntimeError, 'before all source frames'):
            verify_capture_end(None, None, None, None, None, None, None,
                               None, None, None, 599)
        partial = {'machine_class': config['machine_class'],
                   'blueprint_id': 'vehicle.reviewed.missing',
                   'source_kind': 'reviewed_native_asset',
                   'reviewer': 'fixture', 'asset_author': 'synthetic asset author',
                   'review_date': '2026-11-30',
                   'classification_conclusion': config['machine_class'],
                   'power_source_evidence': 'missing review',
                   'device_geometry_evidence': 'missing review',
                   'source_refs': []}
        with self.assertRaisesRegex(ValueError, 'Source-hashed asset references required'):
            validate_review_sources(config['machine_class'], partial, Path('.'))
'''


def build():
    source_snapshot = [source_identity(path) for path in construction_sources()]
    sys.path.insert(0, str(HERE / 'native'))
    from electric_runner import (selected_behavior_plan, selected_case_identity,
                                 validate_camera_plan)
    def validate_config(config, behavior, kind):
        selected_case_identity(config, behavior, kind)
        selected_behavior_plan(config, behavior)
        validate_camera_plan(config)
    pending = {}
    template = strict_json(TEMPLATE.read_text())
    config_sources = [item['content'] for item in template['files']
                      if item['path'] == 'config.json']
    if len(config_sources) != 1:
        raise ValueError('Exactly one conditional construction config source required')
    config_template = strict_json(config_sources[0])
    cases = []
    for kind in CLASSES:
        for behavior in BEHAVIORS:
            case_id = f'{ASSIGNMENT}__{kind}_{behavior}'
            folder = OUT / kind / behavior
            config = dict(config_template)
            config.update(case_id=case_id, selected_case_id=case_id,
                          supported_case_ids=[case_id], case={'case_id': case_id},
                          candidate_id='primary', controlled_behavior=behavior,
                          machine_class=kind, rider_class=kind,
                          electric_asset_review=None,
                          electric_asset_source_root=None,
                          cycle_start_x_m=-65,
                          selected_for_delivery=False,
                          status='conditional_missing_reviewed_electric_asset')
            config.pop('bicycle_blueprint_id', None)
            validate_config(config, behavior, kind)
            contract = {
                'format': 'worker-conditional-electric-measurement-contract-v1',
                'case_id': case_id, 'law_id': 'LVMC-11-40-180-A',
                'machine_class': kind, 'controlled_behavior': behavior,
                'entrypoint': 'electric_finalize.py',
                'required_sources': ['config.json', 'restriction-context.json',
                                     'acquisition-provenance.json', 'bicycle-poses.jsonl',
                                     'video_frames.jsonl', 'road.xodr', 'trace.jsonl'],
                'original_asset_review_required': True,
                'source_bound_rider_mount_review_required': behavior == 'mounted_sidewalk',
                'original_operator_actor_required': True,
                'capture_end_source_and_actor_recheck_required': True,
                'mounted_pose_geometry_fields':
                    ['rider_xy_m', 'rider_z_m', 'rider_yaw_deg',
                     'operator_xy_m', 'operator_z_m']
                    if behavior == 'mounted_sidewalk' else [],
                'mounted_pose_geometry_join_required': behavior == 'mounted_sidewalk',
                'saved_device_operator_motion_continuity_required': True,
                'saved_candidate_speed_command_join_required': True,
                'saved_device_operator_one_second_displacement_join_required': True,
                'motion_continuity_auditor': 'electric_delivery_audit.py',
                'original_pixel_review_required': True,
                'selected_for_delivery': False,
            }
            contract_path = folder / 'measurement-contract.json'
            pending[contract_path] = json.dumps(contract, indent=2) + '\n'
            proposal = dict(template)
            proposal.update(case_id=case_id, entrypoint='runner.py',
                            run_arguments=['--behavior', behavior],
                            status='conditional_cpu_scaffold_missing_reviewed_asset',
                            selected_for_delivery=False)
            proposal['files'] = [
                {'path': name, 'content': (HERE / 'native' / name).read_text()}
                for name in SOURCES]
            proposal['files'].append({'path': 'runner.py',
                'content': (HERE / 'native/electric_runner.py').read_text()})
            proposal['files'].append({'path': 'tests/test_scaffold.py',
                                      'content': TEST_SOURCE})
            proposal['files'].append({'path': 'config.json',
                                      'content': json.dumps(config, indent=2) + '\n'})
            proposal['files'].append({'path': 'measurement-contract.json',
                                      'content': json.dumps(contract, indent=2) + '\n'})
            proposal['measurement_plan'] = {
                'entrypoint': 'electric_finalize.py',
                'required_sources': contract['required_sources'],
                'status': 'conditional_source_gated_unselected',
            }
            proposal['mechanisms'] = [
                'source-reviewed live electric device blueprint required before spawn',
                'reviewed electric source bytes and live actor binding rechecked after all source frames before seal',
                'original reviewed asset root resolved through CARLA_ELECTRIC_ASSET_SOURCE_ROOT at local Native execution',
                'source-bound rider placement and distinct operator actor required for mounted cases',
                'per-frame mounted operator position joined to rotated reviewed rider placement',
                'adjacent original device and operator positions checked against saved velocity',
                'one-second original displacement checked against integrated saved velocity',
                'original Native actor pose, operator association and four cameras',
                'named sidewalk/sign survey and physical pixels require local review',
            ]
            proposal['candidate_risk'] = {
                'status': 'missing_reviewed_asset',
                'reason': 'Exact loadable electric class source and live Native blueprint absent',
            }
            path = folder / 'construction.json'
            pending[path] = json.dumps(proposal, indent=2) + '\n'
            candidates = []
            for candidate_id, speed, start_x, trigger in FALLBACKS:
                fallback_config = dict(config, candidate_id=candidate_id,
                                       requested_speed_mps=speed,
                                       cycle_start_x_m=start_x)
                validate_config(fallback_config, behavior, kind)
                fallback = dict(proposal, candidate_id=candidate_id,
                                fallback_trigger=trigger,
                                changed_knobs={
                                    'requested_speed_mps': speed,
                                    'cycle_start_x_m': start_x,
                                })
                fallback['files'] = [
                    {'path': item['path'],
                     'content': json.dumps(fallback_config, indent=2) + '\n'
                     if item['path'] == 'config.json' else item['content']}
                    for item in proposal['files']
                ]
                fallback_path = folder / candidate_id / 'construction.json'
                pending[fallback_path] = json.dumps(fallback, indent=2) + '\n'
                candidates.append({
                    'id': candidate_id,
                    'construction': str(fallback_path.relative_to(OUT)),
                    'construction_sha256': content_digest(pending[fallback_path]),
                    'trigger': trigger,
                    'changed_knobs': fallback['changed_knobs'],
                    'status': 'conditional_unselected_missing_reviewed_asset',
                })
            cases.append({'case_id': case_id,
                          'construction': str(path.relative_to(OUT)),
                          'construction_sha256': content_digest(pending[path]),
                          'measurement_contract': str(contract_path.relative_to(OUT)),
                          'candidates': candidates,
                          'status': 'conditional_unselected_missing_reviewed_asset'})
    manifest = {
        'format': 'worker-conditional-electric-cpu-scaffold-v1',
        'assignment_id': ASSIGNMENT,
        'runtime_manifest_sha256': json.loads((ROOT / 'batch.json').read_text())
                                  ['runtime']['source_manifest_sha256'],
        'status': 'partial', 'selected_for_delivery': False,
        'physical_acceptance_claimed': False, 'cases': cases,
    }
    verify_sources(source_snapshot)
    manifest_path = OUT / 'manifest.json'
    pending[manifest_path] = json.dumps(manifest, indent=2) + '\n'
    originals = []
    created_dirs = set()
    try:
        for path, content in pending.items():
            if path.is_file() and path.read_text() == content:
                originals.append((path, path.read_bytes()))
                continue
            parent = path.parent
            while not parent.exists():
                created_dirs.add(parent)
                parent = parent.parent
            path.parent.mkdir(parents=True, exist_ok=True)
            originals.append((path, path.read_bytes() if path.exists() else None))
            path.write_text(content)
        for path, content in pending.items():
            if path.read_bytes() != content.encode('utf-8'):
                raise ValueError('Conditional construction output changed during publication')
        verify_sources(source_snapshot)
    except Exception:
        for path, original in reversed(originals):
            if original is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(original)
        for path in sorted(created_dirs, key=lambda item: len(item.parts), reverse=True):
            path.rmdir()
        raise
    return manifest


if __name__ == '__main__':
    print(json.dumps(build(), sort_keys=True))
