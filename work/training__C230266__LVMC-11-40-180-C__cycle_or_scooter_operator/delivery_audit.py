"""Independent original sidewalk encounter audit; CPU tests reject diagnostics."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess

CHECKS = ('native_source', 'all_participants', 'time_join',
          'full_video_decode', 'actual_pixels', 'physical_completion')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source(root, name):
    candidate = root / name
    if candidate.is_symlink():
        raise ValueError('Missing original source: ' + name)
    path = candidate.resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError('Missing original source: ' + name)
    return path


def check_result(result, case):
    if (result.get('case_id') != case or result.get('provenance_kind') != 'native'
            or result.get('diagnostic_fixture') is not False):
        raise ValueError('Missing original source: exact Native sidewalk result')
    if result.get('behavior_attempted') is not True or result.get('maneuver_completed') is not True:
        raise ValueError('Original sidewalk pass incomplete')
    measured = result.get('measured_values', {})
    if measured.get('source_kind') != 'live_external_microphone':
        raise ValueError('Original live pedestrian microphone source missing')
    if (measured.get('rider_id') is None or measured.get('pedestrian_id') is None
            or type(measured.get('minimum_lateral_footprint_gap_m')) not in (int, float)
            or not math.isfinite(measured['minimum_lateral_footprint_gap_m'])):
        raise ValueError('Missing original source: rider and pedestrian measurements')
    overlap = measured.get('first_footprint_overlap_frame')
    ahead = measured.get('first_full_ahead_frame')
    if (type(overlap) is not int or type(ahead) is not int or
            not 0 <= overlap < ahead < 600):
        raise ValueError('Original sidewalk measured full pass missing')
    if result.get('physical_acceptance_claimed') is not False or result.get('legal_verdict_claimed') is not False:
        raise ValueError('Source finalizer preaccepted sidewalk outcome')
    if {row.get('name') for row in result.get('recording_evidence', [])} != {
            'rider_and_pedestrian_footprints', 'pedestrian_location_audio',
            'sidewalk_map_context', 'four_source_views'}:
        raise ValueError('Missing original sidewalk recording channels')


def check_review(review, case, paths, measured):
    if (review.get('format') != 'c230266-original-sidewalk-review-v1'
            or review.get('case_id') != case or not review.get('reviewer_id')):
        raise ValueError('Missing independent sidewalk review')
    for name, path in paths.items():
        if review.get(name + '_sha256') != sha(path):
            raise ValueError('Sidewalk review source changed: ' + name)
    for name in ('device_class_reviewed', 'sidewalk_context_reviewed',
                 'pedestrian_identity_reviewed', 'yield_response_reviewed',
                 'microphone_placement_reviewed', 'audible_signal_identity_reviewed',
                 'signal_before_pass_reviewed', 'actual_pixels_reviewed',
                 'physical_completion_reviewed'):
        if review.get(name) is not True:
            raise ValueError('Independent sidewalk review incomplete: ' + name)
    frames = review.get('reviewed_frames', [])
    if not frames or any(type(frame) is not int or frame < 0 or frame >= 600 for frame in frames):
        raise ValueError('Decisive original pixel review missing')
    decisive = {measured.get('first_footprint_overlap_frame'),
                measured.get('first_full_ahead_frame')}
    pulse_frame = measured.get('first_microphone_pulse_video_frame_approx')
    if pulse_frame is not None:
        if type(pulse_frame) is not int or not 0 <= pulse_frame < 600:
            raise ValueError('Original microphone pulse frame invalid')
        decisive.add(pulse_frame)
    if not decisive <= set(frames):
        raise ValueError('Original pedestrian pass frames absent from pixel review; signal frames absent')
    if review.get('legal_verdict_claimed') is True:
        raise ValueError('Review cannot prelabel legal outcome')


def check_source_rows(actors, cameras, frames, audio_frames):
    if (len(actors), len(cameras), len(frames), len(audio_frames)) != (600, 2400, 600, 600):
        raise ValueError('Original sidewalk source frame count differs')
    views = {'overview', 'approach', 'reference_corner', 'driver_reference'}
    for index in range(600):
        actor, frame, audio = actors[index], frames[index], audio_frames[index]
        native_frame = actor.get('native_frame')
        if (actor.get('video_frame') != index or frame.get('video_frame') != index or
                audio.get('video_frame') != index or native_frame is None or
                frame.get('native_frame') != native_frame or
                audio.get('native_frame') != native_frame or
                actor.get('rider_id') is None or actor.get('pedestrian_id') is None or
                actor['rider_id'] == actor['pedestrian_id'] or
                audio.get('pedestrian_id') != actor['pedestrian_id']):
            raise ValueError('Original sidewalk participant/frame join differs at ' + str(index))
        camera_rows = cameras[4 * index:4 * index + 4]
        if ({row.get('camera') for row in camera_rows} != views or
                any(row.get('video_frame') != index or
                    row.get('native_frame') != native_frame or
                    not row.get('rgb_sha256') for row in camera_rows)):
            raise ValueError('Original sidewalk camera/frame join differs at ' + str(index))


def verify_camera_source(path, camera_rows, width, height, expected_frames=600):
    """Decode every lossless BGRA frame and join it to Native camera bytes."""
    probe = subprocess.run(
        ['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
         '-show_entries', 'stream=codec_name,nb_read_frames,width,height,r_frame_rate',
         '-of', 'json', str(path)], capture_output=True, text=True, timeout=180)
    if probe.returncode:
        raise ValueError('Original source camera probe failed')
    streams = json.loads(probe.stdout).get('streams', [])
    if (len(streams) != 1 or streams[0].get('codec_name') != 'ffv1' or
            streams[0].get('nb_read_frames') != str(expected_frames) or
            streams[0].get('r_frame_rate') != '20/1' or
            (streams[0].get('width'), streams[0].get('height')) != (width, height)):
        raise ValueError('Original source camera profile differs')
    if len(camera_rows) != expected_frames:
        raise ValueError('Original source camera frame map incomplete')
    process = subprocess.Popen(
        ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
         '-i', str(path), '-f', 'rawvideo', '-pix_fmt', 'bgra', '-threads', '1', '-'],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        size = width * height * 4
        for index, row in enumerate(camera_rows):
            pixels = process.stdout.read(size)
            if (len(pixels) != size or row.get('video_frame') != index or
                    hashlib.sha256(pixels).hexdigest() != row.get('rgb_sha256')):
                raise ValueError('Original source camera pixels differ at ' + str(index))
        if process.stdout.read(1) or process.wait(timeout=300):
            raise ValueError('Original source camera full decode failed')
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=30)
    return {'frames': expected_frames, 'sha256': sha(path),
            'frame_map_sha256': hashlib.sha256(json.dumps(
                [row['rgb_sha256'] for row in camera_rows],
                separators=(',', ':')).encode()).hexdigest()}


def check_saved_measurements(attempt, reported):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
    from measure_sidewalk import measure

    observed = measure(attempt)
    if reported != observed:
        raise ValueError('Original delivery result measurements differ from saved sources')
    return observed


def audit(args):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'runtime' /
                           'scenario_pipeline'))
    from worker_exchange import media

    attempt, output = Path(args.attempt).resolve(), Path(args.output).resolve()
    result_path = source(attempt, 'result.json')
    result = json.loads(result_path.read_text())
    check_result(result, args.case)
    check_saved_measurements(attempt, result['measured_values'])
    paths = {'actors': source(attempt, 'sidewalk-actors.jsonl'),
             'cameras': source(attempt, 'camera-frames.jsonl'),
             'video_frames': source(attempt, 'video_frames.jsonl'),
             'microphone': source(attempt, 'pedestrian-microphone.json'),
             'microphone_frames': source(attempt, 'pedestrian-microphone-frames.jsonl'),
             'map': source(attempt, 'sidewalk-map-readback.json'),
             'road': source(attempt, 'road.xodr')}
    views = (('overview', 1920, 1080), ('approach', 1280, 720),
             ('reference_corner', 1280, 720), ('driver_reference', 1280, 720))
    for name, _, _ in views:
        paths[name + '_video'] = source(attempt, name + '.mkv')
    microphone = json.loads(paths['microphone'].read_text())
    paths['pcm'] = source(attempt, microphone['pcm_path'])
    check_review(json.loads(source(attempt, args.review).read_text()), args.case,
                 paths, result['measured_values'])
    actors = [json.loads(line) for line in paths['actors'].read_text().splitlines()]
    cameras = [json.loads(line) for line in paths['cameras'].read_text().splitlines()]
    frames = [json.loads(line) for line in paths['video_frames'].read_text().splitlines()]
    audio_frames = [json.loads(line) for line in paths['microphone_frames'].read_text().splitlines()]
    check_source_rows(actors, cameras, frames, audio_frames)
    camera_decodes = {name: verify_camera_source(
        paths[name + '_video'], [row for row in cameras if row['camera'] == name],
        width, height) for name, width, height in views}
    for row in result['recording_evidence']:
        source(attempt, row['reference'])
    trace, video = source(attempt, args.trace), source(attempt, args.video)
    decode = output.with_name('source-decode-' + args.case.rsplit('__', 1)[-1] + '.json')
    media.audit(video, 600, mapping_sha256=sha(paths['video_frames']), receipt=decode)
    verified = media.verify_receipt(video, decode, 600,
                                    mapping_sha256=sha(paths['video_frames']))
    proof = {'format': 'worker-delivery-audit', 'passed': True,
             'case_id': args.case, 'job_id': args.job,
             'attempt': args.attempt_number, 'recording_id': args.recording_id,
             'source_result_sha256': sha(result_path), 'frames': 600,
             'video_sha256': sha(video), 'trace_sha256': sha(trace),
             'checks': {name: True for name in CHECKS},
             'auditor_sha256': sha(Path(__file__).resolve()),
             'source_decode_receipt_sha256': sha(decode),
             'source_decode_auditor_sha256': verified['auditor_sha256'],
             'camera_source_decodes': camera_decodes,
             'human_review_sha256': sha(source(attempt, args.review))}
    output.write_text(json.dumps(proof, indent=2) + '\n')
    return proof


def selftest(case, negative):
    sample = {'case_id': case, 'provenance_kind': 'native',
              'diagnostic_fixture': False, 'behavior_attempted': True,
              'maneuver_completed': True, 'physical_acceptance_claimed': False,
              'legal_verdict_claimed': False,
              'measured_values': {'source_kind': 'live_external_microphone',
                                  'minimum_lateral_footprint_gap_m': 1.0,
                                  'rider_id': 17, 'pedestrian_id': 19,
                                  'first_footprint_overlap_frame': 100,
                                  'first_full_ahead_frame': 200},
              'recording_evidence': [{'name': name} for name in
                  ('rider_and_pedestrian_footprints', 'pedestrian_location_audio',
                   'sidewalk_map_context', 'four_source_views')]}
    if negative:
        sample['provenance_kind'] = 'synthetic_fixture'
        check_result(sample, case)
        raise AssertionError('Synthetic sidewalk source accepted')
    check_result(sample, case)
    for source_kind in ('synthetic_cpu', None):
        changed = {**sample, 'measured_values': {
            **sample['measured_values'], 'source_kind': source_kind}}
        try:
            check_result(changed, case)
        except ValueError as error:
            if 'Original live pedestrian microphone source missing' not in str(error):
                raise
        else:
            raise AssertionError('Diagnostic microphone source accepted')
    for key, value in (('maneuver_completed', False),
                       ('recording_evidence', []),
                       ('measured_values', {})):
        changed = {**sample, key: value}
        try:
            check_result(changed, case)
        except ValueError:
            pass
        else:
            raise AssertionError('Missing original source accepted: ' + key)
    actors = [{'video_frame': i, 'native_frame': i + 1, 'rider_id': 17,
               'pedestrian_id': 19} for i in range(600)]
    frames = [{'video_frame': i, 'native_frame': i + 1} for i in range(600)]
    audio = [{'video_frame': i, 'native_frame': i + 1,
              'pedestrian_id': 19} for i in range(600)]
    cameras = [{'video_frame': i, 'native_frame': i + 1, 'camera': view,
                'rgb_sha256': 'source-hash'} for i in range(600)
               for view in ('overview', 'approach', 'reference_corner', 'driver_reference')]
    check_source_rows(actors, cameras, frames, audio)
    for modified, expected in (({**cameras[-1], 'native_frame': 0},
                                'Original sidewalk camera/frame join differs'),
                               ({**cameras[-1], 'camera': 'overview'},
                                'Original sidewalk camera/frame join differs')):
        changed = [*cameras[:-1], modified]
        try:
            check_source_rows(actors, changed, frames, audio)
        except ValueError as error:
            if expected not in str(error):
                raise
        else:
            raise AssertionError('Changed original camera source accepted')
    changed_audio = [*audio[:-1], {**audio[-1], 'pedestrian_id': 17}]
    try:
        check_source_rows(actors, cameras, frames, changed_audio)
    except ValueError as error:
        if 'Original sidewalk participant/frame join differs' not in str(error):
            raise
    else:
        raise AssertionError('Changed pedestrian microphone identity accepted')
    print(json.dumps({'case_id': case, 'selftest': 'passed'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--selftest', choices=('positive', 'negative'))
    parser.add_argument('--attempt')
    parser.add_argument('--output')
    parser.add_argument('--review', default='independent-sidewalk-review.json')
    parser.add_argument('--trace', default='trace.jsonl')
    parser.add_argument('--video', default='raw.mkv')
    parser.add_argument('--job', default='unbound')
    parser.add_argument('--attempt-number', type=int, default=1)
    parser.add_argument('--recording-id', default='unbound')
    args = parser.parse_args()
    if args.selftest:
        selftest(args.case, args.selftest == 'negative')
    elif args.attempt and args.output:
        print(json.dumps(audit(args)))
    else:
        parser.error('Need selftest or original attempt and output')
