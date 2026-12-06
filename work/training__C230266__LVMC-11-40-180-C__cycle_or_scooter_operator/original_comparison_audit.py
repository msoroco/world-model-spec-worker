"""Independent source-bound comparison of two original sidewalk attempts."""
import argparse
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
import sys

from delivery_audit import check_result, check_source_rows, check_review, source as delivery_source

sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
from measure_sidewalk import measure

PAIRS = {'signal': ('probe_a', 'probe_b', 'signal_frame', 'pause_window_frames'),
         'yield': ('probe_a', 'probe_c', 'pause_window_frames', 'signal_frame')}
ROOT = Path(__file__).resolve().parent
AID = ROOT.name


@lru_cache(maxsize=1)
def authored_request_options():
    """Read exact request timings from the hashed selected constructions."""
    manifest = json.loads((ROOT / 'execution-manifest.json').read_text())
    options = {}
    for case in manifest['cases']:
        suffix = case['case_id'].removeprefix(AID + '__')
        if suffix not in ('probe_a', 'probe_b', 'probe_c'):
            continue
        choices = set()
        for candidate in (case, *case.get('candidates', [])):
            path = ROOT / candidate['construction']
            if sha(path) != candidate['construction_sha256']:
                raise ValueError('Comparison selected construction source changed')
            construction = json.loads(path.read_text())
            config = json.loads(next(file['content'] for file in construction['files']
                                     if file['path'] == 'config.json'))
            if config['case_id'] != case['case_id']:
                raise ValueError('Comparison selected construction case differs')
            choices.add((config['signal_frame'], tuple(config['pause_window_frames'])))
        options[suffix] = choices
    if set(options) != {'probe_a', 'probe_b', 'probe_c'}:
        raise ValueError('Comparison selected construction requests incomplete')
    return options


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source(root, name):
    """Require each compared saved input to be a local regular path."""
    if (Path(root) / name).is_symlink():
        raise ValueError('Original comparison saved source link differs: ' + name)
    return delivery_source(root, name)


def source_snapshot(paths):
    """Pin bytes read by the original meter and comparison audit."""
    return {str(path): sha(path) for path in paths}


def source_identity_snapshot(paths):
    """Pin source targets and file identities through comparison."""
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    return {str(path): {'resolved': str(Path(path).resolve()),
                        'entry': {field: getattr(Path(path).lstat(), field)
                                  for field in fields},
                        'file': {field: getattr(Path(path).stat(), field)
                                 for field in fields}}
            for path in paths}


def snapshot_sources_with_identity(paths):
    """Pin source identity across the hash read, including same-byte replacement."""
    before = source_identity_snapshot(paths)
    hashes = source_snapshot(paths)
    after = source_identity_snapshot(paths)
    if before != after:
        raise ValueError('Original comparison saved source changed during binding')
    return hashes, after


def verify_source_snapshot(item):
    for name, expected in item.get('source_snapshot', {}).items():
        if sha(name) != expected:
            raise ValueError('Original comparison saved source changed during audit: ' + name)
    for name, expected in item.get('source_identity_snapshot', {}).items():
        path = Path(name)
        if not path.is_file() or source_identity_snapshot((path,))[name] != expected:
            raise ValueError('Original comparison saved source identity changed during audit: ' + name)


def selected_candidate_source(config, construction_sha256=None):
    """Match a selected config and optional captured construction hash."""
    manifest = json.loads((ROOT / 'execution-manifest.json').read_text())
    cases = [case for case in manifest['cases']
             if case['case_id'] == config.get('case_id')]
    if len(cases) != 1:
        raise ValueError('Comparison selected construction case missing')
    case = cases[0]
    matches = []
    for candidate in (case, *case.get('candidates', [])):
        path = ROOT / candidate['construction']
        if not path.is_file() or path.is_symlink() or sha(path) != candidate['construction_sha256']:
            raise ValueError('Comparison selected construction source changed')
        construction = json.loads(path.read_text())
        configs = [json.loads(file['content']) for file in construction['files']
                   if file['path'] == 'config.json']
        if len(configs) != 1:
            raise ValueError('Comparison selected construction config missing')
        if (configs[0] == config and
                (construction_sha256 is None or
                 construction_sha256 == candidate['construction_sha256'])):
            matches.append((candidate.get('id', 'primary'), candidate['construction_sha256']))
    if not matches:
        raise ValueError('Comparison config differs from selected construction')
    return tuple(matches)


