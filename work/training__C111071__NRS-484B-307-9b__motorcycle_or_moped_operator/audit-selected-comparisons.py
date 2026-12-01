"""Check source-bound straight-cycle and conflict-yield comparisons."""
import argparse
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
SUFFIXES = ('probe_1', 'probe_2', 'yield_wait_for_clearance', 'yield_enter_during_occupancy')


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(suffix):
    path = ROOT / 'selected-native' / suffix / 'saved-proof.json'
    saved = read(path)
    receipt = saved['processing_receipt']
    attempt = Path(receipt['version']).parents[1] / 'attempt'
    source_hashes = receipt['original_source_hashes']
    for source in ('native_samples.jsonl', 'video_frames.jsonl', 'road_geometry.json',
                   'overview.mkv', 'approach.mkv', 'reference_corner.mkv', 'driver_reference.mkv'):
        target = attempt / source
        if not target.is_file() or sha(target) != source_hashes.get(source):
            raise ValueError('Comparison original source missing or changed: ' + source)
    rows = [json.loads(line) for line in (attempt / 'native_samples.jsonl').read_text().splitlines()]
    frames = [json.loads(line) for line in (attempt / 'video_frames.jsonl').read_text().splitlines()]
    if len(rows) != 600 or len(frames) != 600 or any(
            row['native_frame'] != frame['carla_frame'] or frame['video_frame'] != i
            or abs(row['time_s'] - frame['time_s']) > 1e-8
            for i, (row, frame) in enumerate(zip(rows, frames))):
        raise ValueError('Comparison frame join differs')
    if not receipt.get('passed') or not receipt.get('recorded_only') or not receipt.get('originals_preserved'):
        raise ValueError('Comparison saved proof incomplete')
    entry = next(c for c in read(ROOT / 'execution-manifest.json')['cases']
                 if c['case_id'].endswith('__' + suffix))
    if entry['case_id'] != saved['case_id'] or sha(ROOT / entry['construction']) != entry['construction_sha256']:
        raise ValueError('Comparison selected construction changed')
    construction = read(ROOT / entry['construction'])
    config = read_config(construction)
    road = read(attempt / 'road_geometry.json')
    road_contract = {key: value for key, value in road.items() if key not in (
        'original_source_sha256', 'review_sha256', 'physical_detector_causation_verified',
        'signal_actor_id', 'cross_signal_actor_id')}
    return {'case_id': entry['case_id'], 'road_sha256': source_hashes['road_geometry.json'],
            'road_contract': road_contract, 'signal_actor_ids': (
                road['signal_actor_id'], road['cross_signal_actor_id']),
            'camera_contract': config['cameras'],
            'camera_sha256': [source_hashes[name + '.mkv'] for name in (
                'overview', 'approach', 'reference_corner', 'driver_reference')],
            'rows': rows, 'saved_sha256': sha(path)}


def read_config(construction):
    source = next((item.get('content') for item in construction['files']
                   if item['path'] == 'config.json'), None)
    if source is None:
        raise ValueError('Selected camera configuration absent')
    return json.loads(source)


def validate_original_row_join(raw, row, lawful, road, survey):
    """Independently bind a saved comparison row to raw Native and named review."""
    heads = {head['role']: head['id'] for head in survey.get('signal_actors', [])}
    if set(heads) != {'red', 'arrow', 'cross'}:
        raise ValueError('Original comparison signal survey absent')
    signal = raw.get('signal_readback', {})
    blueprint = str(raw.get('blueprint_id', '')).lower()
    actor_class = 'moped' if 'vespa' in blueprint else 'motorcycle'
    relation = raw.get('road_relation_from_original_body', {})
    fields = {
        'native_frame': raw.get('native_frame'),
        'time_s': raw.get('time_s'),
        'signal_actor_id': heads['red'],
        'cross_signal_actor_id': heads['cross'],
        'ego_face_observed': 'circular_red_green_left_arrow',
        'cross_phase_observed': 'cross_' + str(signal.get('cross')),
        'controller_cycle_count': raw.get('controller_cycle_count_from_readback'),
        'actor_class_observed': actor_class,
        'body_vertices_m': raw.get('body_vertices_m'),
        'speed_mps': raw.get('speed_mps'),
        'entered_intersection': relation.get('entered_intersection_by_body'),
        'pedestrians_in_crosswalk': lawful.get('pedestrians_in_crosswalk'),
        'lawful_traffic_conflict': lawful.get('lawful_traffic_conflict'),
    }
    if (raw.get('source_kind') != 'native_observation'
            or signal.get('red') != 'red' or signal.get('arrow') != 'green'
            or signal.get('cross') not in ('green', 'yellow', 'red')
            or not blueprint.startswith('vehicle.')
            or not any(token in blueprint for token in ('vespa', 'harley', 'kawasaki', 'yamaha'))
            or raw.get('signal_actor_ids') != heads
            or relation.get('source_map_sha256') != survey.get('map_sha256')
            or road.get('signal_actor_id') != heads['red']
            or road.get('cross_signal_actor_id') != heads['cross']
            or any(row.get(key) != value for key, value in fields.items())
            or row.get('detector_request_present') is not True
            or row.get('detector_request_serviced') is not False
            or row.get('other_device_prohibition_observed') is not False
            or not isinstance(lawful.get('source_refs'), list)
            or not lawful['source_refs']
            or any(not isinstance(ref, str) or not ref.strip()
                   for ref in lawful['source_refs'])):
        raise ValueError('Original comparison derived row differs from raw Native or review')


