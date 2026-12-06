"""Saved-only C230266 source meter. No controller or legal value is an outcome."""
import hashlib
import json
import math
from pathlib import Path
import struct
from bisect import bisect_left

from audio_source import RATE, load_pcm, validate_source

FRAMES = 600
CAMERAS = ('overview', 'approach', 'reference_corner', 'driver_reference')


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate saved sidewalk source field: ' + key)
        result[key] = value
    return result


def finite_triplet(values):
    return (isinstance(values, list) and len(values) == 3 and
            all(type(value) in (int, float) and math.isfinite(value)
                for value in values))


def projected_half_axes(extent, yaw_deg):
    if type(yaw_deg) not in (int, float) or not math.isfinite(yaw_deg):
        raise ValueError('Original sidewalk participant heading missing')
    angle = math.radians(yaw_deg)
    cosine, sine = abs(math.cos(angle)), abs(math.sin(angle))
    return (cosine * extent[0] + sine * extent[1],
            sine * extent[0] + cosine * extent[1])


def projected_box_center(position, offset, yaw_deg):
    angle = math.radians(yaw_deg)
    cosine, sine = math.cos(angle), math.sin(angle)
    return (position[0] + offset[0] * cosine - offset[1] * sine,
            position[1] + offset[0] * sine + offset[1] * cosine)


def read_rows(root, name):
    path = Path(root)/name
    if not path.is_file():
        raise ValueError('Missing original sidewalk source: '+name)
    return [json.loads(line, object_pairs_hook=_unique_json_object)
            for line in path.read_text().splitlines()]


def verify_mounted_operator_source(actors):
    first = actors[0]
    rider_id = first['rider_id']
    pedestrian_id = first['pedestrian_id']
    operator_id = first.get('mounted_operator_id')
    blueprint = first.get('mounted_operator_blueprint')
    if (type(operator_id) is not int or operator_id <= 0 or
            operator_id in (rider_id, pedestrian_id) or
            blueprint != 'walker.pedestrian.0001'):
        raise ValueError('Original mounted operator identity source missing')
    for row in actors:
        if (type(row.get('mounted_operator_id')) is not int or
                type(row.get('mounted_operator_parent_actor_id')) is not int or
                row['mounted_operator_id'] != operator_id or
                row.get('mounted_operator_blueprint') != blueprint or
                row.get('mounted_operator_parent_actor_id') != rider_id or
                row.get('mounted_operator_attachment_verified') is not True or
                not finite_triplet(row.get('mounted_operator_xyz_m'))):
            raise ValueError('Original mounted operator attachment source missing')
        if (not finite_triplet(row.get('rider_xyz_m')) or
                math.dist(row['mounted_operator_xyz_m'], row['rider_xyz_m']) > 2.5):
            raise ValueError('Original mounted operator position differs from rider')
    return operator_id