def selected_capture_source(attempt, config):
    """Use the sealed Native construction bytes to identify the exact candidate."""
    construction = source(attempt, 'construction.json')
    seal = json.loads(source(attempt, 'capture-seal.json').read_text())
    construction_hash = sha(construction)
    if (seal.get('format') != 'worker-sealed-capture' or
            seal.get('provenance_kind') != 'native' or
            seal.get('diagnostic_fixture') is not False or
            seal.get('native_revision', {}).get('construction_sha256') != construction_hash):
        raise ValueError('Comparison captured construction seal differs')
    choices = selected_candidate_source(config, construction_hash)
    if len(choices) != 1:
        raise ValueError('Comparison captured candidate ambiguous')
    return choices[0]


def verify_measured_values(attempt, reported):
    observed = measure(attempt)
    if reported != observed:
        raise ValueError('Original comparison result measurements differ from saved sources')
    return observed


def verify_sustained_yield_pause(item):
    """Bind a reported yield to stationary velocity and position readbacks."""
    window = item['config']['pause_window_frames']
    if window[0] >= window[1]:
        return
    first = item['result']['measured_values'].get('first_rider_pause_frame')
    if type(first) is not int or not window[0] <= first < window[1]:
        raise ValueError('Original yield pause outside requested source window')
    if first + 5 > window[1]:
        raise ValueError('Original yield pause lacks sustained source evidence')
    overlap = item['result']['measured_values'].get('first_footprint_overlap_frame')
    if type(overlap) is not int or first + 5 > overlap:
        raise ValueError('Original yield pause does not precede pedestrian overlap')
    start_position = None
    previous_position = None
    for frame in range(first, first + 5):
        row = item['actors'][frame]
        velocity = row.get('rider_velocity_xyz_mps')
        position = row.get('rider_xyz_m')
        if (row.get('video_frame') != frame or
                not isinstance(velocity, list) or len(velocity) != 3 or
                any(type(value) not in (int, float) or not math.isfinite(value)
                    for value in velocity) or math.dist(velocity, [0, 0, 0]) > 0.05 or
                not isinstance(position, list) or len(position) != 3 or
                any(type(value) not in (int, float) or not math.isfinite(value)
                    for value in position)):
            raise ValueError('Original yield pause lacks sustained source evidence')
        if (start_position is not None and
                (math.dist(position, start_position) > 0.03 or
                 math.dist(position, previous_position) > 0.03)):
            raise ValueError('Original yield pause position moves despite stationary velocity')
        if start_position is None:
            start_position = position
        previous_position = position


def verify_delivery_receipt_sources(attempt, receipt, receipt_path, case, electric=False):
    """Reject a receipt for another auditor or changed original video bytes."""
    base_auditor = sha(ROOT / 'delivery_audit.py')
    expected_auditor = sha(ROOT / ('electric_delivery_audit.py' if electric else
                                   'delivery_audit.py'))
    if (receipt.get('auditor_sha256') != expected_auditor or
            electric and receipt.get('base_auditor_sha256') != base_auditor):
        raise ValueError('Individual delivery audit implementation differs')
    camera_receipts = receipt.get('camera_source_decodes')
    views = ('overview', 'approach', 'reference_corner', 'driver_reference')
    if not isinstance(camera_receipts, dict) or set(camera_receipts) != set(views):
        raise ValueError('Individual delivery camera receipts incomplete')
    camera_rows = [json.loads(line) for line in source(attempt, 'camera-frames.jsonl').read_text().splitlines()]
    for name in views:
        video = source(attempt, name + '.mkv')
        item = camera_receipts[name]
        hashes = [row.get('rgb_sha256') for row in camera_rows if row.get('camera') == name]
        map_sha = hashlib.sha256(json.dumps(hashes, separators=(',', ':')).encode()).hexdigest()
        if (not isinstance(item, dict) or item.get('frames') != 600 or
                item.get('sha256') != sha(video) or item.get('frame_map_sha256') != map_sha):
            raise ValueError('Individual delivery camera source changed: ' + name)
    for name, key in (('raw.mkv', 'video_sha256'), ('trace.jsonl', 'trace_sha256')):
        if receipt.get(key) != sha(source(attempt, name)):
            raise ValueError('Individual delivery source changed: ' + name)
    decode_path = Path(receipt_path).resolve().with_name(
        'source-decode-' + case.rsplit('__', 1)[-1] + '.json')
    if not decode_path.is_file() or receipt.get('source_decode_receipt_sha256') != sha(decode_path):
        raise ValueError('Individual delivery full-decode receipt missing or changed')
    decode = json.loads(decode_path.read_text())
    media_auditor = sha(ROOT.parents[1] / 'runtime/scenario_pipeline/worker_exchange/media.py')
    if (receipt.get('frames') != 600 or
            receipt.get('source_decode_auditor_sha256') != media_auditor or
            decode.get('format') != 'source-decode' or decode.get('passed') is not True or
            decode.get('auditor_sha256') != media_auditor or
            decode.get('video_sha256') != receipt['video_sha256'] or
            decode.get('mapping_sha256') != sha(source(attempt, 'video_frames.jsonl')) or
            decode.get('frames') != 600 or
            decode.get('checks', {}).get('frame_count') != 'all-decoded-frames'):
        raise ValueError('Individual delivery full-decode proof differs from current source')
    return {name: camera_receipts[name]['sha256'] for name in views}