def validate_original_review_observations(review):
    """Recheck the review that supplies derived detector and device fields."""
    refs = ('governing_face_source_refs', 'other_device_source_refs',
            'detector_request_source_refs', 'participant_lawful_status_source_refs')
    if (review.get('governing_face') != 'circular_red_green_left_arrow'
            or review.get('other_device_prohibition_survey') is not False
            or review.get('detector_request_observed') is not True
            or review.get('detector_serviced_before_entry') is not False
            or any(not isinstance(review.get(key), list) or not review[key]
                   or any(not isinstance(ref, str) or not ref.strip()
                          for ref in review[key]) for key in refs)):
        raise ValueError('Original comparison detector, device or face review absent')


def load_original(case_id, attempt, processing):
    """Load an actual saved attempt without using a fixture receipt path."""
    attempt, processing = Path(attempt), Path(processing)
    entry = next((c for c in read(ROOT / 'execution-manifest.json')['cases']
                  if c['case_id'] == case_id), None)
    if entry is None:
        raise ValueError('Comparison case is not selected')
    capture = read(attempt / 'capture' / 'manifest.json')
    if capture.get('source_kind') != 'original_native':
        raise ValueError('Original Native comparison source required')
    selection = read(attempt / 'candidate-selection.json')
    candidate_id = selection.get('candidate_id')
    selected = entry if candidate_id == 'primary' else next(
        (candidate for candidate in entry.get('candidates', [])
         if candidate['id'] == candidate_id), None)
    if selected is None:
        raise ValueError('Comparison candidate is not selected')
    construction = ROOT / selected['construction']
    if sha(construction) != selected['construction_sha256']:
        raise ValueError('Comparison selected construction changed')
    if (selection.get('case_id') != case_id or
            selection.get('construction_sha256') != selected['construction_sha256'] or
            selection.get('manifest_sha256') != sha(ROOT / 'execution-manifest.json')):
        raise ValueError('Comparison candidate selection differs')
    receipt = read(processing)
    if (receipt.get('case_id') != case_id or receipt.get('candidate_id') != candidate_id or
            receipt.get('passed') is not True or
            receipt.get('recorded_only') is not True or
            receipt.get('originals_preserved') is not True or
            receipt.get('timestamp_joins', {}).get('frames') != 600 or
            receipt.get('final_video_checks', {}).get('passed') is not True or
            receipt.get('final_video_checks', {}).get('frames') != 600):
        raise ValueError('Original comparison saved proof incomplete')
    hashes = receipt.get('original_source_hashes', {})
    original_sources = ('native_raw_readback.jsonl', 'video_frames.jsonl',
                        'map-import-survey.json', 'overview.mkv', 'approach.mkv',
                        'reference_corner.mkv', 'driver_reference.mkv')
    for source in (*original_sources, 'source-review.json', 'native_samples.jsonl',
                   'road_geometry.json'):
        path = attempt / source
        if not path.is_file() or sha(path) != hashes.get(source):
            raise ValueError('Original comparison source missing or changed: ' + source)
    review = read(attempt / 'source-review.json')
    if (review.get('review_kind') != 'original_source_review' or
            not isinstance(review.get('reviewer'), str) or
            not review['reviewer'].strip() or
            review.get('source_sha256') != {name: hashes[name] for name in original_sources}):
        raise ValueError('Original comparison source review missing or stale')
    validate_original_review_observations(review)
    rows = [json.loads(line) for line in (attempt / 'native_samples.jsonl').read_text().splitlines()]
    frames = [json.loads(line) for line in (attempt / 'video_frames.jsonl').read_text().splitlines()]
    cameras = ('overview', 'approach', 'reference_corner', 'driver_reference')
    raw = [json.loads(line) for line in (attempt / 'native_raw_readback.jsonl').read_text().splitlines()]
    if len(rows) != 600 or len(frames) != 600 or len(raw) != 600 or any(
            row['native_frame'] != frame.get('native_frame', frame.get('carla_frame')) or
            frame['video_frame'] != i or
            abs(row['time_s'] - frame['time_s']) > 1e-8 or
            source.get('camera_native_frames') != {name: row['native_frame'] for name in cameras} or
            frame.get('camera_native_frames') != {name: row['native_frame'] for name in cameras}
            for i, (source, row, frame) in enumerate(zip(raw, rows, frames))):
        raise ValueError('Original comparison frame join differs')
    road = read(attempt / 'road_geometry.json')
    if (road.get('original_source_sha256') != review['source_sha256'] or
            road.get('review_sha256') != hashes['source-review.json']):
        raise ValueError('Original comparison road review provenance differs')
    lawful = review.get('lawful_conflict_by_frame')
    survey = read(attempt / 'map-import-survey.json')
    if len(raw) != 600 or not isinstance(lawful, list) or len(lawful) != 600:
        raise ValueError('Original comparison raw or reviewed frame coverage differs')
    for source, row, reviewed in zip(raw, rows, lawful):
        if not isinstance(reviewed, dict):
            raise ValueError('Original comparison reviewed participant frame absent')
        validate_original_row_join(source, row, reviewed, road, survey)
    road_contract = {key: value for key, value in road.items() if key not in (
        'original_source_sha256', 'review_sha256', 'physical_detector_causation_verified',
        'signal_actor_id', 'cross_signal_actor_id')}
    config = read_config(read(construction))
    return {'case_id': case_id, 'road_sha256': hashes['road_geometry.json'],
            'road_contract': road_contract, 'signal_actor_ids': (
                road['signal_actor_id'], road['cross_signal_actor_id']),
            'camera_contract': config['cameras'],
            'camera_sha256': [hashes[name + '.mkv'] for name in (
                'overview', 'approach', 'reference_corner', 'driver_reference')],
            'rows': rows, 'saved_sha256': sha(processing)}


