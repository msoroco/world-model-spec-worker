"""Build conditional electric-device configs after exact asset evidence arrives.

The output is unselected planning material. It is never a proof of Native
spawnability, physical behavior, legal classification, or delivery readiness.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil

from device_asset_preflight import audit, validate_supplied_asset

HERE = Path(__file__).resolve().parent
REQUIRED = ('electric_bicycle', 'electric_scooter')
FALLBACKS = (
    ('fallback1', {'rider_target_speed_mps': 1.7},
     'original rider does not fully pass the pedestrian within 600 frames'),
    ('fallback2', {'pedestrian_target_speed_mps': 0.65},
     'original pedestrian exits the planned pass window before full overtaking'),
    ('fallback3', {'rider_start_x_m': -14},
     'original rider starts too close for the full approach to remain in view'),
)
INLINE_SOURCES = {
    'runner.py': HERE / 'native/electric_runner.py',
    'audio_source.py': HERE / 'native/audio_source.py',
    'measure_sidewalk.py': HERE / 'native/measure_sidewalk.py',
    'finalize.py': HERE / 'native/finalize.py',
    'authored-road.xodr': HERE / 'native/authored-road.xodr',
    'electric-alternative-plan.json': HERE / 'electric-alternative-plan.json',
    'tests/test_offline.py': HERE / 'conditional_electric_test_offline.py',
    'tests/test_saved.py': HERE / 'tests/test_saved.py',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_identity(path):
    """Pin a construction source's path entry and file through its hash read."""
    path = Path(path)
    if not path.is_file():
        raise ValueError('Electric construction source missing: ' + str(path))
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    resolved = str(path.resolve())
    before_link, before_file = path.lstat(), path.stat()
    digest = sha(path)
    after_link, after_file = path.lstat(), path.stat()
    if (str(path.resolve()) != resolved or
            any(getattr(before_link, field) != getattr(after_link, field) or
                getattr(before_file, field) != getattr(after_file, field)
                for field in fields)):
        raise ValueError('Electric construction source changed during read: ' + str(path))
    return {'resolved': resolved, 'sha256': digest,
            'entry': {field: getattr(after_link, field) for field in fields},
            'file': {field: getattr(after_file, field) for field in fields}}


def construction_source_snapshot(inventory_path, review_path, assets):
    paths = {Path(inventory_path), HERE / 'electric-alternative-plan.json',
             HERE / 'config.json', HERE / 'measurement-contract.json',
             *INLINE_SOURCES.values()}
    if review_path is not None:
        paths.add(Path(review_path))
        review = json.loads(Path(review_path).read_bytes())
        for row in review['classes']:
            paths.add(Path(row['native_blueprint_registration']['source']))
    for asset in assets:
        for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
            paths.add(Path(asset[prefix + '_source']))
        if review_path is not None:
            paths.add(Path(asset['rider_mount_source']))
    return {str(path): source_identity(path) for path in paths}


def verify_construction_sources(snapshot, phase='build'):
    for name, expected in snapshot.items():
        if source_identity(Path(name)) != expected:
            raise ValueError('Electric construction source changed during ' + phase + ': ' + name)


