"""Unselected sampled right-turn controller and source-shape proof.

The frozen C111071 cell is straight. This source-derived turn path cannot be
selected until an authorized motorcycle/moped turn cell or accepted reuse exists.
"""
from __future__ import annotations

from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from conditional_opposite_turn import construct, inspect
from cycle_controller import measure
from prove_cycles import fixture

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent


def arc_source(map_bytes: bytes) -> dict:
    geometry = inspect(map_bytes)
    root = ET.fromstring(map_bytes)
    arc = root.find("road[@id='15']/planView/geometry")
    lane = root.find("road[@id='15']/lanes/laneSection/right/lane[@id='-1']/width")
    if arc is None or lane is None:
        raise ValueError('Source turn lane geometry absent')
    width = float(lane.get('a'))
    length = float(arc.get('length'))
    curvature = float(arc.find('arc').get('curvature'))
    if not math.isclose(width, 3.5) or not math.isfinite(length) or length <= 0:
        raise ValueError('Source turn lane width or length differs')
    return {'map_sha256': hashlib.sha256(map_bytes).hexdigest(),
            'start_x_m': float(arc.get('x')), 'start_y_m': float(arc.get('y')),
            'start_heading_rad': float(arc.get('hdg')), 'length_m': length,
            'curvature_per_m': curvature, 'lane_center_offset_m': width / 2,
            'exit_heading_rad': geometry['end_heading_rad'],
            'eligible_cell_verified': False, 'physical_completion_claimed': False}


def lane_center(source: dict, s_m: float) -> tuple[float, float, float]:
    if not math.isfinite(s_m) or not 0 <= s_m <= source['length_m']:
        raise ValueError('Turn progress outside connector')
    h0 = source['start_heading_rad']
    k = source['curvature_per_m']
    h = h0 + k * s_m
    x = source['start_x_m'] + (math.sin(h) - math.sin(h0)) / k
    y = source['start_y_m'] - (math.cos(h) - math.cos(h0)) / k
    d = source['lane_center_offset_m']
    return x + d * math.sin(h), y - d * math.cos(h), h


def validate_path(source: dict, samples: list[dict], first_entry_frame: int) -> dict:
    if len(samples) < 3 or type(first_entry_frame) is not int:
        raise ValueError('Native-shaped turn path samples missing')
    prior_s = -1.0
    prior_frame = first_entry_frame - 1
    for row in samples:
        frame, s = row.get('frame'), row.get('connector_s_m')
        x, y, heading = row.get('x_m'), row.get('y_m'), row.get('heading_rad')
        if (type(frame) is not int or frame != prior_frame + 1 or row.get('road_id') != 15
                or row.get('lane_id') != -1 or not all(isinstance(v, (int, float)) and math.isfinite(v)
                                                        for v in (s, x, y, heading))
                or s <= prior_s):
            raise ValueError('Turn path frame, lane or progress differs')
        expected = lane_center(source, s)
        if math.hypot(x - expected[0], y - expected[1]) > 0.5 or abs(heading - expected[2]) > 0.2:
            raise ValueError('Turn path misses source-derived lane center')
        prior_frame, prior_s = frame, s
    if prior_s < source['length_m'] - 0.01:
        raise ValueError('Turn exit not reached in sampled path')
    return {'first_entry_frame': first_entry_frame, 'last_sample_frame': prior_frame,
            'last_connector_s_m': prior_s, 'source_map_sha256': source['map_sha256'],
            'source_shaped_path_passed': True, 'physical_completion_claimed': False}


def validate_turn(timeline: list, source: dict, samples: list[dict]) -> dict:
    cycles = measure(timeline)
    if not cycles['requested_gate_satisfied'] or cycles['entry_frame'] is None:
        raise ValueError('Measured two-cycle, detector and yield gate absent')
    return validate_path(source, samples, cycles['entry_frame'])


def prove() -> dict:
    map_bytes, binding = construct()
    source = arc_source(map_bytes)
    timeline = fixture(250)
    cycles = measure(timeline)
    if not cycles['requested_gate_satisfied'] or cycles['entry_frame'] != 250:
        raise AssertionError('Two-cycle pre-entry diagnostic differs')
    last = source['length_m']
    samples = []
    for i in range(9):
        s = last * i / 8
        x, y, heading = lane_center(source, s)
        samples.append({'frame': 250 + i, 'road_id': 15, 'lane_id': -1,
                        'connector_s_m': s, 'x_m': x, 'y_m': y, 'heading_rad': heading})
    positive = validate_turn(timeline, source, samples)
    negatives = {}
    def reject(name, call):
        try:
            call()
        except (ValueError, AssertionError):
            negatives[name] = True
        else:
            raise AssertionError('Mutated conditional turn accepted: ' + name)
    reject('one_cycle', lambda: validate_turn(fixture(130), source, samples))
    reject('wrong_lane', lambda: validate_path(source, [{**samples[3], 'lane_id': 1} if i == 3 else row
                                                     for i, row in enumerate(samples)], 250))
    reject('wrong_direction', lambda: validate_path(source, [{**samples[4], 'heading_rad': samples[4]['heading_rad'] + 0.5}
                                                          if i == 4 else row for i, row in enumerate(samples)], 250))
    reject('off_path', lambda: validate_path(source, [{**samples[4], 'x_m': samples[4]['x_m'] + 1.0}
                                                    if i == 4 else row for i, row in enumerate(samples)], 250))
    reject('nonmonotone_progress', lambda: validate_path(source, [{**samples[4], 'connector_s_m': samples[3]['connector_s_m']}
                                                                if i == 4 else row for i, row in enumerate(samples)], 250))
    reject('missing_frame', lambda: validate_path(source, samples[:4] + samples[5:], 250))
    reject('short_exit', lambda: validate_path(source, samples[:-1], 250))
    reject('early_path', lambda: validate_path(source, samples, 249))
    wrong_face = [replace(row, ego_face='circular_red') if row.frame == 100 else row for row in timeline]
    reject('wrong_signal', lambda: validate_turn(wrong_face, source, samples))
    return {'format': 'c111071-conditional-right-turn-path-v1',
            'selected': False, 'source': binding, 'path_source': source,
            'positive': positive, 'two_cycle_timeline_source_kind': 'synthetic_native_sample',
            'negative_mutations_rejected': negatives,
            'actor_eligible_binding_verified': False, 'original_native_observed': False,
            'physical_completion_claimed': False, 'legal_verdict_claimed': False}


if __name__ == '__main__':
    receipt = prove()
    target = PACKAGE / 'conditional-turn'
    target.mkdir(exist_ok=True)
    (target / 'path-proof.json').write_text(json.dumps(receipt, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'positive': receipt['positive']['source_shaped_path_passed'],
                      'negative_count': len(receipt['negative_mutations_rejected'])}, sort_keys=True))
