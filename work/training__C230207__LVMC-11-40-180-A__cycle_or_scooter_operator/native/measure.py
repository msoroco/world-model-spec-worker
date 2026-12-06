"""Source-bound sidewalk occupancy; legal and visual review remain separate."""
import argparse
import json
import math
from pathlib import Path

COVERED = {'human_propelled_bicycle', 'electric_bicycle', 'electric_scooter'}
SIGN = 'NO BICYCLES, ELECTRIC BICYCLES OR ELECTRIC SCOOTERS ON SIDEWALK'


def inside(point, polygon):
    x, y = point
    found = False
    for i, (ax, ay) in enumerate(polygon):
        bx, by = polygon[i - 1]
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            found = not found
    return found


def valid_polygon(polygon):
    if not isinstance(polygon, list) or len(polygon) < 3:
        return False
    if not all(isinstance(point, (list, tuple)) and len(point) == 2 and
               all(type(value) in (int, float) and math.isfinite(value)
                   for value in point) for point in polygon):
        return False
    twice_area = sum(polygon[i][0] * polygon[i - 1][1] -
                     polygon[i - 1][0] * polygon[i][1]
                     for i in range(len(polygon)))
    if not math.isfinite(twice_area) or abs(twice_area) <= 1e-6:
        return False
    if len({tuple(point) for point in polygon}) != len(polygon):
        return False

    def orientation(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def on_segment(a, b, c):
        return (min(a[0], b[0]) <= c[0] <= max(a[0], b[0]) and
                min(a[1], b[1]) <= c[1] <= max(a[1], b[1]))

    def intersects(a, b, c, d):
        ab_c, ab_d = orientation(a, b, c), orientation(a, b, d)
        cd_a, cd_b = orientation(c, d, a), orientation(c, d, b)
        return ((ab_c == 0 and on_segment(a, b, c)) or
                (ab_d == 0 and on_segment(a, b, d)) or
                (cd_a == 0 and on_segment(c, d, a)) or
                (cd_b == 0 and on_segment(c, d, b)) or
                (((ab_c > 0 and ab_d < 0) or (ab_c < 0 and ab_d > 0)) and
                 ((cd_a > 0 and cd_b < 0) or (cd_a < 0 and cd_b > 0))))

    count = len(polygon)
    for i in range(count):
        a, b = polygon[i], polygon[(i + 1) % count]
        for j in range(i + 1, count):
            if j == i + 1 or (i == 0 and j == count - 1):
                continue
            c, d = polygon[j], polygon[(j + 1) % count]
            if intersects(a, b, c, d):
                return False
    return True


def full_footprint_inside(row, polygon):
    extent = row.get('rider_bbox_extent_xyz_m')
    offset = row.get('rider_bbox_center_xyz_m')
    yaw = row.get('rider_yaw_deg')
    if (not isinstance(extent, list) or not isinstance(offset, list) or
            len(extent) != 3 or len(offset) != 3 or
            type(yaw) not in (int, float) or
            not all(type(v) in (int, float) and math.isfinite(v)
                    for v in extent + offset + [yaw]) or
            any(v <= 0 for v in extent)):
        raise ValueError('Original bicycle bounding box source missing or invalid')
    angle = math.radians(yaw)
    cosine, sine = math.cos(angle), math.sin(angle)
    x, y = row['rider_xy_m']
    def world(local_x, local_y):
        return (x + local_x * cosine - local_y * sine,
                y + local_x * sine + local_y * cosine)
    corners = [world(offset[0] + dx, offset[1] + dy)
               for dx, dy in ((-extent[0], -extent[1]),
                              (extent[0], -extent[1]),
                              (extent[0], extent[1]),
                              (-extent[0], extent[1]))]
    if not all(inside(corner, polygon) for corner in corners):
        return False

    def orientation(a, b, c):
        return ((b[0] - a[0]) * (c[1] - a[1]) -
                (b[1] - a[1]) * (c[0] - a[0]))

    def on_segment(a, b, c):
        return (min(a[0], b[0]) <= c[0] <= max(a[0], b[0]) and
                min(a[1], b[1]) <= c[1] <= max(a[1], b[1]))

    def crosses(a, b, c, d):
        ab_c, ab_d = orientation(a, b, c), orientation(a, b, d)
        cd_a, cd_b = orientation(c, d, a), orientation(c, d, b)
        return ((ab_c == 0 and on_segment(a, b, c)) or
                (ab_d == 0 and on_segment(a, b, d)) or
                (cd_a == 0 and on_segment(c, d, a)) or
                (cd_b == 0 and on_segment(c, d, b)) or
                (((ab_c > 0 and ab_d < 0) or
                  (ab_c < 0 and ab_d > 0)) and
                 ((cd_a > 0 and cd_b < 0) or
                  (cd_a < 0 and cd_b > 0))))

    return not any(
        crosses(corners[i], corners[(i + 1) % 4],
                polygon[j], polygon[(j + 1) % len(polygon)])
        for i in range(4) for j in range(len(polygon)))


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate saved sidewalk source field: ' + key)
        result[key] = value
    return result


def finite_xy(values):
    return (isinstance(values, list) and len(values) == 2 and
            all(type(value) in (int, float) and math.isfinite(value)
                for value in values))


def measure(poses_path, context_path, frame_map_path):
    rows = [json.loads(line, object_pairs_hook=_unique_json_object)
            for line in Path(poses_path).read_text().splitlines()]
    mapping = [json.loads(line, object_pairs_hook=_unique_json_object)
               for line in Path(frame_map_path).read_text().splitlines()]
    context = json.loads(Path(context_path).read_text(),
                         object_pairs_hook=_unique_json_object)
    if (len(rows) != 600 or len(mapping) != 600 or
            any(type(row.get('video_frame')) is not int or
                row['video_frame'] != i for i, row in enumerate(rows))):
        raise ValueError('missing original 600-frame source')
    rider_id = rows[0].get('rider_actor_id')
    if (type(rider_id) is not int or rider_id <= 0 or
            any(type(row.get('rider_actor_id')) is not int or
                row['rider_actor_id'] != rider_id for row in rows)):
        raise ValueError('original rider actor identity source differs')
    if (any(type(row.get('native_frame')) is not int for row in rows) or
            not all(rows[i + 1]['native_frame'] == rows[i]['native_frame'] + 1
                    for i in range(599))):
        raise ValueError('nonconsecutive Native frame identity')
    if not all(type(r.get('time_s')) in (int, float) and
               math.isfinite(r['time_s']) and
               abs(r['time_s'] - i / 20) <= .001 for i, r in enumerate(rows)):
        raise ValueError('missing original 20 Hz timing')
    for row, frame in zip(rows, mapping):
        if (type(frame.get('video_frame')) is not int or
                frame['video_frame'] != row['video_frame'] or
                type(frame.get('native_frame')) is not int or
                type(frame.get('carla_frame')) is not int or
                frame['carla_frame'] != frame['native_frame'] or
                row['native_frame'] != frame['native_frame'] or
                type(frame.get('time_s')) not in (int, float) or
                not math.isfinite(frame['time_s']) or
                abs(row['time_s'] - frame['time_s']) > .001):
            raise ValueError('pose/frame map source join failed')
        cameras = frame.get('camera_native_frames', {})
        if (set(cameras) != {'overview', 'approach', 'reference_corner', 'driver_reference'} or
                any(type(v) is not int or v != row['native_frame']
                    for v in cameras.values())):
            raise ValueError('four source camera frame join failed')
    if context.get('street_name') != 'Fremont Street' or context.get('west_boundary') != 'Main Street' or context.get('east_boundary') != 'Seventh Street':
        raise ValueError('named segment source missing')
    if not context.get('native_sidewalk_survey') or not valid_polygon(context.get('sidewalk_xy_m')):
        raise ValueError('Native sidewalk geometry source missing')
    if context.get('sign_text') != SIGN or context.get('sign_id') != '100' or not context.get('native_sign_survey'):
        raise ValueError('posted three-class sign source missing')
    if context.get('rider_class') not in COVERED or not context.get('blueprint_id'):
        raise ValueError('covered machine class source missing')
    behavior = context.get('controlled_behavior', 'mounted_sidewalk')
    if behavior not in {'mounted_sidewalk', 'walk_cycle'}:
        raise ValueError('controlled behavior source missing')
    if behavior == 'walk_cycle' and (type(context.get('operator_actor_id')) is not int or
                                     context['operator_actor_id'] <= 0 or
                                     not context.get('operator_blueprint_id')):
        raise ValueError('dismounted operator source missing')
    if behavior == 'walk_cycle' and (
            type(context.get('dismounted_association_max_separation_m')) not in (int, float) or
            not math.isfinite(context['dismounted_association_max_separation_m']) or
            context['dismounted_association_max_separation_m'] != 1.5):
        raise ValueError('dismounted operator association plan missing')
    if behavior == 'mounted_sidewalk' and (type(context.get('operator_actor_id')) is not int or
            context['operator_actor_id'] <= 0 or
            not context.get('operator_blueprint_id') or
            context.get('mounted_operator_attachment_verified') is not True):
        raise ValueError('mounted operator attachment source missing')
    operator_distances = []
    for row in rows:
        if row.get('rider_blueprint_id') != context['blueprint_id'] or row.get('machine_class') != context['rider_class']:
            raise ValueError('machine class source join failed')
        point = row.get('rider_xy_m')
        velocity = row.get('velocity_xy_mps')
        if not finite_xy(point) or not finite_xy(velocity):
            raise ValueError('original pose or velocity source missing')
        if row.get('mounted_posture') not in {'mounted', 'dismounted', 'unverified'}:
            raise ValueError('operator posture source missing')
        if behavior == 'walk_cycle':
            op = row.get('operator_xy_m')
            op_velocity = row.get('operator_velocity_xy_mps')
            if (type(row.get('operator_actor_id')) is not int or
                    row['operator_actor_id'] != context['operator_actor_id'] or
                    row.get('operator_blueprint_id') != context['operator_blueprint_id'] or
                    not finite_xy(op) or not finite_xy(op_velocity)):
                raise ValueError('original dismounted operator pose source missing')
            operator_distances.append(math.dist(point, op))
        else:
            op = row.get('operator_xy_m')
            op_velocity = row.get('operator_velocity_xy_mps')
            if (type(row.get('operator_actor_id')) is not int or
                    type(row.get('operator_parent_actor_id')) is not int or
                    row['operator_actor_id'] != context['operator_actor_id'] or
                    row.get('operator_blueprint_id') != context['operator_blueprint_id'] or
                    row.get('operator_parent_actor_id') != row.get('rider_actor_id') or
                    row.get('operator_attachment_verified') is not True or
                    not finite_xy(op) or not finite_xy(op_velocity)):
                raise ValueError('original mounted operator attachment source missing')
    positions = [r['rider_xy_m'] for r in rows]
    occupied = [inside(p, context['sidewalk_xy_m']) for p in positions]
    moving = [math.hypot(*r['velocity_xy_mps']) > .25 for r in rows]
    footprint_rows = [any(key in r for key in ('rider_bbox_extent_xyz_m',
                                               'rider_bbox_center_xyz_m',
                                               'rider_yaw_deg')) for r in rows]
    if any(footprint_rows) and not all(footprint_rows):
        raise ValueError('Original bicycle bounding box source incomplete')
    full_footprint = ([full_footprint_inside(r, context['sidewalk_xy_m']) for r in rows]
                      if all(footprint_rows) else [False] * len(rows))
    mounted = [r['mounted_posture'] == 'mounted' for r in rows]
    dismounted = [r['mounted_posture'] == 'dismounted' for r in rows]
    uncertainty = sum(r['mounted_posture'] == 'unverified' for r in rows)
    return {'frames': 600, 'sidewalk_occupied_frames': sum(occupied),
            'moving_sidewalk_frames': sum(a and b for a, b in zip(occupied, moving)),
            'full_footprint_moving_sidewalk_frames': sum(a and b for a, b in zip(full_footprint, moving)),
            'mounted_moving_sidewalk_frames': sum(a and b and c for a, b, c in zip(occupied, moving, mounted)),
            'dismounted_moving_sidewalk_frames': sum(a and b and c for a, b, c in zip(occupied, moving, dismounted)),
            'posture_unverified_frames': uncertainty,
            'controlled_behavior': behavior,
            'operator_cycle_separation_max_m': max(operator_distances) if operator_distances else None,
            'operator_cycle_association_source_complete': len(operator_distances) == 600 if behavior == 'walk_cycle' else None,
            'mounted_operator_attachment_source_complete': behavior == 'mounted_sidewalk',
            'operator_cycle_association_within_plan':
                max(operator_distances) <= context['dismounted_association_max_separation_m']
                if operator_distances and context.get('dismounted_association_max_separation_m') else None,
            'path_length_m': sum(math.dist(a, b) for a, b in zip(positions, positions[1:])),
            'geographic_identity_verified': bool(context.get('geographic_identity_verified')),
            'sign_posting_observed_in_native_map': True,
            'sign_face_pixels_verified': bool(context.get('physical_sign_pixels_verified')),
            'riding_prohibition_conditional_on_sign': False,
            'legal_conclusion': None, 'physical_review_required': True}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--poses', required=True)
    p.add_argument('--context', required=True)
    p.add_argument('--frame-map', required=True)
    a = p.parse_args()
    print(json.dumps(measure(a.poses, a.context, a.frame_map), sort_keys=True))
