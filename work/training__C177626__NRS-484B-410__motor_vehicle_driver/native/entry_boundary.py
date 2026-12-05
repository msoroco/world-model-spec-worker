"""Source-bound audit for an off-highway origin and highway entry crossing.

This is a CPU preparation component for a future eligible entry cell. It does
not classify whether a physical entry was safe under NRS 484B.410.
"""
import hashlib
import json
import math
from pathlib import Path


def _source(root, item, label):
    if (not isinstance(item, dict) or
            not isinstance(item.get('citation'), str) or
            not item['citation'].strip()):
        raise ValueError(label + ' citation missing')
    relative = item.get('path')
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError(label + ' source path missing')
    path = (root / relative).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError(label + ' source missing')
    if hashlib.sha256(path.read_bytes()).hexdigest() != item.get('sha256'):
        raise ValueError(label + ' source hash differs')
    return str(path)


def audit(manifest_path, trace_path):
    manifest_path = Path(manifest_path).resolve()
    root = manifest_path.parent
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('format') != 'nrs-484b-410-entry-boundary-v1':
        raise ValueError('Entry boundary manifest format missing')
    sources = manifest.get('sources')
    required = {'private_origin', 'public_highway', 'boundary', 'pre_movement_review'}
    if not isinstance(sources, dict) or set(sources) != required:
        raise ValueError('Entry boundary requires four independent sources')
    bound = {name: _source(root, sources[name], name) for name in sorted(required)}
    if len(set(bound.values())) != len(required):
        raise ValueError('Entry boundary independent sources reuse one file')
    if manifest.get('state') != 'Nevada' or manifest.get('boundary_coordinate_system') != 'local_xy_m':
        raise ValueError('Nevada highway boundary identity missing')
    boundary = json.loads(Path(bound['boundary']).read_text())
    point = boundary.get('point_xy_m')
    normal = boundary.get('toward_public_highway_unit_xy')
    if (boundary.get('state') != 'Nevada' or
            boundary.get('boundary_kind') != 'private_to_public_highway' or
            not isinstance(point, list) or len(point) != 2 or
            not isinstance(normal, list) or len(normal) != 2 or
            not all(type(v) in (int, float) and math.isfinite(v) for v in point + normal) or
            abs(sum(v * v for v in normal) - 1) > 1e-6):
        raise ValueError('Cited public-highway boundary geometry invalid')
    if manifest.get('review_conclusion') not in ('reviewed_safe', 'reviewed_unsafe', 'undetermined'):
        raise ValueError('Independent pre-movement review conclusion missing')
    if manifest.get('review_completed_before_movement') is not True:
        raise ValueError('Safety review must precede movement')
    review = json.loads(Path(bound['pre_movement_review']).read_text())
    if (review.get('conclusion') != manifest['review_conclusion'] or
            type(review.get('completed_native_frame')) is not int or
            type(review.get('completed_time_s')) not in (int, float) or
            not math.isfinite(review['completed_time_s']) or
            not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip()):
        raise ValueError('Cited pre-movement review record invalid')
    if review.get('boundary_sha256') != sources['boundary']['sha256']:
        raise ValueError('Cited pre-movement review binds a different boundary')
    trace_path = Path(trace_path).resolve()
    trace_bytes = trace_path.read_bytes()
    if (not isinstance(manifest.get('trace_sha256'), str) or
            hashlib.sha256(trace_bytes).hexdigest() != manifest['trace_sha256']):
        raise ValueError('Entry trace differs from source-bound manifest')
    if review.get('trace_sha256') != manifest['trace_sha256']:
        raise ValueError('Cited pre-movement review binds a different entry trace')
    rows = [json.loads(line) for line in trace_bytes.decode('utf-8').splitlines() if line]
    if len(rows) != 600 or [r.get('frame') for r in rows] != list(range(600)):
        raise ValueError('Entry trace requires 600 ordered frames')
    if any(type(r.get('native_frame')) is not int or type(r.get('time_s')) not in (int, float)
           or not math.isfinite(r['time_s']) or type(r.get('ego_moving')) is not bool
           or type(r.get('ego_origin_side')) is not bool or type(r.get('ego_highway_side')) is not bool
           for r in rows):
        raise ValueError('Original entry side observations missing')
    first_native, first_time = rows[0]['native_frame'], rows[0]['time_s']
    if any(row['native_frame'] != first_native + index or
           abs(row['time_s'] - first_time - index / 20) > 1e-6
           for index, row in enumerate(rows)):
        raise ValueError('Entry trace 20 Hz Native timing differs')
    first_contact = None
    traffic_ids = None
    previous_traffic = None
    previous_traffic_body_centers = None
    previous_ego_center = None
    previous_time = None
    measured_gaps = []
    pre_movement_closing = [False, False]
    pre_movement_observed_closing = [False, False]
    movement_seen = False
    for row in rows:
        body = row.get('ego_body_vertices_m')
        if (not isinstance(body, list) or len(body) not in (4, 8) or
                any(not isinstance(vertex, list) or len(vertex) != (2 if len(body) == 4 else 3) or
                    not all(type(v) in (int, float) and math.isfinite(v) for v in vertex)
                    for vertex in body) or
                len({(vertex[0], vertex[1]) for vertex in body}) != 4):
            raise ValueError('Original full-body entry geometry missing')
        distances = [(vertex[0] - point[0]) * normal[0] +
                     (vertex[1] - point[1]) * normal[1] for vertex in body]
        nearest, farthest = min(distances), max(distances)
        planar_corners = {(vertex[0], vertex[1]) for vertex in body}
        ego_center = [sum(vertex[axis] for vertex in planar_corners) / 4
                      for axis in (0, 1)]
        measured_moving = (previous_ego_center is not None and
                           math.dist(ego_center, previous_ego_center) > 1e-6)
        if row['ego_moving'] != measured_moving:
            raise ValueError('Entry movement flag differs from original body displacement')
        earlier_ego_center = previous_ego_center
        previous_ego_center = ego_center
        if (type(row.get('ego_boundary_signed_distance_m')) not in (int, float) or
                not math.isfinite(row['ego_boundary_signed_distance_m']) or
                abs(row['ego_boundary_signed_distance_m'] - nearest) > 1e-6 or
                row['ego_origin_side'] != (farthest < 0) or
                row['ego_highway_side'] != (nearest >= 0)):
            raise ValueError('Entry side differs from original full-body boundary geometry')
        if first_contact is None and farthest >= 0:
            first_contact = row['frame']
        traffic = row.get('approaching_traffic')
        if not isinstance(traffic, list) or len(traffic) != 2:
            raise ValueError('Original approaching traffic bodies missing')
        identities = []
        gaps = []
        traffic_body_centers = []
        for traffic_index, actor in enumerate(traffic):
            if (not isinstance(actor, dict) or actor.get('native_frame') != row['native_frame'] or
                    type(actor.get('actor_id')) is not int or
                    type(actor.get('speed_mps')) not in (int, float) or
                    not math.isfinite(actor['speed_mps']) or actor['speed_mps'] < 0 or
                    not isinstance(actor.get('center_xy_m'), list) or
                    len(actor['center_xy_m']) != 2 or
                    not isinstance(actor.get('velocity_xy_mps'), list) or
                    len(actor['velocity_xy_mps']) != 2 or
                    not all(type(v) in (int, float) and math.isfinite(v)
                            for v in actor['center_xy_m'] + actor['velocity_xy_mps']) or
                    abs(math.hypot(*actor['velocity_xy_mps']) - actor['speed_mps']) > 1e-5 or
                    not isinstance(actor.get('body_xy_m'), list) or
                    len(actor['body_xy_m']) != 4 or
                    any(not isinstance(vertex, list) or len(vertex) != 2 or
                        not all(type(v) in (int, float) and math.isfinite(v) for v in vertex)
                        for vertex in actor['body_xy_m'])):
                raise ValueError('Original approaching traffic observation invalid')
            identities.append(actor['actor_id'])
            other = actor['body_xy_m']
            xs = [vertex[0] for vertex in other]
            ys = [vertex[1] for vertex in other]
            center = actor['center_xy_m']
            body_center = [sum(vertex[axis] for vertex in other) / len(other)
                           for axis in (0, 1)]
            traffic_body_centers.append(body_center)
            if (min(xs) >= max(xs) or min(ys) >= max(ys) or
                    not min(xs) <= center[0] <= max(xs) or
                    not min(ys) <= center[1] <= max(ys)):
                raise ValueError('Original approaching traffic center differs from body envelope')
            if any((vertex[0] - point[0]) * normal[0] +
                   (vertex[1] - point[1]) * normal[1] < 0 for vertex in other):
                raise ValueError('Original approaching traffic body is outside public-highway side')
            if not movement_seen and not row['ego_moving']:
                toward_ego = [ego_center[axis] - center[axis] for axis in (0, 1)]
                closing = sum(actor['velocity_xy_mps'][axis] * toward_ego[axis]
                              for axis in (0, 1))
                if closing > 1e-6:
                    pre_movement_closing[traffic_index] = True
            dx = max(0, min(p[0] for p in other) - max(p[0] for p in body),
                     min(p[0] for p in body) - max(p[0] for p in other))
            dy = max(0, min(p[1] for p in other) - max(p[1] for p in body),
                     min(p[1] for p in body) - max(p[1] for p in other))
            gaps.append(math.hypot(dx, dy))
        if len(set(identities)) != 2 or (traffic_ids is not None and identities != traffic_ids):
            raise ValueError('Original approaching traffic identities changed')
        if previous_traffic is not None:
            elapsed = row['time_s'] - previous_time
            if elapsed <= 0:
                raise ValueError('Entry time is not increasing')
            for traffic_index, (actor, earlier) in enumerate(zip(traffic, previous_traffic)):
                moved = math.dist(actor['center_xy_m'], earlier['center_xy_m'])
                body_moved = math.dist(traffic_body_centers[traffic_index],
                                       previous_traffic_body_centers[traffic_index])
                limit = max(actor['speed_mps'], earlier['speed_mps']) * elapsed
                if moved > limit + 1e-5 or body_moved > limit + 1e-5:
                    raise ValueError('Approaching traffic displacement exceeds saved speed')
                if not movement_seen and earlier_ego_center is not None:
                    toward_ego = [earlier_ego_center[axis] -
                                  previous_traffic_body_centers[traffic_index][axis]
                                  for axis in (0, 1)]
                    displacement = [traffic_body_centers[traffic_index][axis] -
                                    previous_traffic_body_centers[traffic_index][axis]
                                    for axis in (0, 1)]
                    if sum(displacement[axis] * toward_ego[axis]
                           for axis in (0, 1)) > 1e-6:
                        pre_movement_observed_closing[traffic_index] = True
        traffic_ids = identities
        previous_traffic = traffic
        previous_traffic_body_centers = traffic_body_centers
        previous_time = row['time_s']
        measured_gaps.append(min(gaps))
        movement_seen = movement_seen or row['ego_moving']
    if any(b['native_frame'] <= a['native_frame'] or b['time_s'] <= a['time_s']
           for a, b in zip(rows, rows[1:])):
        raise ValueError('Entry time or Native frame is not increasing')
    if not rows[0]['ego_origin_side'] or rows[0]['ego_highway_side']:
        raise ValueError('Entry must begin off highway')
    crossings = [r for r in rows[1:] if r['ego_highway_side']]
    if not crossings or any(r['ego_origin_side'] and r['ego_highway_side'] for r in rows):
        raise ValueError('Highway boundary crossing not observed')
    first = crossings[0]
    if any(r['ego_highway_side'] for r in rows[:first['frame']]):
        raise ValueError('Entry boundary ordering differs')
    if any(r['ego_origin_side'] for r in rows[first['frame']:]):
        raise ValueError('Entry returns off highway after first crossing')
    if first_contact is None or first_contact > first['frame']:
        raise ValueError('Full-body highway entry lacks first boundary contact')
    if not all(r.get('approaching_traffic_native_frame') == r['native_frame'] for r in rows):
        raise ValueError('Original approaching traffic join missing')
    moving = next((r for r in rows if r['ego_moving']), None)
    if moving is None or moving['frame'] == 0 or moving['frame'] > first['frame']:
        raise ValueError('Pre-movement interval missing')
    if not all(pre_movement_closing):
        raise ValueError('Original traffic did not approach ego before movement')
    if not all(pre_movement_observed_closing):
        raise ValueError('Original traffic trajectory did not approach ego before movement')
    if (review['completed_native_frame'] >= moving['native_frame'] or
            review['completed_time_s'] >= moving['time_s']):
        raise ValueError('Cited safety review did not precede original movement')
    return {'passed': True, 'first_contact_frame': first_contact,
            'first_highway_frame': first['frame'],
            'first_movement_frame': moving['frame'],
            'traffic_actor_ids': traffic_ids,
            'minimum_body_envelope_gap_m': min(measured_gaps),
            'movement_body_envelope_gap_m': measured_gaps[moving['frame']],
            'entry_body_envelope_gap_m': measured_gaps[first['frame']],
            'review_completed_native_frame': review['completed_native_frame'],
            'original_native_frame': first['native_frame'], 'bound_sources': bound,
            'boundary_source_sha256': sources['boundary']['sha256'],
            'review_conclusion': manifest['review_conclusion'],
            'legal_safety_decision_claimed': False, 'physical_entry_claimed': False}