def validate_cycle_source(rows):
    """Recount complete phase cycles from each original-shaped sample sequence."""
    if len(rows) != 600:
        raise ValueError('Comparison exact frame count differs')
    first_frame = rows[0].get('native_frame')
    previous_time = -math.inf
    phases = ('cross_green', 'cross_yellow', 'cross_red')
    prior = None
    started = False
    count = 0
    for index, row in enumerate(rows):
        native_frame, time_s = row.get('native_frame'), row.get('time_s')
        if (type(first_frame) is not int or type(native_frame) is not int
                or native_frame != first_frame + index or type(time_s) not in (int, float)
                or not math.isfinite(time_s) or time_s <= previous_time
                or (index and abs(time_s - previous_time - .05) > 1e-4)):
            raise ValueError('Comparison Native frame or time sequence differs at frame ' + str(index))
        previous_time = time_s
        phase = row.get('cross_phase_observed')
        if phase not in phases:
            raise ValueError('Comparison observed phase source absent at frame ' + str(index))
        if row.get('ego_face_observed') != 'circular_red_green_left_arrow':
            raise ValueError('Comparison governing face source differs at frame ' + str(index))
        if row.get('other_device_prohibition_observed') is not False:
            raise ValueError('Comparison prohibiting-device source differs at frame ' + str(index))
        if row.get('detector_request_present') is not True or row.get('detector_request_serviced') is not False:
            raise ValueError('Comparison detector request source differs at frame ' + str(index))
        if phase != prior:
            if not started:
                if phase == 'cross_green':
                    started = True
            else:
                expected = {'cross_green': 'cross_yellow', 'cross_yellow': 'cross_red',
                            'cross_red': 'cross_green'}[prior]
                if phase != expected:
                    raise ValueError('Comparison incomplete phase cycle at frame ' + str(index))
                if prior == 'cross_red':
                    count += 1
            prior = phase
        if row.get('controller_cycle_count') != count:
            raise ValueError('Comparison cycle count differs from observed phases at frame ' + str(index))
    return count


