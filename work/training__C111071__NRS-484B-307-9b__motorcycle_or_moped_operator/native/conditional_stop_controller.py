"""Unselected source-bound stop-reference controller proposal.

The selected C111071 cases retain their marked crosswalk. This module proves
that a future no-reference or sign-only variant could select a different
measured stop boundary without treating a commanded brake as a stop receipt.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from conditional_stop_reference import ROOT, reference_plan, source_check, construct_absence_variant
from conditional_sign_reference import bind_original_review, construct as construct_sign, inspect as inspect_sign

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def bind_map(map_bytes: bytes, branch: str, *, original_sign_review: dict | None = None, source_root: Path | None = None) -> dict:
    """Choose an engineering body-front limit from the exact authored map."""
    if branch not in ('marked_reference', 'no_reference', 'sign_only'):
        raise ValueError('Unknown stop-reference branch')
    root = ET.fromstring(map_bytes)
    road = root.find("road[@id='1']")
    if road is None or road.find('link/successor') is None or road.find('link/successor').get('elementType') != 'junction':
        raise ValueError('Expected straight approach and junction absent')
    if branch == 'sign_only':
        plan = inspect_sign(map_bytes)
        if not isinstance(original_sign_review, dict) or source_root is None:
            raise ValueError('Original sign applicability review required')
        bind_original_review(map_bytes, original_sign_review, source_root)
        limit = plan['engineering_front_limit_y_m']
        junction = plan['junction_entry_y_m']
    else:
        plan = reference_plan(root)
        expected = 'source_located_reference' if branch == 'marked_reference' else 'no_crosswalk_sign_or_marking'
        if plan['branch'] != expected:
            raise ValueError('Stop-reference map branch differs')
        limit = plan['engineering_front_limit_y_m']
        junction = plan['junction_entry_y_m']
    if not math.isfinite(limit) or not math.isfinite(junction) or limit > junction:
        raise ValueError('Stop boundary is invalid')
    return {'branch': branch, 'map_sha256': digest(map_bytes),
            'front_limit_y_m': limit, 'junction_entry_y_m': junction,
            'source_review_required': branch == 'sign_only',
            'legal_verdict_claimed': False, 'original_native_observed': False}


def measured_halt(rows: list[dict], binding: dict, *, required_frames: int = 10) -> dict:
    """Check sequential original-shaped body samples; no commanded stop counts."""
    if not isinstance(rows, list) or len(rows) < required_frames or required_frames < 2:
        raise ValueError('Measured halt sample span missing')
    if binding.get('branch') not in ('marked_reference', 'no_reference', 'sign_only'):
        raise ValueError('Stop-reference binding missing')
    limit = binding['front_limit_y_m']
    previous = None
    eligible = []
    for row in rows:
        frame = row.get('frame')
        front = row.get('full_body_front_y_m')
        speed = row.get('speed_mps')
        if (type(frame) is not int or (previous is not None and frame != previous + 1)
                or not isinstance(front, (int, float)) or not math.isfinite(front)
                or not isinstance(speed, (int, float)) or not math.isfinite(speed) or speed < 0):
            raise ValueError('Original-shaped body sample invalid')
        previous = frame
        eligible.append(front < limit and speed <= 0.05)
    first = next((rows[i]['frame'] for i in range(len(rows) - required_frames + 1)
                  if all(eligible[i:i + required_frames])), None)
    if first is None:
        raise ValueError('No measured full-body halt before source boundary')
    return {'branch': binding['branch'], 'map_sha256': binding['map_sha256'],
            'stop_start_frame': first, 'required_frames': required_frames,
            'body_front_observed': True, 'legal_verdict_claimed': False,
            'physical_completion_claimed': False}


def request_brake(row: dict, binding: dict, *, observed_cycles: int,
                  conflict_present: bool, halt_verified: bool) -> dict:
    """Request braking from source-shaped post-tick body and phase observations."""
    if binding.get('branch') not in ('marked_reference', 'no_reference', 'sign_only'):
        raise ValueError('Stop-reference binding missing')
    frame = row.get('frame')
    front = row.get('full_body_front_y_m')
    speed = row.get('speed_mps')
    limit = binding['front_limit_y_m']
    junction = binding['junction_entry_y_m']
    if (type(frame) is not int or frame < 0 or frame >= 600
            or type(front) not in (int, float) or not math.isfinite(front)
            or type(speed) not in (int, float) or not math.isfinite(speed) or speed < 0
            or type(observed_cycles) is not int or observed_cycles < 0
            or type(conflict_present) is not bool or type(halt_verified) is not bool):
        raise ValueError('Original-shaped controller observation invalid')
    if front >= junction and observed_cycles < 2:
        raise ValueError('Original body entered junction before two measured cycles')
    if front >= limit and observed_cycles < 2:
        raise ValueError('Original body passed stop reference before two measured cycles')
    hold = bool(conflict_present or
                (front >= limit - 2.0 and (observed_cycles < 2 or not halt_verified)))
    return {'frame': frame, 'request_brake': hold,
            'reason': 'conflict_or_wait' if hold else 'approach_or_release',
            'source_branch': binding['branch'], 'map_sha256': binding['map_sha256'],
            'observed_cycles': observed_cycles, 'halt_verified': halt_verified,
            'physical_completion_claimed': False}


def observed_cycles_after_halt(phase_rows: list[dict], halt_frame: int) -> int:
    """Recount complete signal cycles from sequential readback after the halt."""
    if type(halt_frame) is not int or not phase_rows:
        raise ValueError('Measured halt or signal readback missing')
    phases = ('cross_green', 'cross_yellow', 'cross_red')
    previous_frame = None
    previous_phase = None
    initial = None
    visited = set()
    count = 0
    for row in phase_rows:
        frame, phase = row.get('frame'), row.get('cross_phase_observed')
        if (type(frame) is not int or (previous_frame is not None and frame != previous_frame + 1)
                or phase not in phases):
            raise ValueError('Original-shaped phase readback invalid')
        previous_frame = frame
        if frame < halt_frame:
            continue
        if initial is None:
            initial = phase
        elif phase != previous_phase:
            if (previous_phase, phase) not in ((phases[0], phases[1]),
                                                (phases[1], phases[2]),
                                                (phases[2], phases[0])):
                raise ValueError('Original phase transition order differs')
            if phase == initial:
                if visited == set(phases) - {initial}:
                    count += 1
                visited.clear()
            else:
                visited.add(phase)
        previous_phase = phase
    if initial is None:
        raise ValueError('Signal readback after measured halt absent')
    return count


def proof() -> dict:
    marked_root, sources = source_check()
    maps = {
        'marked_reference': ET.tostring(marked_root, encoding='utf-8') + b'\n',
        'no_reference': construct_absence_variant(marked_root),
        'sign_only': construct_sign(),
    }
    scratch = ROOT / '.runtime-work' / 'c111071-controller-sources'
    scratch.mkdir(parents=True, exist_ok=True)
    review_source = scratch / 'synthetic-sign-review.txt'
    review_source.write_text('Synthetic sign review fixture only.\n')
    review = {'source_kind': 'original_native_sign_review', 'sign_id': '505',
              'map_sha256': digest(maps['sign_only']), 'reviewer': 'synthetic-cpu-fixture',
              'review_date': 'synthetic-cpu-fixture', 'indicates_stop_location': True,
              'source_refs': [{'path': review_source.name, 'sha256': digest(review_source.read_bytes())}]}
    bindings = {}
    for branch, map_bytes in maps.items():
        bindings[branch] = bind_map(map_bytes, branch,
                                    original_sign_review=review if branch == 'sign_only' else None,
                                    source_root=scratch if branch == 'sign_only' else None)
    if not (bindings['marked_reference']['front_limit_y_m'] == bindings['sign_only']['front_limit_y_m'] < bindings['no_reference']['front_limit_y_m']):
        raise AssertionError('Authored stop-reference order differs')
    positives = {}
    for branch, binding in bindings.items():
        limit = binding['front_limit_y_m']
        rows = [{'frame': i, 'full_body_front_y_m': limit - 0.25,
                 'speed_mps': 0.0 if i >= 2 else 1.0} for i in range(15)]
        positives[branch] = measured_halt(rows, binding)
        if positives[branch]['stop_start_frame'] != 2:
            raise AssertionError('Measured stop start differs')
    negatives = 0
    def reject(call):
        nonlocal negatives
        try:
            call()
        except ValueError:
            negatives += 1
        else:
            raise AssertionError('Unsafe stop-reference mutation accepted')
    reject(lambda: bind_map(maps['no_reference'], 'marked_reference'))
    reject(lambda: bind_map(maps['marked_reference'], 'no_reference'))
    reject(lambda: bind_map(maps['sign_only'], 'sign_only'))
    reject(lambda: bind_map(maps['sign_only'], 'sign_only', original_sign_review={**review, 'map_sha256': '0' * 64}, source_root=scratch))
    reject(lambda: bind_map(maps['sign_only'], 'sign_only', original_sign_review=review))
    for branch, binding in bindings.items():
        limit = binding['front_limit_y_m']
        clean = [{'frame': i, 'full_body_front_y_m': limit - 0.25, 'speed_mps': 0.0} for i in range(12)]
        reject(lambda b=binding, r=clean, l=limit: measured_halt([{**row, 'full_body_front_y_m': l + 0.01} for row in r], b))
        reject(lambda b=binding, r=clean: measured_halt([{**row, 'speed_mps': 0.1} for row in r], b))
        reject(lambda b=binding, r=clean: measured_halt([*r[:5], {**r[5], 'frame': 99}, *r[6:]], b))
    control_positives = {}
    phase_rows = [{'frame': frame, 'cross_phase_observed': phase}
                  for frame, phase in enumerate(('cross_green', 'cross_yellow', 'cross_red',
                                                  'cross_green', 'cross_yellow', 'cross_red',
                                                  'cross_green'), start=100)]
    if observed_cycles_after_halt(phase_rows, 100) != 2:
        raise AssertionError('Original-shaped two-cycle recount differs')
    reject(lambda: observed_cycles_after_halt([*phase_rows[:2],
                                               {**phase_rows[2], 'cross_phase_observed': 'cross_green'},
                                               *phase_rows[3:]], 100))
    reject(lambda: observed_cycles_after_halt([*phase_rows[:3],
                                               {**phase_rows[3], 'frame': 999},
                                               *phase_rows[4:]], 100))
    reject(lambda: observed_cycles_after_halt(phase_rows, 200))
    for branch, binding in bindings.items():
        limit = binding['front_limit_y_m']
        row = {'frame': 100, 'full_body_front_y_m': limit - 1.0, 'speed_mps': 0.0}
        approach = request_brake({**row, 'full_body_front_y_m': limit - 4.0}, binding,
                                 observed_cycles=0, conflict_present=False, halt_verified=False)
        wait = request_brake(row, binding, observed_cycles=1, conflict_present=False,
                             halt_verified=True)
        release = request_brake(row, binding,
                                observed_cycles=observed_cycles_after_halt(phase_rows, 100),
                                conflict_present=False,
                                halt_verified=True)
        conflict = request_brake(row, binding, observed_cycles=2, conflict_present=True,
                                 halt_verified=True)
        unverified = request_brake(row, binding, observed_cycles=2, conflict_present=False,
                                   halt_verified=False)
        if (approach['request_brake'] or not wait['request_brake']
                or release['request_brake'] or not conflict['request_brake']
                or not unverified['request_brake']):
            raise AssertionError('Measured stop-reference brake request differs')
        control_positives[branch] = {'approach': approach, 'wait': wait,
                                     'release': release, 'conflict': conflict,
                                     'unverified_halt': unverified}
        reject(lambda b=binding, r=row, l=limit: request_brake(
            {**r, 'full_body_front_y_m': l}, b, observed_cycles=1,
            conflict_present=False, halt_verified=True))
        reject(lambda b=binding, r=row: request_brake(
            r, b, observed_cycles=-1, conflict_present=False, halt_verified=True))
        reject(lambda b=binding, r=row: request_brake(
            r, b, observed_cycles=1, conflict_present=None, halt_verified=True))
        reject(lambda b=binding, r=row: request_brake(
            r, b, observed_cycles=1, conflict_present=False, halt_verified=None))
    return {'format': 'c111071-conditional-stop-controller-proof-v1',
            'selected': False, 'source': sources, 'bindings': bindings,
            'measured_positive': positives, 'control_positive': control_positives,
            'phase_recount_positive': {'halt_frame': 100, 'complete_cycles': 2},
            'negative_mutations_rejected': negatives,
            'original_native_observed': False, 'sign_review_fixture_only': True,
            'physical_completion_claimed': False}


if __name__ == '__main__':
    receipt = proof()
    target = PACKAGE / 'conditional-stop'
    target.mkdir(exist_ok=True)
    (target / 'controller-proof.json').write_text(json.dumps(receipt, sort_keys=True, indent=2) + '\n')
    print(json.dumps(receipt, sort_keys=True))