def measure(root, expected_frames=FRAMES):
    root=Path(root)
    audio=validate_source(root,expected_frames)
    metadata_bytes=(root/'pedestrian-microphone.json').read_bytes()
    if hashlib.sha256(metadata_bytes).hexdigest() != audio['metadata_sha256']:
        raise ValueError('Original microphone metadata changed during measurement')
    metadata=json.loads(metadata_bytes, object_pairs_hook=_unique_json_object)
    actors=read_rows(root,'sidewalk-actors.jsonl')
    mapping=read_rows(root,'video_frames.jsonl')
    images=read_rows(root,'camera-frames.jsonl')
    mic_frame_bytes=(root/'pedestrian-microphone-frames.jsonl').read_bytes()
    if hashlib.sha256(mic_frame_bytes).hexdigest() != audio['frame_map_sha256']:
        raise ValueError('Original microphone frame map changed during measurement')
    mic_frames=[json.loads(line, object_pairs_hook=_unique_json_object)
                for line in mic_frame_bytes.decode('utf-8').splitlines()]
    if len(actors)!=expected_frames or len(mapping)!=expected_frames or len(images)!=4*expected_frames:
        raise ValueError('Incomplete original rider/pedestrian/video source')
    expected_images={(i,name,mapping[i]['native_frame']) for i in range(expected_frames)
                     for name in CAMERAS}
    if (any(type(r.get('video_frame')) is not int or
            type(r.get('native_frame')) is not int for r in images) or
            {(r['video_frame'],r['camera'],r['native_frame']) for r in images}!=expected_images):
        raise ValueError('Original camera frame join differs')
    rider_id,ped_id=actors[0]['rider_id'],actors[0]['pedestrian_id']
    if (type(rider_id) is not int or rider_id <= 0 or
            type(ped_id) is not int or ped_id <= 0 or rider_id == ped_id or
            any(type(r.get('pedestrian_id')) is not int or
                type(r.get('rider_id')) is not int or
                r['pedestrian_id'] != ped_id or r['rider_id'] != rider_id
                for r in actors)):
        raise ValueError('Distinct original participant identities required')
    if (metadata['source_kind'] == 'live_external_microphone' and
            metadata.get('pedestrian_id') != ped_id):
        raise ValueError('Original microphone participant binding differs')
    mounted_operator_id = verify_mounted_operator_source(actors)
    overlap=ahead=pause=None
    moving_seen=False
    minimum_lateral_gap=math.inf
    previous_frame = None
    previous_time = None
    for i,(row,frame,mic) in enumerate(zip(actors,mapping,mic_frames)):
        row_time = row.get('time_s')
        if (type(row.get('video_frame')) is not int or
                type(frame.get('video_frame')) is not int or
                type(frame.get('carla_frame')) is not int or
                type(row.get('native_frame')) is not int or
                row['video_frame']!=i or frame['video_frame']!=i or
                frame['carla_frame']!=frame['native_frame'] or
                row['native_frame']!=frame['native_frame'] or
                mic['native_frame']!=frame['native_frame'] or
                mic['pedestrian_id']!=ped_id or
                type(row_time) not in (int, float) or not math.isfinite(row_time) or
                type(frame.get('time_s')) not in (int, float) or
                not math.isfinite(frame['time_s']) or
                abs(row_time-frame['time_s'])>1e-4 or
                set(frame['camera_native_frames'])!=set(CAMERAS)):
            raise ValueError('Original rider/pedestrian/audio time join differs')
        native_frame, time_s = frame['native_frame'], frame['time_s']
        if (type(native_frame) is not int or
                type(time_s) not in (int, float) or not math.isfinite(time_s) or
                (previous_frame is None and abs(time_s) > 1e-4) or
                (previous_frame is not None and
                 (native_frame != previous_frame + 1 or
                  not .045 <= time_s - previous_time <= .055)) or
                any(type(frame['camera_native_frames'][name]) is not int or
                    frame['camera_native_frames'][name] != native_frame
                    for name in CAMERAS)):
            raise ValueError('Original sidewalk frame/time/camera continuity differs')
        previous_frame, previous_time = native_frame, time_s
        rider=row['rider_xyz_m'];ped=row['pedestrian_xyz_m']
        re=row['rider_bbox_extent_xyz_m'];pe=row['pedestrian_bbox_extent_xyz_m']
        velocity=row['rider_velocity_xyz_mps']
        if not all(finite_triplet(values) for values in (rider,ped,re,pe,velocity)):
            raise ValueError('Nonfinite original sidewalk participant source')
        if metadata['source_kind'] == 'live_external_microphone' and (
                not finite_triplet(row.get('pedestrian_velocity_xyz_mps')) or
                not finite_triplet(row.get('rider_bbox_center_xyz_m')) or
                not finite_triplet(row.get('pedestrian_bbox_center_xyz_m')) or
                any(type(row.get(name)) not in (int, float) or
                    not math.isfinite(row[name])
                    for name in ('rider_yaw_deg', 'pedestrian_yaw_deg'))):
            raise ValueError('Original sidewalk participant motion readback missing')
        if any(key in row and not finite_triplet(row[key])
               for key in ('rider_bbox_center_xyz_m',
                           'pedestrian_bbox_center_xyz_m')):
            raise ValueError('Original sidewalk participant bounding box center invalid')
        if any(extent <= 0 for extent in (*re, *pe)):
            raise ValueError('Original sidewalk participant extent invalid')
        rider_yaw = row.get('rider_yaw_deg', 0) if metadata['source_kind'] != 'live_external_microphone' else row['rider_yaw_deg']
        pedestrian_yaw = row.get('pedestrian_yaw_deg', 0) if metadata['source_kind'] != 'live_external_microphone' else row['pedestrian_yaw_deg']
        rhx, rhy = projected_half_axes(re, rider_yaw)
        phx, phy = projected_half_axes(pe, pedestrian_yaw)
        rider_center = projected_box_center(rider,
            row.get('rider_bbox_center_xyz_m', [0, 0, 0]), rider_yaw)
        pedestrian_center = projected_box_center(ped,
            row.get('pedestrian_bbox_center_xyz_m', [0, 0, 0]), pedestrian_yaw)
        if not (-6.5<=rider_center[1]-rhy and rider_center[1]+rhy<=-3.5 and
                -6.5<=pedestrian_center[1]-phy and pedestrian_center[1]+phy<=-3.5):
            raise ValueError('Original participant footprint left authored sidewalk')
        rlo,rhi=rider_center[0]-rhx,rider_center[0]+rhx
        plo,phi=pedestrian_center[0]-phx,pedestrian_center[0]+phx
        if overlap is None and rhi>=plo and rlo<=phi:overlap=i
        if overlap is not None and ahead is None and rlo>phi:ahead=i
        if rhi>=plo and rlo<=phi:
            gap=max(0,abs(rider_center[1]-pedestrian_center[1])-rhy-phy)
            minimum_lateral_gap=min(minimum_lateral_gap,gap)
        speed=math.sqrt(sum(v*v for v in velocity))
        if speed>.25:moving_seen=True
        if moving_seen and speed<=.05 and pause is None:pause=i
    raw=load_pcm(root,metadata)
    if (len(raw) != audio['pcm_bytes'] or
            hashlib.sha256(raw).hexdigest() != audio['pcm_sha256']):
        raise ValueError('Original microphone bytes changed during measurement')
    samples=struct.unpack('<'+'h'*(len(raw)//2),raw)
    first_pulse=None
    window=RATE//20
    # RMS is an engineering detector only. The microphone/source placement and
    # acoustic identity still require independent original-source review.
    for offset in range(0,len(samples)-window+1,window):
        piece=samples[offset:offset+window]
        rms=math.sqrt(sum(v*v for v in piece)/len(piece))/32768
        if rms>=.15:
            first_pulse=offset//window
            break
    # The first copied chunk has an upper-bound arrival timestamp. ALSA/ffmpeg
    # buffering can shift the actual onset; report a conservative diagnostic
    # order only when separated by more than one second of Native frames.
    if first_pulse is None:
        pulse_frame=None
    else:
        copied_chunk_duration_ns=8192*1_000_000_000//(RATE*2)
        pulse_time_ns=(metadata['first_chunk_monotonic_ns']-
                       copied_chunk_duration_ns+
                       first_pulse*window*1_000_000_000//RATE)
        pulse_frame=bisect_left([r['monotonic_ns'] for r in mic_frames],pulse_time_ns)
    pulse_before_pass=(pulse_frame is not None and overlap is not None and
                       pulse_frame+20<overlap)
    return {'source_kind':metadata['source_kind'], 'frames':expected_frames,
            'rider_id':rider_id,'pedestrian_id':ped_id,
            'mounted_operator_id':mounted_operator_id,
            'mounted_operator_attachment_source_complete':True,
            'first_footprint_overlap_frame':overlap,
            'first_full_ahead_frame':ahead,
            'first_rider_pause_frame':pause,
            'first_microphone_pulse_window':first_pulse,
            'first_microphone_pulse_video_frame_approx':pulse_frame,
            'pulse_precedes_overlap_with_engineering_margin':pulse_before_pass,
            'audio_timing_conservative_margin_s':1.0,
            'minimum_lateral_footprint_gap_m':None if math.isinf(minimum_lateral_gap)
                                                  else round(minimum_lateral_gap,4),
            'microphone_pcm_sha256':audio['pcm_sha256'],
            'engineering_audio_rms_threshold':.15,
            'microphone_placement_verified':False,
            'audible_signal_identity_verified':False,
            'legal_right_of_way_verdict':None,
            'original_physical_completion_verified':False}
