"""Independent source review for rider sign, posture, movement and pixels."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

ASSIGNMENT = 'training__C104538__LVMC-11-40-080__cycle_or_scooter_operator'
KINDS = {'controlled_1': 'mounted-obey', 'controlled_2': 'mounted-turn',
         'controlled_3': 'dismounted-turn'}
for _machine in ('electric_bicycle', 'electric_scooter'):
    KINDS.update({f'{_machine}_obey': 'mounted-obey',
                  f'{_machine}_turn': 'mounted-turn',
                  f'{_machine}_dismount': 'dismounted-turn'})
VIEWS = ('overview', 'approach', 'reference_corner', 'driver_reference')
VIEW_SIZES = {'overview': (1920, 1080), 'approach': (1280, 720),
              'reference_corner': (1280, 720), 'driver_reference': (1280, 720)}
ELECTRIC_CLASS_SOURCES = {
    'electric_bicycle': ['NRS-484B-017', 'NRS-484A-081'],
    'electric_scooter': ['NRS-484B-018', 'NRS-484A-082', 'NRS-482-0295'],
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source(root, name):
    root = Path(root).resolve()
    path = (root / name).resolve()
    require(root in path.parents and path.is_file(), 'Missing delivery source: ' + name)
    return path


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def decode(path, expected=600, expected_size=None):
    run = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                          '-show_entries', 'stream=nb_read_frames,width,height,r_frame_rate',
                          '-of', 'json', str(path)],
                         capture_output=True, text=True, timeout=180)
    streams = json.loads(run.stdout).get('streams', []) if run.returncode == 0 else []
    require(len(streams) == 1, 'Full video stream inventory differs')
    stream = streams[0]
    try:
        frames = int(stream['nb_read_frames'])
        width, height = int(stream['width']), int(stream['height'])
        numerator, denominator = map(int, stream['r_frame_rate'].split('/'))
        rate = numerator / denominator
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError('Full video metadata missing') from exc
    require(frames == expected and rate == 20 and
            (expected_size is None or (width, height) == expected_size),
            'Full video frame, size or rate differs')
    stamps_run = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                 '-show_frames',
                                 '-show_entries', 'frame=best_effort_timestamp_time',
                                 '-of', 'json', str(path)],
                                capture_output=True, text=True, timeout=180)
    try:
        stamps = [float(frame['best_effort_timestamp_time']) for frame in
                  json.loads(stamps_run.stdout)['frames']]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError('Full video presentation timestamps missing') from exc
    require(stamps_run.returncode == 0 and len(stamps) == expected and
            all(math.isfinite(stamp) and abs(stamp - i / 20) <= 0.001
                for i, stamp in enumerate(stamps)),
            'Full video presentation timebase differs')
    decoded = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                              '-i', str(path), '-map', '0:v:0', '-an', '-f', 'null', '-'],
                             capture_output=True, text=True, timeout=180)
    require(decoded.returncode == 0, 'Full video pixel decode failed')
    return {'frames': frames, 'width': width, 'height': height,
            'fps': rate, 'presentation_timestamps_verified': True,
            'sha256': sha(path)}


def check_pixel_presence(marks):
    for field in ('sign_visible', 'rider_visible', 'machine_visible'):
        require(any(row.get(field) is True for row in marks),
                'Original pixel review lacks visible ' + field)


def check_original_timebase(trace, mapping, native, rider):
    """Require one ordered Native tick for each 20 Hz source frame."""
    require(all(len(items) == 600 for items in (trace, mapping, native, rider)),
            'Original Native timebase incomplete')
    first_frame = native[0].get('native_frame')
    first_time = native[0].get('time_s')
    require(type(first_frame) is int and isinstance(first_time, (int, float)) and
            math.isfinite(first_time), 'Original Native timebase invalid')
    for i, (t, m, n, r) in enumerate(zip(trace, mapping, native, rider)):
        frame, stamp = n.get('native_frame'), n.get('time_s')
        require(type(frame) is int and frame == first_frame + i and
                isinstance(stamp, (int, float)) and math.isfinite(stamp) and
                abs(stamp - first_time - i / 20) <= 0.001 and
                m.get('carla_frame') == frame and t.get('frame') == frame and
                r.get('frame') == i and m.get('video_frame') == i,
                'Original Native timebase differs')


def check_review_joins(native, rider, marks, labels=None):
    """Bind each reviewed pixel and rider label to its original Native tick."""
    require(len(native) == len(rider) == len(marks) == 600 and
            (labels is None or len(labels) == 600),
            'Original review time join incomplete')
    for i, (tick, sample, mark) in enumerate(zip(native, rider, marks)):
        require(mark.get('frame') == sample.get('frame') == i and
                mark.get('carla_frame') == tick.get('native_frame'),
                'Original pixel review Native frame join differs')
        if labels is not None:
            label = labels[i]
            time_s = label.get('time_s')
            require(label.get('frame') == i and
                    label.get('actor_id') == sample.get('actor_id') and
                    isinstance(time_s, (int, float)) and math.isfinite(time_s) and
                    abs(time_s - tick['time_s']) < 1e-6,
                    'Original rider review Native time join differs')


def check_original_capture_binding(attempt, review, videos):
    """Independently bind the review to every sealed original camera/source."""
    camera_hashes = {view + '.mkv': videos[view]['sha256'] for view in VIEWS}
    require(review.get('camera_source_sha256') == camera_hashes,
            'Original four-camera review source binding differs')
    seal = json.loads(source(attempt, 'capture-seal.json').read_text())
    require(seal.get('format') == 'worker-sealed-capture' and
            seal.get('provenance_kind') == 'native' and
            seal.get('diagnostic_fixture') is False and
            seal.get('frames') == 600 and
            seal.get('restoration', {}).get('restored') is True,
            'Original Native capture seal differs')
    originals = ('rider_native_samples.jsonl', 'native_samples.jsonl',
                 'video_frames.jsonl', 'authored-sign.json', 'trace.jsonl',
                 'body_history.jsonl', 'capture/evidence.jsonl',
                 *(view + '.mkv' for view in VIEWS))
    for name in originals:
        require(seal.get('sources', {}).get(name) == sha(source(attempt, name)),
                'Original Native sealed source differs: ' + name)
    return sha(source(attempt, 'capture-seal.json'))


def check_electric_class_review(attempt, expected_machine):
    """Independently bind the selected electric class to its sealed source review."""
    require(expected_machine in ELECTRIC_CLASS_SOURCES, 'Unknown electric delivery class')
    binding_path = source(attempt, 'electric-asset-binding.json')
    asset_path = source(attempt, 'electric-asset-review.json')
    seal = json.loads(source(attempt, 'capture-seal.json').read_text())
    binding = json.loads(binding_path.read_text())
    asset = json.loads(asset_path.read_text())
    class_review = asset.get('class_review', {})
    require(asset.get('machine_class') == expected_machine and
            asset.get('source_kind') == 'reviewed_native_asset' and
            bool(asset.get('reviewer')) and
            class_review.get('legal_sources') == ELECTRIC_CLASS_SOURCES[expected_machine] and
            bool(class_review.get('reviewer')) and
            class_review.get('conclusion') == expected_machine and
            binding.get('machine_class') == expected_machine and
            binding.get('blueprint_id') == asset.get('blueprint_id') and
            binding.get('classification_review_record_bound') is True and
            binding.get('legal_verdict_claimed') is False and
            seal.get('sources', {}).get('electric-asset-binding.json') == sha(binding_path) and
            seal.get('sources', {}).get('electric-asset-review.json') == sha(asset_path),
            'Reviewed electric Native class record differs')
    refs = asset.get('source_refs')
    bound = binding.get('review_source_sha256')
    require(isinstance(refs, list) and bool(refs) and isinstance(bound, dict) and
            len(refs) == len(bound), 'Reviewed electric class sources missing')
    seen = set()
    for ref in refs:
        relative = ref.get('path') if isinstance(ref, dict) else None
        require(isinstance(relative, str) and relative not in seen and
                relative in bound and ref.get('sha256') == bound[relative],
                'Reviewed electric class source reference differs')
        seen.add(relative)
        name = 'electric-asset-sources/' + relative
        target = source(attempt, name)
        require(sha(target) == bound[relative] and
                seal.get('sources', {}).get(name) == bound[relative],
                'Reviewed electric asset source differs')
    return {'machine_class': expected_machine, 'source_count': len(seen),
            'class_record_sha256': sha(asset_path), 'binding_sha256': sha(binding_path)}


def check_sources(attempt, case, diagnostic=False):
    suffix = case.rsplit('__', 1)[-1]
    require(case == ASSIGNMENT + '__' + suffix and suffix in KINDS, 'Wrong delivery case')
    attempt = Path(attempt)
    paths = {name: source(attempt, name) for name in
             ('trace.jsonl', 'video_frames.jsonl', 'native_samples.jsonl',
              'rider_native_samples.jsonl', 'sign-review.json', 'pixel_review.jsonl')}
    trace, mapping, native, rider, marks = (rows(paths[name]) for name in
        ('trace.jsonl', 'video_frames.jsonl', 'native_samples.jsonl',
         'rider_native_samples.jsonl', 'pixel_review.jsonl'))
    require(all(len(item) == 600 for item in (trace, mapping, native, rider, marks)),
            'Native/rider/pixel time join incomplete')
    check_original_timebase(trace, mapping, native, rider)
    check_review_joins(native, rider, marks)
    expected_machine = suffix.rsplit('_', 1)[0] if suffix.startswith(('electric_bicycle_', 'electric_scooter_')) else 'bicycle'
    require(all(row.get('machine_class') == expected_machine for row in rider),
            'Delivery machine class differs from selected case')
    for i, (t, m, n, r, pixel) in enumerate(zip(trace, mapping, native, rider, marks)):
        require(m.get('video_frame') == r.get('frame') == pixel.get('frame') == i and
                m.get('carla_frame') == t.get('frame') == n.get('native_frame') and
                abs(t['time_s'] - m['time_s']) < 1e-6 and
                abs(n['time_s'] - m['time_s']) < 1e-6 and
                abs(r['time_s'] - m['time_s']) < 1e-6,
                'Native/rider/pixel time join differs')
        require(type(pixel.get('sign_visible')) is bool and
                type(pixel.get('rider_visible')) is bool and
                type(pixel.get('machine_visible')) is bool,
                'Original pixel marks incomplete')
    check_pixel_presence(marks)
    review = json.loads(paths['sign-review.json'].read_text())
    require(review.get('native_samples_sha256') == sha(paths['native_samples.jsonl']) and
            review.get('frame_map_sha256') == sha(paths['video_frames.jsonl']) and
            review.get('rider_samples_sha256') == sha(paths['rider_native_samples.jsonl']) and
            review.get('pixel_review_sha256') == sha(paths['pixel_review.jsonl']),
            'Original review source hash differs')
    require(review.get('sign_code') == 'no_u_turn' and
            review.get('governs_approach') is True,
            'Applicable prohibition device unverified')
    if diagnostic:
        return {'case_id': case, 'diagnostic_fixture': True, 'join_frames': 600,
                'original_native_observed': False, 'physical_acceptance_claimed': False}
    labels_path = source(attempt, 'rider-review.jsonl')
    labels = rows(labels_path)
    require(len(labels) == 600 and review.get('rider_review_sha256') == sha(labels_path),
            'Original rider review source binding differs')
    check_review_joins(native, rider, marks, labels)
    if expected_machine != 'bicycle':
        check_electric_class_review(attempt, expected_machine)
    require(review.get('source_kind') == 'original_camera_sign_and_rider_review' and
            review.get('reviewed_from_original_pixels') is True and
            review.get('official_device_verified') is True and
            review.get('rider_posture_verified') is True,
            'Original sign/rider pixel and designation review missing')
    if suffix == 'controlled_3' or suffix.endswith('_dismount'):
        dismount = next((i for i, row in enumerate(labels) if row['mounted'] is False), None)
        turning = next((i for i, row in enumerate(labels) if row['u_turn_active'] is True), None)
        require(dismount is not None and turning is not None and dismount < turning and
                all(row['walking_machine'] is True and row['mounted'] is False
                    for row in labels if row['u_turn_active'] is True) and
                review.get('pedestrian_rule_compliance_verified') is True,
                'Original dismount or pedestrian-rule conduct unverified')
    videos = {view: decode(source(attempt, view + '.mkv'),
                           expected_size=VIEW_SIZES[view]) for view in VIEWS}
    primary = decode(source(attempt, 'raw.mkv'))
    require(review.get('approach_video_sha256') == videos['approach']['sha256'],
            'Original approach pixels differ from review')
    seal_hash = check_original_capture_binding(attempt, review, videos)
    result = json.loads(source(attempt, 'result.json').read_text())
    require(result.get('case_id') == case and result.get('provenance_kind') != 'synthetic_fixture'
            and result.get('maneuver_completed') is True,
            'Original Native physical completion unverified')
    return {'format': 'worker-delivery-audit', 'case_id': case, 'passed': True,
            'checks': ['native_source', 'all_participants', 'time_join',
                       'full_video_decode', 'four_camera_review_binding',
                       'sealed_original_sources', 'actual_pixels', 'physical_completion'],
            'source_hashes': {name: sha(path) for name, path in paths.items()},
            'source_decodes': videos, 'primary_decode': primary,
            'capture_seal_sha256': seal_hash,
            'legal_verdict_claimed': False}


def selftest(case, negative):
    here = Path(__file__).resolve().parents[1]
    repo = here.parents[1]
    suffix = case.rsplit('__', 1)[-1]
    require(case == ASSIGNMENT + '__' + suffix and suffix in KINDS, 'Wrong selftest case')
    package = here / ('v2-' + KINDS[suffix] + '-primary-source')
    electric_rider = here / 'electric-drafts' / suffix / 'rider_native_samples.jsonl'
    with tempfile.TemporaryDirectory(dir=repo / '.runtime-work', prefix='c104538-rider-audit-') as tmp:
        stage = Path(tmp)
        for name in ('trace.jsonl', 'video_frames.jsonl', 'native_samples.jsonl',
                     'rider_native_samples.jsonl'):
            origin = electric_rider if name == 'rider_native_samples.jsonl' and suffix.startswith(('electric_bicycle_', 'electric_scooter_')) else package / name
            (stage / name).write_bytes(origin.read_bytes())
        original = rows(stage / 'native_samples.jsonl')
        marks = [{'frame': i, 'carla_frame': original[i]['native_frame'],
                  'sign_visible': True, 'rider_visible': True,
                  'machine_visible': True} for i in range(600)]
        (stage / 'pixel_review.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in marks))
        packet = {'source_kind': 'synthetic_diagnostic', 'sign_code': 'no_u_turn',
                  'governs_approach': True,
                  'native_samples_sha256': sha(stage / 'native_samples.jsonl'),
                  'frame_map_sha256': sha(stage / 'video_frames.jsonl'),
                  'rider_samples_sha256': sha(stage / 'rider_native_samples.jsonl'),
                  'pixel_review_sha256': sha(stage / 'pixel_review.jsonl')}
        (stage / 'sign-review.json').write_text(json.dumps(packet) + '\n')
        if negative:
            (stage / 'rider_native_samples.jsonl').unlink()
        result = check_sources(stage, case, diagnostic=True)
        if not negative:
            video = stage / 'decode-test.mkv'
            subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                            '-f', 'lavfi', '-i', 'color=c=black:s=64x36:r=20',
                            '-frames:v', '600', '-an', '-c:v', 'ffv1', '-threads', '1',
                            str(video)], check=True, timeout=180)
            result['decode'] = decode(video)
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--attempt')
    parser.add_argument('--selftest', action='store_true')
    parser.add_argument('--negative-selftest', action='store_true')
    args = parser.parse_args()
    if args.selftest or args.negative_selftest:
        result = selftest(args.case, args.negative_selftest)
    else:
        require(args.attempt, 'Original attempt required')
        result = check_sources(args.attempt, args.case)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