def build(inventory_path, review_path=None):
    inventory_identity = source_identity(inventory_path)
    inventory_bytes = Path(inventory_path).read_bytes()
    if source_identity(inventory_path) != inventory_identity:
        raise ValueError('Electric construction source changed during inventory read')
    inventory = json.loads(inventory_bytes)
    initial_sources = {str(Path(inventory_path)): inventory_identity}
    reviewed = None
    if review_path is not None:
        initial_sources[str(Path(review_path))] = source_identity(review_path)
        from electric_selection_gate import validate
        reviewed = validate(inventory_path, review_path)
    assets = inventory.get('assets', [])
    preflight = audit(inventory_path)
    if not preflight['ready_for_exact_electric_cases']:
        raise ValueError('Both source-bound electric device classes required')
    by_class = {validate_supplied_asset(asset): asset for asset in assets}
    if set(by_class) != set(REQUIRED):
        raise ValueError('Exactly one source-bound asset per electric class required')
    source_snapshot = construction_source_snapshot(inventory_path, review_path, assets)
    for name, expected in initial_sources.items():
        if source_snapshot[name] != expected:
            raise ValueError('Electric construction source changed during build: ' + name)
    verify_construction_sources(source_snapshot)
    plan = json.loads((HERE / 'electric-alternative-plan.json').read_text())
    baseline = json.loads((HERE / 'config.json').read_text())
    entries = []
    seen = set()
    for item in plan['cases']:
        case_id = item['case_id']
        device_class = item['device_class']
        if case_id in seen or device_class not in by_class:
            raise ValueError('Duplicate case or unsupported device class')
        seen.add(case_id)
        if not case_id.startswith(HERE.name + '__'):
            raise ValueError('Electric case belongs to another assignment')
        config = copy.deepcopy(baseline)
        asset = by_class[device_class]
        config.update({'case_id': case_id, 'selected_case_id': case_id,
                       'device_class': device_class,
                       'device_blueprint_filter': asset['blueprint_id'],
                       'source_bound_blueprint_id': asset['blueprint_id'],
                       'native_asset_source': asset['native_asset_source'],
                       'native_asset_sha256': asset['native_asset_sha256'],
                       'legal_class_source': asset['legal_class_source'],
                       'legal_class_sha256': asset['legal_class_sha256'],
                       'device_type_source': asset['device_type_source'],
                       'device_type_sha256': asset['device_type_sha256'],
                       'motor_power_source': asset['motor_power_source'],
                       'motor_power_sha256': asset['motor_power_sha256'],
                       'signal_frame': 80 if item['requested_signal'] else None,
                       'pause_window_frames': [80, 110] if item['requested_yield_pause'] else [0, 0],
                       'candidate_id': 'primary',
                       'rider_target_speed_mps': 1.4,
                       'pedestrian_target_speed_mps': 0.8,
                       'rider_start_x_m': -10,
                       'target_request': {'pause_requested': item['requested_yield_pause'],
                                          'signal_requested': item['requested_signal']},
                       'rider_speaker_alsa_device_env': 'C230266_SPEAKER_ALSA_DEVICE'})
        if reviewed is not None:
            config['electric_source_review_sha256'] = reviewed['review_sha256']
            config['electric_source_inventory_sha256'] = reviewed['inventory_sha256']
            config['electric_source_review_path'] = str(Path(review_path).resolve())
            config['electric_source_inventory_path'] = str(Path(inventory_path).resolve())
        entries.append({'case_id': case_id, 'device_class': device_class,
                        'config': config, 'status': 'conditional_unselected'})
    if len(entries) != 6 or {e['device_class'] for e in entries} != set(REQUIRED):
        raise ValueError('Six exact electric alternatives required')
    case_ids = [entry['case_id'] for entry in entries]
    for entry in entries:
        entry['config']['supported_case_ids'] = case_ids
    from sys import path as sys_path
    sys_path.insert(0, str(HERE / 'native'))
    from electric_runner import check
    for entry in entries:
        check(entry['config'])
        for candidate_id, knobs, _ in FALLBACKS:
            fallback = copy.deepcopy(entry['config'])
            fallback.update(knobs, candidate_id=candidate_id)
            check(fallback)
    verify_construction_sources(source_snapshot)
    return {'format': 'c230266-conditional-electric-construction-v1',
            'assignment_id': HERE.name, 'status': 'conditional_unselected',
            'native_runner': 'native/electric_runner.py',
            'native_runner_sha256': sha(HERE / 'native/electric_runner.py'),
            'preflight': preflight, 'cases': entries,
            'source_review_passed': reviewed is not None,
            'source_review_sha256': reviewed['review_sha256'] if reviewed else None,
            'source_snapshot': source_snapshot,
            'physical_and_legal_class_verified': False,
            'delivery_ready': False}


def inline_bundle(entry):
    """Stage one exact, unselected electric construction for CPU offline checks."""
    case_id = entry['case_id']
    device_class = entry['device_class']
    config = entry['config']
    contract = copy.deepcopy(json.loads((HERE / 'measurement-contract.json').read_text()))
    contract['case_id'] = case_id
    contract['requirements'][0]['requirement'] = 'Covered ' + device_class + ' on sidewalk'
    files = []
    for target, source in INLINE_SOURCES.items():
        content = source.read_text()
        files.append({'path': target, 'content': content})
    files.extend(({'path': 'config.json', 'content': json.dumps(config, indent=2) + '\n'},
                  {'path': 'measurement-contract.json',
                   'content': json.dumps(contract, indent=2) + '\n'}))
    return {'case_id': case_id, 'cell_id': 'C230266', 'law_id': 'LVMC-11-40-180-C',
            'actor': 'cycle_or_scooter_operator', 'entrypoint': 'runner.py',
            'candidate_id': config.get('candidate_id', 'primary'),
            'files': files, 'recording_description': config['recording_description'],
            'measurement_plan': {'method': 'saved_source_join', 'entrypoint': 'finalize.py'},
            'static_checks': ['test_offline', 'test_saved'],
            'termination_rules': ['600 Native frames or fail closed on missing source'],
            'mechanisms': ['Source-bound Native electric device and pedestrian capture',
                           'live pedestrian-location microphone acquisition'],
            'status': 'conditional_unselected'}


def write_verified(path, content):
    """Reject a bundle write that differs from the in-memory construction."""
    path.write_text(content)
    if path.read_bytes() != content.encode('utf-8'):
        raise ValueError('Electric construction bundle changed during publication')