def compare(first, second, kind):
    if first['road_contract'] != second['road_contract']:
        raise ValueError('Comparison changed fixed road source contract')
    if first['camera_contract'] != second['camera_contract']:
        raise ValueError('Comparison changed fixed camera source contract')
    left, right = first['rows'], second['rows']
    validate_cycle_source(left)
    validate_cycle_source(right)
    fixed = ('ego_face_observed', 'actor_class_observed', 'detector_request_present',
             'detector_request_serviced', 'other_device_prohibition_observed')
    for i, (a, b) in enumerate(zip(left, right)):
        if ((a.get('signal_actor_id'), a.get('cross_signal_actor_id')) != first['signal_actor_ids']
                or (b.get('signal_actor_id'), b.get('cross_signal_actor_id')) != second['signal_actor_ids']):
            raise ValueError('Comparison signal actor differs from its own road source at frame ' + str(i))
        if any(a.get(field) != b.get(field) for field in fixed):
            raise ValueError('Comparison changed fixed signal or actor source at frame ' + str(i))
    if kind == 'cycle_wait':
        if any(a['pedestrians_in_crosswalk'] != b['pedestrians_in_crosswalk']
               or a['lawful_traffic_conflict'] != b['lawful_traffic_conflict']
               for a, b in zip(left, right)):
            raise ValueError('Cycle contrast changed participant schedule')
    else:
        if any(a['controller_cycle_count'] != b['controller_cycle_count']
               for a, b in zip(left, right)):
            raise ValueError('Yield contrast changed cycle history')
        if any(a['pedestrians_in_crosswalk'] != b['pedestrians_in_crosswalk']
               or a['lawful_traffic_conflict'] != b['lawful_traffic_conflict']
               for a, b in zip(left, right)):
            raise ValueError('Yield contrast changed participant schedule')
    def entry(rows):
        return next((i for i, row in enumerate(rows) if row['entered_intersection']), None)
    a, b = entry(left), entry(right)
    if a is None or b is None:
        raise ValueError('Comparison has no measured intersection entry')
    if kind == 'cycle_wait':
        if (left[a]['controller_cycle_count'], right[b]['controller_cycle_count']) != (2, 1):
            raise ValueError('Cycle comparison lacks two-versus-one source contrast')
    elif kind == 'yield_clearance':
        def conflict(row):
            return row['pedestrians_in_crosswalk'] or row['lawful_traffic_conflict']
        if (left[a]['controller_cycle_count'], right[b]['controller_cycle_count']) != (2, 2):
            raise ValueError('Yield comparison changed entry cycle count')
        if conflict(left[a]) or not conflict(right[b]):
            raise ValueError('Yield comparison lacks clear-versus-occupied entry')
    else:
        raise ValueError('Unknown comparison kind')
    return {'case_ids': [first['case_id'], second['case_id']], 'entry_frames': [a, b],
            'cycles_at_entry': [left[a]['controller_cycle_count'], right[b]['controller_cycle_count']],
            'kind': kind, 'fixed_road_sha256': first['road_sha256'],
            'saved_proof_sha256': [first['saved_sha256'], second['saved_sha256']],
            'diagnostic_only': True, 'original_native_verified': False}


def audit_original(first_case, first_attempt, first_processing,
                   second_case, second_attempt, second_processing, kind, output):
    expected = {
        'cycle_wait': ('probe_1', 'probe_2'),
        'yield_clearance': ('yield_wait_for_clearance', 'yield_enter_during_occupancy'),
    }
    if kind not in expected or (first_case, second_case) != tuple(
            ROOT.name + '__' + suffix for suffix in expected[kind]):
        raise ValueError('Original comparison pair differs from the exact case plan')
    first = load_original(first_case, first_attempt, first_processing)
    second = load_original(second_case, second_attempt, second_processing)
    value = compare(first, second, kind)
    value['original_native_verified'] = True
    value['diagnostic_only'] = False
    value['physical_acceptance_claimed'] = False
    value['legal_acceptance_claimed'] = False
    output = Path(output)
    if output.exists():
        raise ValueError('Retain previous comparison audit')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(value, indent=2) + '\n')
    return value