def fixed_original_geometry(a, b):
    """Keep starts, the pedestrian path and the shared approach comparable."""
    left, right = a.get('actors'), b.get('actors')
    if not isinstance(left, list) or not isinstance(right, list) or len(left) != 600 or len(right) != 600:
        raise ValueError('Comparison original actor paths incomplete')
    maxima = {'rider_start_m': 0.0, 'pedestrian_start_m': 0.0,
              'pedestrian_path_m': 0.0, 'rider_approach_m': 0.0,
              'pedestrian_velocity_mps': 0.0, 'rider_approach_velocity_mps': 0.0,
              'pedestrian_heading_deg': 0.0, 'rider_approach_heading_deg': 0.0,
              'pedestrian_extent_m': 0.0, 'rider_extent_m': 0.0}
    maxima.update(pedestrian_center_offset_m=0.0, rider_center_offset_m=0.0)
    for frame, (first, second) in enumerate(zip(left, right)):
        if first.get('video_frame') != frame or second.get('video_frame') != frame:
            raise ValueError('Comparison original actor frame order differs')
        distances = {}
        for actor in ('rider', 'pedestrian'):
            key = actor + '_xyz_m'
            x, y = first.get(key), second.get(key)
            if (not isinstance(x, list) or not isinstance(y, list) or len(x) != 3 or len(y) != 3 or
                    any(type(v) not in (int, float) or not math.isfinite(v) for v in x + y)):
                raise ValueError('Comparison original actor coordinates invalid')
            distances[actor] = math.dist(x, y)
            if actor == 'pedestrian' or frame < 80:
                velocities = [row.get(actor + '_velocity_xyz_mps')
                              for row in (first, second)]
                if any(not isinstance(velocity, list) or len(velocity) != 3 or
                       any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in velocity) for velocity in velocities):
                    raise ValueError('Comparison original actor velocity invalid')
                velocity_key = ('pedestrian_velocity_mps' if actor == 'pedestrian'
                                else 'rider_approach_velocity_mps')
                maxima[velocity_key] = max(maxima[velocity_key], math.dist(*velocities))
            extents = [row.get(actor + '_bbox_extent_xyz_m') for row in (first, second)]
            if any(not isinstance(box, list) or len(box) != 3 or
                   any(type(value) not in (int, float) or not math.isfinite(value) or
                       value <= 0 for value in box) for box in extents):
                raise ValueError('Comparison original actor footprint invalid')
            maxima[actor + '_extent_m'] = max(
                maxima[actor + '_extent_m'], math.dist(*extents))
            offsets = [row.get(actor + '_bbox_center_xyz_m', [0, 0, 0])
                       for row in (first, second)]
            if any(not isinstance(offset, list) or len(offset) != 3 or
                   any(type(value) not in (int, float) or not math.isfinite(value)
                       for value in offset) for offset in offsets):
                raise ValueError('Comparison original actor center offset invalid')
            maxima[actor + '_center_offset_m'] = max(
                maxima[actor + '_center_offset_m'], math.dist(*offsets))
            headings = [row.get(actor + '_yaw_deg') for row in (first, second)]
            if any(type(value) not in (int, float) or not math.isfinite(value)
                   for value in headings):
                raise ValueError('Comparison original actor heading invalid')
            difference = abs((headings[0] - headings[1] + 180) % 360 - 180)
            if actor == 'pedestrian':
                maxima['pedestrian_heading_deg'] = max(
                    maxima['pedestrian_heading_deg'], difference)
            elif frame < 80:
                maxima['rider_approach_heading_deg'] = max(
                    maxima['rider_approach_heading_deg'], difference)
        if frame == 0:
            maxima['rider_start_m'] = distances['rider']
            maxima['pedestrian_start_m'] = distances['pedestrian']
        maxima['pedestrian_path_m'] = max(maxima['pedestrian_path_m'], distances['pedestrian'])
        if frame < 80:
            maxima['rider_approach_m'] = max(maxima['rider_approach_m'], distances['rider'])
    if maxima['rider_start_m'] > 0.25 or maxima['pedestrian_start_m'] > 0.25:
        raise ValueError('Comparison original actor start geometry differs')
    if maxima['pedestrian_path_m'] > 0.5:
        raise ValueError('Comparison original pedestrian path differs')
    if maxima['rider_approach_m'] > 0.5:
        raise ValueError('Comparison original shared rider approach differs')
    if maxima['pedestrian_velocity_mps'] > 0.5:
        raise ValueError('Comparison original pedestrian velocity differs')
    if maxima['rider_approach_velocity_mps'] > 0.5:
        raise ValueError('Comparison original shared rider approach velocity differs')
    if maxima['pedestrian_heading_deg'] > 10 or maxima['rider_approach_heading_deg'] > 10:
        raise ValueError('Comparison original actor heading differs')
    if maxima['pedestrian_extent_m'] > 0.1 or maxima['rider_extent_m'] > 0.1:
        raise ValueError('Comparison original actor footprint differs')
    if (maxima['pedestrian_center_offset_m'] > 0.1 or
            maxima['rider_center_offset_m'] > 0.1):
        raise ValueError('Comparison original actor footprint center differs')
    return maxima


