"""Independent source and pixel audit; actual physical claims require original review."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from geometry import SIGN_NAME
from measure import full_footprint_inside, inside, measure

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
AID = HERE.name
VIEWS = ('overview', 'approach', 'reference_corner', 'driver_reference')
SOURCES = ('bicycle-poses.jsonl', 'restriction-context.json', 'video_frames.jsonl',
           'road.xodr', 'trace.jsonl')


def require(value, message):
    if not value:
        raise ValueError(message)


def source(root, name):
    root = Path(root).resolve()
    candidate = root / name
    require(not candidate.is_symlink(), 'Missing delivery source: ' + name)
    path = candidate.resolve()
    require(root in path.parents and path.is_file(), 'Missing delivery source: ' + name)
    return path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_sealed_sources(seal, paths):
    require(all(seal.get('sources', {}).get(name) == sha(path) for name, path in paths.items()),
            'Sealed original source hash differs')


def check_reported_measurements(result, observed):
    require(result.get('measured_values') == observed,
            'Original bicycle reported measurements differ from saved sources')


def check_observed_behavior(observed, behavior):
    total = observed.get('moving_sidewalk_frames')
    mounted = observed.get('mounted_moving_sidewalk_frames')
    walking = observed.get('dismounted_moving_sidewalk_frames')
    unverified = observed.get('posture_unverified_frames')
    require(all(type(value) is int and 0 <= value <= 600
                for value in (total, mounted, walking, unverified)) and
            total > 0 and mounted + walking == total and unverified == 0,
            'Original bicycle sidewalk posture source incomplete')
    if behavior == 'mounted_sidewalk':
        require(mounted == total and walking == 0,
                'Original bicycle mounted behavior not observed')
    elif behavior == 'walk_cycle':
        require(walking == total and mounted == 0,
                'Original bicycle walking behavior not observed')
    else:
        raise ValueError('Original bicycle controlled behavior differs')


def decode(path, size):
    probe = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                            '-show_entries', 'stream=nb_read_frames,width,height,r_frame_rate,codec_name',
                            '-of', 'json', str(path)], capture_output=True, text=True, timeout=180)
    require(probe.returncode == 0, 'Full video decode failed')
    streams = json.loads(probe.stdout).get('streams', [])
    require(len(streams) == 1, 'Full video source inventory differs')
    stream = streams[0]
    require(stream.get('codec_name') == 'ffv1', 'Full video codec is not FFV1')
    require(stream.get('nb_read_frames') == '600' and stream.get('r_frame_rate') == '20/1',
            'Full video frame count or rate differs')
    require((stream.get('width'), stream.get('height')) == size,
            'Full video dimensions differ')
    pixels = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                             '-i', str(path), '-frames:v', '1', '-f', 'rawvideo',
                             '-pix_fmt', 'rgb24', '-'], capture_output=True, timeout=180)
    require(pixels.returncode == 0 and len(pixels.stdout) == size[0] * size[1] * 3,
            'Actual decoded pixels absent')
    return {'frames': 600, 'rate_hz': 20, 'codec': 'ffv1', 'width': size[0], 'height': size[1],
            'sha256': sha(path), 'first_frame_rgb_sha256': hashlib.sha256(pixels.stdout).hexdigest()}


def check_camera_pixels(path, size, frame_rows, name, frames=600):
    """Bind every lossless decoded BGRA frame to its acquisition-time hash."""
    require(len(frame_rows) == frames and frames > 0,
            'Original camera frame map length differs')
    expected = []
    for index, row in enumerate(frame_rows):
        hashes = row.get('camera_bgra_sha256', {})
        digest = hashes.get(name) if isinstance(hashes, dict) else None
        require(row.get('video_frame') == index and isinstance(digest, str) and
                len(digest) == 64 and all(c in '0123456789abcdef' for c in digest),
                'Original camera acquisition hash missing')
        expected.append(digest)
    process = subprocess.Popen(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                                '-i', str(path), '-f', 'rawvideo', '-pix_fmt', 'bgra', '-'],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    frame_size = size[0] * size[1] * 4
    try:
        for index, digest in enumerate(expected):
            pixels = process.stdout.read(frame_size)
            require(len(pixels) == frame_size and hashlib.sha256(pixels).hexdigest() == digest,
                    f'Original camera decoded pixels differ: {name} frame {index}')
        require(process.stdout.read(1) == b'', 'Original camera decoded frame count differs')
        require(process.wait(timeout=180) == 0, 'Original camera pixel decode failed')
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()
        process.stderr.close()
    return {'camera': name, 'checked_frames': frames,
            'acquisition_hashes_sha256': hashlib.sha256(''.join(expected).encode()).hexdigest()}


def check_reviewed_behavior_frames(review, poses, context, footprint='rider'):
    """Require visual review of center and full-footprint motion boundaries."""
    require(footprint in ('rider', 'device'), 'Unknown original footprint source')
    moving = [index for index, row in enumerate(poses)
              if inside(row['rider_xy_m'], context['sidewalk_xy_m']) and
              math.hypot(*row['velocity_xy_mps']) > .25]
    require(moving, 'Original moving sidewalk behavior source missing')
    footprint_moving = []
    for index in moving:
        row = poses[index]
        if footprint == 'device':
            row = {**row,
                   'rider_bbox_extent_xyz_m': row.get('device_bbox_extent_xyz_m'),
                   'rider_bbox_center_xyz_m': row.get('device_bbox_center_xyz_m')}
        if full_footprint_inside(row, context['sidewalk_xy_m']):
            footprint_moving.append(index)
    require(footprint_moving, 'Original moving bicycle full footprint absent from sidewalk')
    frames = review.get('reviewed_frames')
    require(isinstance(frames, list) and
            all(type(frame) is int and 0 <= frame < len(poses) for frame in frames) and
            {moving[0], moving[-1], footprint_moving[0], footprint_moving[-1]} <= set(frames),
            'Original moving sidewalk boundary frames absent from pixel review')
    return {'first_moving_sidewalk_frame': moving[0],
            'last_moving_sidewalk_frame': moving[-1],
            'first_full_footprint_moving_sidewalk_frame': footprint_moving[0],
            'last_full_footprint_moving_sidewalk_frame': footprint_moving[-1]}


def check_original_road_context(road_text, context):
    """Join the original OpenDRIVE sidewalk and sign to the measured context."""
    try:
        root = ET.fromstring(road_text)
        roads = root.findall('road')
        require(len(roads) == 1, 'Original bicycle road source differs')
        road = roads[0]
        geometry = road.find('planView/geometry')
        lanes = road.findall('lanes/laneSection/right/lane')
        sign = road.find('signals/signal')
        require(road.get('id') == '1' and road.get('name') == 'Fremont Street' and
                float(road.get('length')) == 160 and geometry is not None and
                geometry.find('line') is not None and
                all(float(geometry.get(key)) == value for key, value in
                    (('x', -80), ('y', 0), ('hdg', 0), ('length', 160))) and
                [(lane.get('id'), lane.get('type')) for lane in lanes] ==
                [('-1', 'driving'), ('-2', 'sidewalk')] and
                [float(lane.find('width').get('a')) for lane in lanes] == [3.5, 3.0] and
                sign is not None and
                all(sign.get(key) == value for key, value in
                    (('id', '100'), ('name', SIGN_NAME), ('orientation', '+'),
                     ('type', 'sidewalk_cycle_prohibition'),
                     ('subtype', 'bicycle_ebicycle_escooter'))) and
                float(sign.get('s')) == 25 and float(sign.get('t')) == -6.2 and
                context.get('street_name') == road.get('name') and
                context.get('sign_id') == sign.get('id') and
                context.get('sign_text') == sign.get('name') and
                context.get('sign_orientation') == 'positive_s' and
                context.get('sign_x_m') == -55 and
                context.get('sidewalk_xy_m') ==
                [[-60, -6.5], [60, -6.5], [60, -3.5], [-60, -3.5]],
                'Original bicycle road, sidewalk or sign source differs')
        sign_survey = context.get('native_sign_survey')
        require(isinstance(sign_survey, dict) and
                all(sign_survey.get(key) == sign.get(key) for key in
                    ('id', 'name', 'orientation', 'type', 'subtype', 's', 't')),
                'Original bicycle Native sign survey differs')
        waypoints = context.get('native_sidewalk_survey')
        require(isinstance(waypoints, list) and len(waypoints) == 3,
                'Original bicycle Native sidewalk survey differs')
        for waypoint, expected_x in zip(waypoints, (-40, 0, 40)):
            xyz = waypoint.get('native_xyz_m') if isinstance(waypoint, dict) else None
            require(isinstance(waypoint, dict) and
                    waypoint.get('requested_x_m') == expected_x and
                    waypoint.get('road_id') == 1 and waypoint.get('lane_id') == -2 and
                    isinstance(xyz, list) and len(xyz) == 3 and
                    all(type(value) in (int, float) and math.isfinite(value)
                        for value in xyz) and
                    abs(xyz[0] - expected_x) <= 1 and abs(xyz[1] + 5) <= 1 and
                    inside(xyz[:2], context['sidewalk_xy_m']),
                    'Original bicycle Native sidewalk survey differs')
    except (ET.ParseError, TypeError, AttributeError, ValueError) as error:
        raise ValueError('Original bicycle road, sidewalk or sign source differs') from error
    return {'road_id': 1, 'sidewalk_lane_id': -2, 'sidewalk_width_m': 3.0,
            'sign_id': '100', 'sign_source_joined': True}


def check_original_full_footprint(observed):
    require(type(observed.get('full_footprint_moving_sidewalk_frames')) is int and
            observed['full_footprint_moving_sidewalk_frames'] > 0,
            'Original moving bicycle full footprint absent from sidewalk')


def audit(root, case, diagnostic=False):
    require(case in (AID + '__controlled_1', AID + '__controlled_2'),
            'Wrong Fremont sidewalk delivery case')
    root = Path(root).resolve()
    paths = {name: source(root, name) for name in SOURCES}
    context = json.loads(paths['restriction-context.json'].read_text())
    behavior = 'walk_cycle' if case.endswith('_1') else 'mounted_sidewalk'
    require(context.get('controlled_behavior') == behavior,
            'Original controlled behavior differs')
    observed = measure(paths['bicycle-poses.jsonl'], paths['restriction-context.json'],
                       paths['video_frames.jsonl'])
    trace = [json.loads(line) for line in paths['trace.jsonl'].read_text().splitlines()]
    poses = [json.loads(line) for line in paths['bicycle-poses.jsonl'].read_text().splitlines()]
    require(len(trace) == len(poses) == 600 and all(
        trace[i].get('frame') == poses[i].get('native_frame') and
        abs(trace[i].get('time_s', -1) - poses[i]['time_s']) < 1e-6
        for i in range(600)), 'Original cycle trace join failed')
    require(observed['sidewalk_occupied_frames'] > 0,
            'Original sidewalk occupancy source absent')
    if diagnostic:
        video = decode(source(root, 'diagnostic.mkv'), (64, 36))
        return {'format': 'worker-c230207-source-audit-v1', 'case_id': case,
                'diagnostic_fixture': True, 'native_executed': False,
                'source_join_frames': 600, 'synthetic_pixel_decode': video,
                'physical_acceptance_claimed': False, 'legal_verdict_claimed': False}
    check_original_full_footprint(observed)
    check_observed_behavior(observed, behavior)
    road_context = check_original_road_context(paths['road.xodr'].read_text(), context)
    frame_rows = [json.loads(line) for line in paths['video_frames.jsonl'].read_text().splitlines()]
    videos = {name: decode(source(root, name + '.mkv'),
                           (1920, 1080) if name == 'overview' else (1280, 720))
              for name in VIEWS}
    camera_pixels = {name: check_camera_pixels(source(root, name + '.mkv'),
                       (1920, 1080) if name == 'overview' else (1280, 720),
                       frame_rows, name) for name in VIEWS}
    review_path = source(root, 'fremont-original-review.json')
    review = json.loads(review_path.read_text())
    require(review.get('original_pixel_reviewed') is True and
            review.get('named_geography_verified') is True and
            review.get('sign_face_three_class_text_verified') is True and
            review.get('bicycle_class_independently_verified') is True and
            review.get('sidewalk_occupancy_reviewed') is True and
            review.get('operator_posture_reviewed') is True,
            'Original sidewalk, sign, device or posture review missing')
    require(review.get('observed_behavior') == behavior,
            'Original operator behavior differs from selected case')
    reviewed_behavior = check_reviewed_behavior_frames(review, poses, context)
    require(review.get('video_sha256') == {name + '.mkv': videos[name]['sha256'] for name in VIEWS}
            and review.get('source_sha256') == {name: sha(path) for name, path in paths.items()},
            'Original source review hash differs')
    result = json.loads(source(root, 'result.json').read_text())
    check_reported_measurements(result, observed)
    require(result.get('case_id') == case and result.get('maneuver_completed') is True and
            result.get('physical_checks', {}).get('maneuver', {}).get('status') == 'met',
            'Original Native physical completion unverified')
    seal = json.loads(source(root, 'capture-seal.json').read_text())
    require(seal.get('provenance_kind') == 'native' and seal.get('diagnostic_fixture') is False,
            'Sealed original Native source missing')
    check_sealed_sources(seal, paths)
    return {'format': 'worker-c230207-source-audit-v1', 'case_id': case,
            'passed': True, 'native_executed': True,
            'checks': ['native_source', 'all_participants', 'time_join',
                       'full_video_decode', 'actual_pixels', 'all_camera_pixels_bound_to_acquisition',
                       'physical_completion'],
            'source_sha256': {name: sha(path) for name, path in paths.items()},
            'video_decode': videos, 'camera_pixel_binding': camera_pixels,
            'reviewed_behavior_frames': reviewed_behavior,
            'road_context': road_context,
            'review_sha256': sha(review_path),
            'legal_verdict_claimed': False}


def selftest(case, negative=False):
    require(case in (AID + '__controlled_1', AID + '__controlled_2'),
            'Wrong selftest case')
    stem = 'walk_cycle' if case.endswith('_1') else 'mounted_sidewalk'
    with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work',
                                     prefix='c230207-delivery-audit-') as directory:
        root = Path(directory)
        for name in SOURCES:
            shutil.copyfile(HERE / 'diagnostic-source' / stem / name, root / name)
        if not negative:
            paths = {name: root / name for name in SOURCES}
            seal = {'sources': {name: sha(path) for name, path in paths.items()}}
            check_sealed_sources(seal, paths)
            broken = {'sources': dict(seal['sources'], **{'trace.jsonl': '0' * 64})}
            try:
                check_sealed_sources(broken, paths)
            except ValueError as error:
                require('Sealed original source hash differs' in str(error), 'Wrong seal rejection')
            else:
                raise AssertionError('Changed original source hash accepted')
        if negative:
            (root / 'restriction-context.json').unlink()
        else:
            subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                            '-f', 'lavfi', '-i', 'color=c=black:s=64x36:r=20',
                            '-frames:v', '600', '-an', '-c:v', 'ffv1', '-threads', '1',
                            str(root / 'diagnostic.mkv')], check=True, timeout=180)
        return audit(root, case, diagnostic=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--attempt')
    parser.add_argument('--selftest', action='store_true')
    parser.add_argument('--negative-selftest', action='store_true')
    args = parser.parse_args()
    result = selftest(args.case, args.negative_selftest) if (
        args.selftest or args.negative_selftest) else audit(args.attempt, args.case)
    print(json.dumps(result, sort_keys=True))