def validate_result_configs(result):
    """Recheck a supplied result before publishing its primary and fallbacks."""
    entries = result.get('cases')
    planned = json.loads((HERE / 'electric-alternative-plan.json').read_text())['cases']
    case_ids = [item['case_id'] for item in planned]
    if (not isinstance(entries, list) or len(entries) != len(case_ids) or
            [entry.get('case_id') for entry in entries] != case_ids):
        raise ValueError('Six exact electric construction cases required for bundle write')
    from sys import path as sys_path
    sys_path.insert(0, str(HERE / 'native'))
    from electric_runner import check
    for entry in entries:
        config = entry.get('config')
        if (not isinstance(config, dict) or
                entry.get('status') != 'conditional_unselected' or
                entry.get('device_class') != config.get('device_class') or
                config.get('case_id') != entry['case_id'] or
                config.get('supported_case_ids') != case_ids):
            raise ValueError('Electric construction result binding differs before bundle write')
        check(config)
        for candidate_id, knobs, _ in FALLBACKS:
            fallback = copy.deepcopy(config)
            fallback.update(knobs, candidate_id=candidate_id)
            check(fallback)


def write_inline_bundles(result, directory):
    """Keep generated bundles and the diagnostic manifest outside work/."""
    directory = Path(directory).resolve()
    scratch = (HERE.parents[1] / '.runtime-work').resolve()
    if scratch not in directory.parents or directory.exists():
        raise ValueError('Fresh bundle directory under .runtime-work required')
    snapshot = result.get('source_snapshot')
    if not isinstance(snapshot, dict) or not snapshot:
        raise ValueError('Electric construction source snapshot required for bundle write')
    verify_construction_sources(snapshot, 'bundle write')
    validate_result_configs(result)
    directory.mkdir(parents=True)
    try:
        cases = []
        expected_outputs = {}
        for entry in result['cases']:
            construction = inline_bundle(entry)
            path = directory / (entry['case_id'].rsplit('__', 1)[-1] + '-construction.json')
            content = json.dumps(construction, indent=2) + '\n'
            write_verified(path, content)
            expected_outputs[path] = content.encode('utf-8')
            candidates = []
            for candidate_id, knobs, trigger in FALLBACKS:
                alternate = copy.deepcopy(entry)
                alternate['config'].update(knobs, candidate_id=candidate_id)
                variant = inline_bundle(alternate)
                variant['fallback_trigger'] = trigger
                variant['changed_knobs'] = knobs
                variant_path = directory / (entry['case_id'].rsplit('__', 1)[-1]
                                            + '-' + candidate_id + '-construction.json')
                content = json.dumps(variant, indent=2) + '\n'
                write_verified(variant_path, content)
                expected_outputs[variant_path] = content.encode('utf-8')
                candidates.append({'id': candidate_id,
                                   'construction': variant_path.name,
                                   'construction_sha256': sha(variant_path),
                                   'trigger': trigger,
                                   'changed_knobs': knobs,
                                   'status': 'conditional_unselected'})
            cases.append({'case_id': entry['case_id'], 'kind': 'conditional_unselected',
                          'construction': path.name, 'construction_sha256': sha(path),
                          'candidates': candidates})
        verify_construction_sources(snapshot, 'bundle write')
        manifest = directory / 'conditional-manifest.json'
        content = json.dumps({'format': 'worker-conditional-electric-manifest-v1',
            'assignment_id': HERE.name, 'status': 'conditional_unselected',
            'cases': cases, 'delivery_ready': False}, indent=2) + '\n'
        write_verified(manifest, content)
        expected_outputs[manifest] = content.encode('utf-8')
        if any(path.read_bytes() != expected for path, expected in expected_outputs.items()):
            raise ValueError('Electric construction bundle changed before publication')
        verify_construction_sources(snapshot, 'bundle write')
        return manifest
    except Exception:
        shutil.rmtree(directory)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--review', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--bundle-dir', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    scratch = (HERE.parents[1] / '.runtime-work').resolve()
    if scratch not in output.parents:
        raise ValueError('Electric construction result output must be under .runtime-work')
    args.output = output
    result = build(args.inventory, args.review)
    if args.bundle_dir:
        manifest = write_inline_bundles(result, args.bundle_dir)
    previous = args.output.read_bytes() if args.output.exists() else None
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(result, indent=2) + '\n'
        args.output.write_text(payload)
        if args.output.read_bytes() != payload.encode('utf-8'):
            raise ValueError('Electric construction result changed during publication')
        verify_construction_sources(result['source_snapshot'], 'result publication')
    except Exception:
        if previous is None:
            args.output.unlink(missing_ok=True)
        else:
            args.output.write_bytes(previous)
        if args.bundle_dir and manifest.parent.exists():
            shutil.rmtree(manifest.parent)
        raise
    if args.bundle_dir:
        print(json.dumps({'conditional_manifest': str(manifest)}))
    print(json.dumps({'cases': len(result['cases']), 'status': result['status']}))


if __name__ == '__main__':
    main()