def load(attempt, review_path, receipt_path, case, electric=False):
    attempt = Path(attempt).resolve()
    result_path = source(attempt, 'result.json')
    result = json.loads(result_path.read_text())
    check_result(result, case)
    receipt = json.loads(Path(receipt_path).read_text())
    if (receipt.get('format') != 'worker-delivery-audit' or
            receipt.get('passed') is not True or receipt.get('case_id') != case or
            receipt.get('source_result_sha256') != sha(result_path)):
        raise ValueError('Missing source-bound individual delivery audit')
    video_hashes = verify_delivery_receipt_sources(
        attempt, receipt, receipt_path, case, electric=electric)
    paths = {name: source(attempt, filename) for name, filename in {
        'actors': 'sidewalk-actors.jsonl', 'cameras': 'camera-frames.jsonl',
        'video_frames': 'video_frames.jsonl',
        'microphone': 'pedestrian-microphone.json',
        'microphone_frames': 'pedestrian-microphone-frames.jsonl',
        'map': 'sidewalk-map-readback.json', 'road': 'road.xodr'}.items()}
    microphone = json.loads(paths['microphone'].read_text())
    pcm = source(attempt, microphone['pcm_path'])
    if sha(pcm) != microphone['pcm_sha256']:
        raise ValueError('Original microphone bytes changed')
    paths['pcm'] = pcm
    for name in video_hashes:
        paths[name + '_video'] = source(attempt, name + '.mkv')
    review_file = source(attempt, review_path)
    review = json.loads(review_file.read_text())
    check_review(review, case, paths, result['measured_values'])
    if receipt.get('human_review_sha256') != sha(review_file):
        raise ValueError('Individual audit binds another source review')
    def rows(path):
        return [json.loads(line) for line in path.read_text().splitlines()]
    config_path = source(attempt, 'config.json')
    config = json.loads(config_path.read_text())
    if config.get('case_id') != case:
        raise ValueError('Comparison config belongs to another case')
    selected = None if electric else selected_capture_source(attempt, config)
    decode_path = Path(receipt_path).resolve().with_name(
        'source-decode-' + case.rsplit('__', 1)[-1] + '.json')
    stable_paths = [result_path, Path(receipt_path), decode_path, review_file, config_path,
                    source(attempt, 'raw.mkv'), source(attempt, 'trace.jsonl'),
                    *paths.values()]
    if not electric:
        stable_paths.extend((source(attempt, 'construction.json'),
                             source(attempt, 'capture-seal.json')))
    snapshot, identities = snapshot_sources_with_identity(stable_paths)
    actors = rows(paths['actors'])
    check_source_rows(actors, rows(paths['cameras']), rows(paths['video_frames']),
                      rows(paths['microphone_frames']))
    verify_measured_values(attempt, result['measured_values'])
    item = {'config': config, 'result': result, 'review': review,
            'actors': actors, 'road_sha256': sha(paths['road']),
            'map': json.loads(paths['map'].read_text()),
            'source_result_sha256': sha(result_path),
            'delivery_receipt_sha256': sha(receipt_path),
            'source_snapshot': snapshot,
            'source_identity_snapshot': identities,
            **({} if selected is None else {'selected_candidate_options': (selected,)})}
    verify_source_snapshot(item)
    return item


