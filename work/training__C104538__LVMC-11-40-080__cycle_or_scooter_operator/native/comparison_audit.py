"""Independent original-source contrast for each selected U-turn rider class."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from delivery_audit import ASSIGNMENT, check_sources, rows, sha, source


KINDS = {
    'bicycle': ('controlled_1', 'controlled_2', 'controlled_3'),
    'electric_bicycle': ('electric_bicycle_obey', 'electric_bicycle_turn',
                         'electric_bicycle_dismount'),
    'electric_scooter': ('electric_scooter_obey', 'electric_scooter_turn',
                         'electric_scooter_dismount'),
}
SOURCE_FILES = ('native_samples.jsonl', 'rider_native_samples.jsonl',
                'rider-review.jsonl', 'sign-review.json', 'pixel_review.jsonl',
                'capture-seal.json', 'result.json')
AUDITED_SOURCE_FILES = ('trace.jsonl', 'video_frames.jsonl',
                        'native_samples.jsonl', 'rider_native_samples.jsonl',
                        'sign-review.json', 'pixel_review.jsonl')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pose(sample):
    xy = sample.get('native_center_xy_m')
    forward = sample.get('native_forward_xy')
    require(isinstance(xy, list) and len(xy) == 2 and
            isinstance(forward, list) and len(forward) == 2 and
            all(isinstance(v, (int, float)) and math.isfinite(v)
                for v in xy + forward), 'Original comparison pose missing')
    norm = math.hypot(*forward)
    require(norm > 0.1, 'Original comparison heading missing')
    return xy, math.atan2(forward[1], forward[0])


def movement(samples):
    """Measure original Native heading, lane arrival and junction crossing."""
    positions, headings = [], []
    for sample in samples:
        require(sample.get('native_road_id') == 1,
                'Original comparison Native path leaves governed road')
        xy, heading = pose(sample)
        positions.append(xy)
        headings.append((math.cos(heading), math.sin(heading)))
    require(all(math.dist(a, b) <= 1.5 for a, b in
                zip(positions, positions[1:])),
            'Original comparison Native path discontinuous')
    first = [sum(v[j] for v in headings[:20]) for j in (0, 1)]
    last = [sum(v[j] for v in headings[-20:]) for j in (0, 1)]
    denominator = math.hypot(*first) * math.hypot(*last)
    require(denominator >= 1, 'Original comparison endpoint heading unstable')
    cosine = sum(a * b for a, b in zip(first, last)) / denominator
    change = math.degrees(math.acos(max(-1, min(1, cosine))))
    crossing = sum(abs(y) < 1 and -12 <= x <= 12 for x, y in positions)
    return {'heading_change_deg': round(change, 6),
            'center_crossing_frames': crossing,
            'end_lane_id': samples[-1].get('native_lane_id')}


def check_group(machine, samples, labels, approach_frames=221):
    """Compare reviewed behavior and original Native approach pose, not legal outcome."""
    require(machine in KINDS and set(samples) == set(labels) ==
            {'obey', 'turn', 'dismount'}, 'Original comparison group incomplete')
    require(all(len(samples[k]) == len(labels[k]) == 600 for k in samples),
            'Original comparison frame count differs')
    for kind in samples:
        for i, (sample, label) in enumerate(zip(samples[kind], labels[kind])):
            require(sample.get('machine_class') == machine and
                    label.get('frame') == sample.get('frame') == i and
                    type(label.get('mounted')) is bool and
                    type(label.get('u_turn_active')) is bool and
                    type(label.get('walking_machine')) is bool and
                    all(sample.get(field) is None for field in
                        ('mounted', 'walking_machine', 'u_turn_active')) and
                    sample.get('posture_source') == 'original_pixel_review_pending' and
                    sample.get('turn_source') == 'saved_geometry_review_pending',
                    'Original comparison class, frame or rider labels differ')
            center = sample.get('native_center_xy_m')
            rider_xy = [sample.get('x_m'), sample.get('y_m')]
            require(isinstance(center, list) and len(center) == 2 and
                    all(isinstance(value, (int, float)) and math.isfinite(value)
                        for value in center + rider_xy) and
                    math.dist(center, rider_xy) <= 1e-5,
                    'Original rider position differs from Native center')
            require(not (label['mounted'] and label['walking_machine']),
                    'Original mounted and walking conduct conflict')
    for i in range(600):
        fixed = [tuple(samples[k][i].get(field) for field in
                       ('sign_id', 'road_id', 'approach_lane_id'))
                 for k in ('obey', 'turn', 'dismount')]
        require(len(set(fixed)) == 1 and fixed[0] ==
                ('c104538-no-u-turn-1', 1, -1),
                'Original comparison sign or approach changed')
    for i in range(approach_frames):
        require(all(samples[kind][i].get('native_road_id') == 1 and
                    samples[kind][i].get('native_lane_id') == -1
                    for kind in ('obey', 'turn', 'dismount')),
                'Original comparison Native approach road or lane differs')
        anchor_xy, anchor_heading = pose(samples['obey'][i])
        for kind in ('turn', 'dismount'):
            xy, heading = pose(samples[kind][i])
            separation = math.dist(anchor_xy, xy)
            difference = abs(math.atan2(math.sin(heading-anchor_heading),
                                        math.cos(heading-anchor_heading)))
            require(separation <= 0.5 and difference <= math.radians(5),
                    'Original comparison approach pose differs')
        require(all(labels[kind][i]['mounted'] and
                    not labels[kind][i]['u_turn_active'] and
                    not labels[kind][i]['walking_machine']
                    for kind in ('obey', 'turn', 'dismount')),
                'Original comparison behavior diverges during shared approach')
    obey = labels['obey']
    turn = labels['turn']
    dismount = labels['dismount']
    require(all(row['mounted'] and not row['walking_machine'] and
                not row['u_turn_active'] for row in obey),
            'Original obey behavior differs')
    require(all(row['mounted'] and not row['walking_machine'] for row in turn) and
            any(row['u_turn_active'] for row in turn),
            'Original mounted-turn behavior differs')
    first_dismount = next((i for i, row in enumerate(dismount)
                           if not row['mounted']), None)
    first_turn = next((i for i, row in enumerate(dismount)
                       if row['u_turn_active']), None)
    require(first_dismount is not None and first_turn is not None and
            first_dismount < first_turn and
            all(row['mounted'] and not row['walking_machine']
                for row in dismount[:first_dismount]) and
            all(not row['mounted'] and row['walking_machine']
                for row in dismount[first_dismount:]) and
            any(row['u_turn_active'] for row in dismount[first_dismount:]),
            'Original dismount ordering or walking conduct differs')
    geometry = {kind: movement(samples[kind]) for kind in samples}
    require(geometry['obey']['heading_change_deg'] <= 30 and
            geometry['obey']['end_lane_id'] == -1 and
            geometry['obey']['center_crossing_frames'] < 5,
            'Original obey Native path differs from straight movement')
    require(all(geometry[kind]['heading_change_deg'] >= 150 and
                geometry[kind]['end_lane_id'] == 1 and
                geometry[kind]['center_crossing_frames'] >= 5
                for kind in ('turn', 'dismount')),
            'Original turn Native path lacks U-turn geometry')
    for kind in ('turn', 'dismount'):
        require(any(label['u_turn_active'] and
                    abs(sample['native_center_xy_m'][1]) < 1 and
                    -12 <= sample['native_center_xy_m'][0] <= 12
                    for sample, label in zip(samples[kind], labels[kind])),
                'Original reviewed turn does not overlap Native crossing')
    return {'machine_class': machine, 'approach_frames_checked': approach_frames,
            'dismount_frame': first_dismount, 'first_dismounted_turn_frame': first_turn,
            'mounted_turn_frames': sum(row['u_turn_active'] for row in turn),
            'dismounted_turn_frames': sum(row['u_turn_active'] for row in dismount),
            'native_movement': geometry,
            'approach_position_tolerance_m': 0.5,
            'approach_heading_tolerance_deg': 5,
            'engineering_tolerances_not_legal_cutoffs': True,
            'physical_or_legal_acceptance_claimed': False}


def audit(machine, attempts):
    require(machine in KINDS and set(attempts) == {'obey', 'turn', 'dismount'},
            'Original comparison attempt inventory differs')
    samples, labels, sources, reviews = {}, {}, {}, {}
    for kind, suffix in zip(('obey', 'turn', 'dismount'), KINDS[machine]):
        attempt = Path(attempts[kind]).resolve()
        case = ASSIGNMENT + '__' + suffix
        reviews[kind] = check_sources(attempt, case)
        require(reviews[kind].get('format') == 'worker-delivery-audit' and
                reviews[kind].get('passed') is True and
                reviews[kind].get('case_id') == case,
                'Original delivery audit did not pass')
        audited = reviews[kind].get('source_hashes')
        require(isinstance(audited, dict) and
                all(audited.get(name) == sha(source(attempt, name))
                    for name in AUDITED_SOURCE_FILES),
                'Original comparison source differs from delivery audit')
        require(reviews[kind].get('capture_seal_sha256') ==
                sha(source(attempt, 'capture-seal.json')),
                'Original comparison capture seal differs from delivery audit')
        sign_review = json.loads(source(attempt, 'sign-review.json').read_text())
        require(sign_review.get('rider_review_sha256') ==
                sha(source(attempt, 'rider-review.jsonl')),
                'Original comparison rider review differs from sign review')
        rider_samples = rows(source(attempt, 'rider_native_samples.jsonl'))
        native_samples = rows(source(attempt, 'native_samples.jsonl'))
        require(len(rider_samples) == len(native_samples) == 600,
                'Original comparison source join incomplete')
        samples[kind] = [dict(rider, native_center_xy_m=native['native_center_xy_m'],
                              native_forward_xy=native['native_forward_xy'],
                              native_road_id=native.get('native_road_id'),
                              native_lane_id=native.get('native_lane_id'))
                         for rider, native in zip(rider_samples, native_samples)]
        labels[kind] = rows(source(attempt, 'rider-review.jsonl'))
        sources[kind] = {name: sha(source(attempt, name)) for name in SOURCE_FILES}
        sources[kind]['delivery_audit_sha256'] = hashlib.sha256(
            json.dumps(reviews[kind], sort_keys=True).encode()).hexdigest()
    result = check_group(machine, samples, labels)
    return {'format': 'c104538-original-controlled-comparison-v1',
            'passed': True, 'case_ids': [ASSIGNMENT + '__' + suffix
                                          for suffix in KINDS[machine]],
            'original_source_hashes': sources,
            'delivery_audit_source_sha256': sha(Path(__file__).with_name('delivery_audit.py')),
            'comparison_source_sha256': sha(Path(__file__)),
            'comparison': result,
            'physical_or_legal_acceptance_claimed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--machine', choices=tuple(KINDS), required=True)
    for kind in ('obey', 'turn', 'dismount'):
        parser.add_argument('--' + kind, type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.machine, {kind: getattr(args, kind)
                                  for kind in ('obey', 'turn', 'dismount')})
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'passed': True, 'output_sha256': sha(args.output)}, sort_keys=True))


if __name__ == '__main__':
    main()