def prove():
    sources = {suffix: load(suffix) for suffix in SUFFIXES}
    pairs = [compare(sources['probe_1'], sources['probe_2'], 'cycle_wait'),
             compare(sources['yield_wait_for_clearance'], sources['yield_enter_during_occupancy'], 'yield_clearance')]
    negatives = 0
    def reject(change, left, right, kind, expected):
        nonlocal negatives
        try:
            changed_left, changed_right = change(left, right)
            compare(changed_left, changed_right, kind)
        except ValueError as error:
            if expected not in str(error):
                raise
            negatives += 1
        else:
            raise ValueError('Comparison mutation was accepted')
    def bad_road(left, right):
        return left, {**right, 'road_contract': {'changed': True}}
    def bad_camera(left, right):
        return left, {**right, 'camera_contract': [{'changed': True}]}
    def bad_face(left, right):
        rows = [dict(row) for row in right['rows']]
        rows[0]['ego_face_observed'] = 'changed'
        return left, {**right, 'rows': rows}
    def bad_actor_binding(left, right):
        rows = [dict(row) for row in right['rows']]
        rows[0]['signal_actor_id'] = -1
        return left, {**right, 'rows': rows}
    def bad_cycle(left, right):
        rows = [dict(row) for row in right['rows']]
        for row in rows:
            if row['entered_intersection']:
                row['controller_cycle_count'] = 2
        return left, {**right, 'rows': rows}
    def bad_native_frame(left, right):
        rows = [dict(row) for row in right['rows']]
        rows[40]['native_frame'] += 1
        return left, {**right, 'rows': rows}
    def bad_time(left, right):
        rows = [dict(row) for row in right['rows']]
        rows[40]['time_s'] = rows[39]['time_s']
        return left, {**right, 'rows': rows}
    def bad_time_step(left, right):
        rows = [dict(row) for row in right['rows']]
        rows[40]['time_s'] += .01
        return left, {**right, 'rows': rows}
    def bad_phase(left, right):
        rows = [dict(row) for row in right['rows']]
        rows[40]['cross_phase_observed'] = 'cross_red'
        return left, {**right, 'rows': rows}
    def bad_prohibition(left, right):
        rows = [dict(row) for row in right['rows']]
        rows[0]['other_device_prohibition_observed'] = True
        return left, {**right, 'rows': rows}
    def bad_yield(left, right):
        rows = [dict(row) for row in right['rows']]
        for row in rows:
            if row['entered_intersection']:
                row['pedestrians_in_crosswalk'] = False
                row['lawful_traffic_conflict'] = False
        return left, {**right, 'rows': rows}
    reject(bad_road, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'changed fixed road')
    reject(bad_camera, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'changed fixed camera')
    reject(bad_face, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'governing face source')
    reject(bad_actor_binding, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'differs from its own road')
    reject(bad_cycle, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'cycle count differs')
    reject(bad_native_frame, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'Native frame or time sequence')
    reject(bad_time, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'Native frame or time sequence')
    reject(bad_time_step, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'Native frame or time sequence')
    reject(bad_phase, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'incomplete phase cycle')
    reject(bad_prohibition, sources['probe_1'], sources['probe_2'], 'cycle_wait', 'prohibiting-device source')
    reject(bad_yield, sources['yield_wait_for_clearance'], sources['yield_enter_during_occupancy'],
           'yield_clearance', 'changed participant schedule')
    raw = {'source_kind': 'native_observation', 'native_frame': 1, 'time_s': .05,
           'signal_readback': {'red': 'red', 'arrow': 'green', 'cross': 'green'},
           'blueprint_id': 'vehicle.harley-davidson.low_rider',
           'signal_actor_ids': {'red': 1, 'arrow': 2, 'cross': 3},
           'controller_cycle_count_from_readback': 0,
           'road_relation_from_original_body': {
               'source_map_sha256': 'map', 'entered_intersection_by_body': False},
           'body_vertices_m': [[0, 0, 0]] * 8, 'speed_mps': 0.0}
    reviewed = {'pedestrians_in_crosswalk': False, 'lawful_traffic_conflict': False,
                'source_refs': ['participant review']}
    road = {'signal_actor_id': 1, 'cross_signal_actor_id': 3}
    survey = {'signal_actors': [{'role': key, 'id': value} for key, value in
                                raw['signal_actor_ids'].items()], 'map_sha256': 'map'}
    row = {'native_frame': 1, 'time_s': .05, 'signal_actor_id': 1,
           'cross_signal_actor_id': 3,
           'ego_face_observed': 'circular_red_green_left_arrow',
           'cross_phase_observed': 'cross_green', 'controller_cycle_count': 0,
           'actor_class_observed': 'motorcycle',
           'body_vertices_m': raw['body_vertices_m'], 'speed_mps': 0.0,
           'entered_intersection': False, 'pedestrians_in_crosswalk': False,
           'lawful_traffic_conflict': False, 'detector_request_present': True,
           'detector_request_serviced': False,
           'other_device_prohibition_observed': False}
    validate_original_row_join(raw, row, reviewed, road, survey)
    sample_review = {
        'governing_face': 'circular_red_green_left_arrow',
        'governing_face_source_refs': ['camera source'],
        'other_device_prohibition_survey': False,
        'other_device_source_refs': ['device survey'],
        'detector_request_observed': True,
        'detector_request_source_refs': ['detector readback'],
        'detector_serviced_before_entry': False,
        'participant_lawful_status_source_refs': ['participant review'],
    }
    validate_original_review_observations(sample_review)
    for field, value in (
            ('governing_face', 'green_only'),
            ('other_device_prohibition_survey', True),
            ('other_device_source_refs', []),
            ('detector_request_observed', False),
            ('detector_request_source_refs', ['']),
            ('detector_serviced_before_entry', True),
            ('participant_lawful_status_source_refs', None)):
        changed_review = dict(sample_review)
        changed_review[field] = value
        try:
            validate_original_review_observations(changed_review)
        except ValueError as error:
            if 'detector, device or face review absent' not in str(error):
                raise
            negatives += 1
        else:
            raise ValueError('Original review mutation was accepted: ' + field)
    for changed, field, value in ((raw, 'native_frame', 2),
                                  (raw, 'controller_cycle_count_from_readback', 1),
                                  (raw, 'speed_mps', 2.0),
                                  (row, 'detector_request_serviced', True),
                                  (reviewed, 'pedestrians_in_crosswalk', True),
                                  (survey, 'map_sha256', 'changed')):
        mutation = json.loads(json.dumps(changed))
        mutation[field] = value
        args = [raw, row, reviewed, road, survey]
        args[{id(raw): 0, id(row): 1, id(reviewed): 2,
              id(survey): 4}[id(changed)]] = mutation
        try:
            validate_original_row_join(*args)
        except ValueError as error:
            if 'derived row differs' not in str(error):
                raise
            negatives += 1
        else:
            raise ValueError('Original Native source-join mutation was accepted')
    bad_reviewed = dict(reviewed)
    bad_reviewed['source_refs'] = []
    try:
        validate_original_row_join(raw, row, bad_reviewed, road, survey)
    except ValueError as error:
        if 'derived row differs' not in str(error):
            raise
        negatives += 1
    else:
        raise ValueError('Unreferenced lawful-status review was accepted')
    value = {'format': 'c111071-selected-comparison-cpu-v3', 'passed': True,
             'manifest_sha256': sha(ROOT / 'execution-manifest.json'),
             'comparisons': pairs, 'negative_mutations_rejected': negatives,
             'original_native_observed': False, 'legal_acceptance_claimed': False}
    path = ROOT / 'selected-comparison-cpu-proof.json'
    path.write_text(json.dumps(value, indent=2) + '\n')
    print(json.dumps({'comparisons': len(pairs), 'negatives': negatives, 'proof_sha256': sha(path)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--prove', action='store_true')
    for name in ('first-case', 'first-attempt', 'first-processing',
                 'second-case', 'second-attempt', 'second-processing', 'kind', 'output'):
        parser.add_argument('--' + name)
    args = parser.parse_args()
    if args.prove:
        prove()
    else:
        required = ('first_case', 'first_attempt', 'first_processing',
                    'second_case', 'second_attempt', 'second_processing', 'kind', 'output')
        if any(getattr(args, name) is None for name in required):
            parser.error('Original comparison requires two exact cases, attempts, processing receipts, kind and output')
        result = audit_original(*(getattr(args, name) for name in required))
        print(json.dumps({'case_ids': result['case_ids'],
                          'original_native_verified': True, 'physical_acceptance_claimed': False}))