def compare(pair, a, b):
    suffix_a, suffix_b, changed, fixed = PAIRS[pair]
    candidate_a, candidate_b = (a.get('selected_candidate_options'),
                                b.get('selected_candidate_options'))
    if ((candidate_a is None) != (candidate_b is None) or
            candidate_a is not None and
            {item[0] for item in candidate_a} != {item[0] for item in candidate_b}):
        raise ValueError('Comparison fixed selected candidate options differ')
    expected = {suffix_a: (True, True), suffix_b: (False, True) if pair == 'signal' else (True, False)}
    for item, suffix in ((a, suffix_a), (b, suffix_b)):
        config = item['config']
        signal = config.get('signal_frame') is not None
        window = config.get('pause_window_frames')
        if not isinstance(window, list) or len(window) != 2 or any(
                isinstance(value, bool) or not isinstance(value, int) for value in window):
            raise ValueError('Comparison pause request invalid')
        pause = window[0] < window[1]
        if (config.get('case_id') != AID + '__' + suffix or
                (signal, pause) != expected[suffix] or
                config.get('target_request') != {
                    'signal_requested': signal, 'pause_requested': pause}):
            raise ValueError('Comparison original attempt differs from selected probe branch')
        if (config.get('signal_frame'), tuple(window)) not in authored_request_options()[suffix]:
            raise ValueError('Comparison original request differs from selected construction')
    if a['config'][changed] == b['config'][changed]:
        raise ValueError('Comparison lacks requested variable difference')
    if a['config'][fixed] != b['config'][fixed]:
        raise ValueError('Comparison changed fixed request')
    excluded = {'case_id', 'selected_case_id', 'target_request',
                'signal_frame', 'pause_window_frames'}
    if ({key: value for key, value in a['config'].items() if key not in excluded} !=
            {key: value for key, value in b['config'].items() if key not in excluded} or
            a['road_sha256'] != b['road_sha256'] or a['map'] != b['map']):
        raise ValueError('Comparison changed fixed sidewalk context')
    geometry = fixed_original_geometry(a, b)
    for key in ('device_class_reviewed', 'sidewalk_context_reviewed',
                'pedestrian_identity_reviewed', 'microphone_placement_reviewed'):
        if not a['review'].get(key) or not b['review'].get(key):
            raise ValueError('Comparison fixed context lacks independent review')
    am, bm = a['result']['measured_values'], b['result']['measured_values']
    for item in (a, b):
        verify_sustained_yield_pause(item)
    if any(m.get('first_full_ahead_frame') is None for m in (am, bm)):
        raise ValueError('Comparison lacks original completed pass')
    if (am.get('pulse_precedes_overlap_with_engineering_margin') is not True or
            bm.get('pulse_precedes_overlap_with_engineering_margin') is not (pair == 'yield')):
        raise ValueError('Original audible signal timing contrast missing')
    if pair == 'signal':
        if (am.get('first_rider_pause_frame') is None or
                bm.get('first_rider_pause_frame') is None or
                am.get('first_microphone_pulse_video_frame_approx') is None or
                bm.get('first_microphone_pulse_video_frame_approx') is not None):
            raise ValueError('Original audible-signal contrast missing')
    elif (am.get('first_rider_pause_frame') is None or
          bm.get('first_rider_pause_frame') is not None or
          any(m.get('first_microphone_pulse_video_frame_approx') is None
              for m in (am, bm))):
        raise ValueError('Original yield-response contrast missing')
    verify_source_snapshot(a)
    verify_source_snapshot(b)
    return {'format': 'c230266-original-comparison-audit-v1',
            'comparison_id': AID + ('__comparison' if pair == 'signal'
                                     else '__yield_comparison'),
            'case_ids': [AID + '__' + suffix_a, AID + '__' + suffix_b],
            'passed': True, 'road_sha256': a['road_sha256'],
            'source_result_sha256': [a['source_result_sha256'], b['source_result_sha256']],
            'delivery_receipt_sha256': [a['delivery_receipt_sha256'],
                                        b['delivery_receipt_sha256']],
            'requested_difference': changed,
            'original_fixed_geometry_max_difference_m': geometry,
            'observed_measurements': {suffix_a: am, suffix_b: bm},
            'legal_verdict_claimed': False}


