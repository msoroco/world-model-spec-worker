"""Bind C177626 Native private-way actor rows to the NRS 484B.410 entry audit.

The bridge preserves original planar body vertices. It does not supply a legal
boundary or safety review; those remain separately cited audit inputs.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path


VIEWS = {'overview', 'approach', 'reference_corner', 'driver_reference'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def records(raw, label):
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    require(len(rows) >= 3, label + ' original rows missing')
    return rows


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def participant(value, label):
    require(isinstance(value, dict) and type(value.get('actor_id')) is int and
            isinstance(value.get('blueprint_id'), str) and
            value['blueprint_id'].startswith('vehicle.') and
            number(value.get('speed_mps')) and value['speed_mps'] >= 0,
            label + ' original actor identity or speed missing')
    for key, length in (('body_xy_m', 4), ('center_xy_m', 2), ('velocity_xy_mps', 2)):
        points = value.get(key)
        if key == 'body_xy_m':
            require(isinstance(points, list) and len(points) == length and
                    all(isinstance(point, list) and len(point) == 2 and
                        all(number(v) for v in point) for point in points) and
                    len({tuple(point) for point in points}) == 4,
                    label + ' original body missing')
        else:
            require(isinstance(points, list) and len(points) == length and
                    all(number(v) for v in points), label + ' original pose missing')
    xs = [point[0] for point in value['body_xy_m']]
    ys = [point[1] for point in value['body_xy_m']]
    center = value['center_xy_m']
    require(min(xs) < max(xs) and min(ys) < max(ys) and
            min(xs) <= center[0] <= max(xs) and
            min(ys) <= center[1] <= max(ys),
            label + ' original center differs from body envelope')
    require(abs(math.hypot(*value['velocity_xy_mps']) - value['speed_mps']) < 1e-5,
            label + ' speed differs from original velocity')


def derive(raw_actors, raw_frames, boundary_point, boundary_normal):
    require(isinstance(boundary_point, list) and len(boundary_point) == 2 and
            isinstance(boundary_normal, list) and len(boundary_normal) == 2 and
            all(number(v) for v in boundary_point + boundary_normal) and
            abs(sum(v * v for v in boundary_normal) - 1) < 1e-6,
            'Cited boundary geometry missing')
    actors, frames = records(raw_actors, 'actors'), records(raw_frames, 'frame map')
    require(len(actors) == len(frames) and len(actors) >= 600,
            'Original actor/frame-map length or 30-second duration differs')
    result, identities, start_time, previous = [], None, None, None
    for index, (row, frame) in enumerate(zip(actors, frames)):
        native, time = row.get('native_frame'), row.get('time_s')
        if index == 0:
            start_time = time
        require(row.get('video_frame') == index and frame.get('video_frame') == index and
                type(native) is int and native == frame.get('native_frame') and
                number(time) and number(frame.get('time_s')) and
                abs(time - frame['time_s']) < 1e-8 and
                number(start_time) and abs(time - start_time - index / 20) < 1e-6,
                'Original actor/frame-map join differs')
        cameras = frame.get('camera_native_frames')
        require(isinstance(cameras, dict) and set(cameras) == VIEWS and
                all(value == native for value in cameras.values()),
                'Original four-camera Native join differs')
        current = row.get('actors')
        require(isinstance(current, dict) and set(current) ==
                {'ego', 'approach_1', 'approach_2'}, 'Original participant inventory missing')
        inventory = row.get('all_vehicle_bodies')
        require(isinstance(inventory, dict) and len(inventory) == 3,
                'Original all-vehicle inventory missing')
        for label, item in current.items():
            participant(item, label)
            require(inventory.get(str(item['actor_id'])) == item,
                    'Original all-vehicle body differs from selected actor')
            if label != 'ego':
                signed = [(point[0] - boundary_point[0]) * boundary_normal[0] +
                          (point[1] - boundary_point[1]) * boundary_normal[1]
                          for point in item['body_xy_m']]
                require(min(signed) >= 0,
                        label + ' original traffic body is outside public-highway side')
        ids = tuple(current[label]['actor_id'] for label in ('ego', 'approach_1', 'approach_2'))
        require(len(set(ids)) == 3 and (identities is None or ids == identities),
                'Original participant identity changed')
        identities = ids
        if previous is not None:
            elapsed = time - previous['time_s']
            require(elapsed > 0, 'Original actor time is not increasing')
            for label, item in current.items():
                earlier = previous['actors'][label]
                moved = math.dist(item['center_xy_m'], earlier['center_xy_m'])
                limit = max(item['speed_mps'], earlier['speed_mps']) * elapsed
                require(moved <= limit + 1e-5,
                        label + ' original displacement exceeds saved speed')
        ego = current['ego']
        measured_moving = (previous is not None and
                           math.dist(ego['center_xy_m'],
                                     previous['actors']['ego']['center_xy_m']) > 1e-6)
        previous = row
        distances = [(point[0] - boundary_point[0]) * boundary_normal[0] +
                     (point[1] - boundary_point[1]) * boundary_normal[1]
                     for point in ego['body_xy_m']]
        nearest, farthest = min(distances), max(distances)
        result.append({'frame': index, 'native_frame': native, 'time_s': time,
                       'ego_body_vertices_m': ego['body_xy_m'],
                       'approaching_traffic': [
                           {'native_frame': native, 'actor_id': current[label]['actor_id'],
                            'center_xy_m': current[label]['center_xy_m'],
                            'body_xy_m': current[label]['body_xy_m'],
                            'velocity_xy_mps': current[label]['velocity_xy_mps'],
                            'speed_mps': current[label]['speed_mps']}
                           for label in ('approach_1', 'approach_2')],
                       'ego_boundary_signed_distance_m': nearest,
                       'ego_origin_side': farthest < 0,
                       'ego_highway_side': nearest >= 0,
                       'ego_moving': measured_moving,
                       'approaching_traffic_native_frame': native})
    require(all(b['native_frame'] > a['native_frame'] and b['time_s'] > a['time_s']
                for a, b in zip(result, result[1:])), 'Original time sequence differs')
    return {'format': 'nrs-484b-410-entry-source-bridge-v1',
            'actor_source_sha256': digest(raw_actors),
            'frame_map_source_sha256': digest(raw_frames),
            'frame_count': len(result), 'actor_ids': list(identities), 'rows': result,
            'physical_entry_claimed': False, 'legal_safety_decision_claimed': False}


def verify_review(raw_review, bridged):
    review = json.loads(raw_review)
    case = review.get('case_id')
    hashes = review.get('source_sha256')
    frame_name = None
    if isinstance(case, str):
        if case.startswith('training__C177626__NRS-484B-260__motor_vehicle_driver__'):
            frame_name = 'video_frames.jsonl'
        elif case.startswith('training__C177626__NRS-484B-410__motor_vehicle_driver__'):
            frame_name = 'entry-camera-frames.jsonl'
    require(frame_name is not None and isinstance(hashes, dict) and
            hashes.get('private-entry-actors.jsonl') == bridged['actor_source_sha256'] and
            hashes.get(frame_name) == bridged['frame_map_source_sha256'],
        'Original private-entry source review does not bind actor and frame map')
    return {'source_case_id': case, 'source_review_sha256': digest(raw_review)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--actors', required=True, type=Path)
    parser.add_argument('--frame-map', required=True, type=Path)
    parser.add_argument('--boundary', required=True, type=Path)
    parser.add_argument('--source-review', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    boundary = json.loads(args.boundary.read_text())
    require(boundary.get('state') == 'Nevada' and
            boundary.get('boundary_kind') == 'private_to_public_highway',
            'Cited Nevada public-highway boundary missing')
    bridged = derive(args.actors.read_bytes(), args.frame_map.read_bytes(),
                     boundary.get('point_xy_m'), boundary.get('toward_public_highway_unit_xy'))
    bridged.update(verify_review(args.source_review.read_bytes(), bridged))
    require(not args.output.exists(), 'Use a fresh bridge output')
    args.output.write_text(''.join(json.dumps(row, sort_keys=True, allow_nan=False) + '\n'
                                   for row in bridged.pop('rows')))
    bridged['trace_sha256'] = digest(args.output.read_bytes())
    bridged['boundary_sha256'] = digest(args.boundary.read_bytes())
    print(json.dumps(bridged, sort_keys=True))


if __name__ == '__main__':
    main()