def selftest(pair, negative):
    suffix_a, suffix_b, changed, fixed = PAIRS[pair]
    base = {'case_id': AID + '__' + suffix_a, 'signal_frame': 80,
            'pause_window_frames': [80, 110], 'duration_s': 30,
            'rate_hz': 20, 'cameras': ['four fixed sources']}
    ca, cb = dict(base), dict(base, case_id=AID + '__' + suffix_b)
    ca[changed], cb[changed] = (80, None) if pair == 'signal' else ([80, 110], [0, 0])
    if pair == 'signal':
        cb['signal_frame'] = None
    else:
        cb['pause_window_frames'] = [0, 0]
    for config in (ca, cb):
        config['target_request'] = {
            'signal_requested': config['signal_frame'] is not None,
            'pause_requested': config['pause_window_frames'][0] < config['pause_window_frames'][1]}
    measured_a = {'first_footprint_overlap_frame': 300,
                  'first_full_ahead_frame': 400, 'first_rider_pause_frame': 80,
                  'first_microphone_pulse_video_frame_approx': 80,
                  'pulse_precedes_overlap_with_engineering_margin': True}
    measured_b = dict(measured_a)
    if pair == 'signal':
        measured_b['first_microphone_pulse_video_frame_approx'] = None
        measured_b['pulse_precedes_overlap_with_engineering_margin'] = False
    else:
        measured_b['first_rider_pause_frame'] = None
    review = {key: True for key in ('device_class_reviewed',
              'sidewalk_context_reviewed', 'pedestrian_identity_reviewed',
              'microphone_placement_reviewed')}
    def item(config, measured):
        pause = config['pause_window_frames'][0] < config['pause_window_frames'][1]
        def rider_x(frame):
            return float(frame if not pause or frame < 80 else
                         80 if frame < 85 else frame - 4)
        return {'config': config, 'result': {'measured_values': measured},
                'review': review, 'road_sha256': 'same-road', 'map': {'lane_id': -2},
                'actors': [{'video_frame': frame,
                            'rider_xyz_m': [rider_x(frame), 0.0, 0.0],
                            'rider_velocity_xyz_mps': [0.0, 0.0, 0.0] if
                            pause and 80 <= frame < 85 else [1.0, 0.0, 0.0],
                            'pedestrian_velocity_xyz_mps': [0.0, 0.0, 0.0],
                            'pedestrian_xyz_m': [100.0, 0.0, 0.0],
                            'rider_yaw_deg': 0.0, 'pedestrian_yaw_deg': 0.0,
                            'rider_bbox_extent_xyz_m': [1.0, 0.4, 0.8],
                            'pedestrian_bbox_extent_xyz_m': [0.3, 0.3, 0.9]}
                           for frame in range(600)],
                'source_result_sha256': 'source', 'delivery_receipt_sha256': 'receipt'}
    a, b = item(ca, measured_a), item(cb, measured_b)
    if negative:
        b['road_sha256'] = 'different-road'
        compare(pair, a, b)
        raise AssertionError('Changed original road accepted')
    proof = compare(pair, a, b)
    print(json.dumps({'comparison_id': proof['comparison_id'], 'selftest': 'passed'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--pair', choices=tuple(PAIRS), required=True)
    parser.add_argument('--selftest', choices=('positive', 'negative'))
    for option in ('attempt-a', 'attempt-b', 'review-a', 'review-b',
                   'receipt-a', 'receipt-b'):
        parser.add_argument('--' + option)
    parser.add_argument('--output')
    args = parser.parse_args()
    if args.selftest:
        selftest(args.pair, args.selftest == 'negative')
    else:
        if not all((args.attempt_a, args.attempt_b, args.review_a,
                    args.review_b, args.receipt_a, args.receipt_b, args.output)):
            parser.error('Original comparisons require both attempts, reviews and receipts')
        one, two = PAIRS[args.pair][:2]
        a = load(args.attempt_a, args.review_a, args.receipt_a, AID + '__' + one)
        b = load(args.attempt_b, args.review_b, args.receipt_b, AID + '__' + two)
        proof = compare(args.pair, a, b)
        Path(args.output).write_text(json.dumps(proof, indent=2) + '\n')
        print(json.dumps(proof))
