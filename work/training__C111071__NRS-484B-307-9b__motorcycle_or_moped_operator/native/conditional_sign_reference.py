"""Conditional sign-only stop-reference construction, pending source review."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from conditional_stop_reference import SOURCE, ROOT, PACKAGE, sha, source_check


SIGN_ID = '505'
SIGN_NAME = 'stop-reference-proposal'


def construct() -> bytes:
    root, _ = source_check()
    road = root.find("road[@id='1']")
    objects = road.find('objects')
    for item in list(objects):
        if item.get('id') in ('501', '502'):
            objects.remove(item)
    signals = road.find('signals')
    if any(item.get('id') == SIGN_ID for item in signals):
        raise ValueError('Proposed sign ID already used')
    ET.SubElement(signals, 'signal', {'id': SIGN_ID, 'name': SIGN_NAME,
                                    's': '226', 't': '-3.5', 'orientation': '+',
                                    'dynamic': 'no', 'type': 'stop-reference-unreviewed'})
    data = ET.tostring(root, encoding='utf-8') + b'\n'
    inspect(data)
    return data


def inspect(data: bytes) -> dict:
    root = ET.fromstring(data)
    road = root.find("road[@id='1']")
    sign = road.find(f"signals/signal[@id='{SIGN_ID}']")
    if sign is None or sign.get('name') != SIGN_NAME or sign.get('orientation') != '+':
        raise ValueError('Source-located proposed stop sign absent')
    if any(item.get('id') in ('501', '502') for item in road.findall('objects/object')):
        raise ValueError('Sign-only branch still has crosswalk or marking')
    geometry = road.find('planView/geometry')
    if geometry.get('hdg') != '1.5707963267948966' or road.find('link/successor').get('elementType') != 'junction':
        raise ValueError('Source sign approach or junction differs')
    sign_y = float(geometry.get('y')) + float(sign.get('s'))
    junction_y = float(geometry.get('y')) + float(road.get('length'))
    if not sign_y < junction_y:
        raise ValueError('Proposed stop sign is beyond intersection')
    return {'proposed_sign_id': SIGN_ID, 'proposed_sign_y_m': sign_y,
            'junction_entry_y_m': junction_y,
            'engineering_front_limit_y_m': sign_y,
            'source_review_pending': True, 'physical_import_verified': False,
            'legal_verdict_claimed': False}


def bind_original_review(map_bytes: bytes, review: dict, source_root: Path) -> dict:
    """Fail closed until a reviewed original sign source joins this exact map."""
    plan = inspect(map_bytes)
    if (review.get('source_kind') != 'original_native_sign_review' or
            review.get('sign_id') != plan['proposed_sign_id'] or
            review.get('map_sha256') != sha(map_bytes) or
            not review.get('reviewer') or not review.get('review_date') or
            review.get('indicates_stop_location') is not True):
        raise ValueError('Original applicable stop sign review missing')
    refs = review.get('source_refs')
    if not isinstance(refs, list) or not refs:
        raise ValueError('Original stop sign source references missing')
    source_root = Path(source_root).resolve()
    hashes = {}
    for ref in refs:
        relative = ref.get('path') if isinstance(ref, dict) else None
        if not isinstance(relative, str) or not relative:
            raise ValueError('Original stop sign source path missing')
        path = (source_root / relative).resolve()
        if source_root not in path.parents or not path.is_file():
            raise ValueError('Original stop sign source unavailable')
        digest = sha(path.read_bytes())
        if digest != ref.get('sha256') or relative in hashes:
            raise ValueError('Original stop sign source changed')
        hashes[relative] = digest
    return {'map_sha256': sha(map_bytes), 'original_sign_source_sha256': hashes,
            'review_sha256': sha(json.dumps(review, sort_keys=True).encode()),
            'engineering_front_limit_y_m': plan['engineering_front_limit_y_m'],
            'physical_acceptance_claimed': False}


def proof() -> tuple[bytes, dict]:
    data = construct()
    plan = inspect(data)
    negatives = 0
    scratch = ROOT / '.runtime-work/c111071-sign-review-tests'
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        source_root = Path(directory)
        source = source_root / 'sign-review-synthetic.txt'
        source.write_text('Synthetic sign review fixture only.\n')
        review = {'source_kind': 'original_native_sign_review', 'sign_id': SIGN_ID,
                  'map_sha256': sha(data), 'reviewer': 'synthetic-test',
                  'review_date': 'synthetic-test', 'indicates_stop_location': True,
                  'source_refs': [{'path': source.name, 'sha256': sha(source.read_bytes())}]}
        bind_original_review(data, review, source_root)
        for altered in ({**review, 'sign_id': '999'},
                        {**review, 'map_sha256': '0' * 64},
                        {**review, 'indicates_stop_location': False}):
            try:
                bind_original_review(data, altered, source_root)
            except ValueError:
                negatives += 1
            else:
                raise AssertionError('Changed sign review accepted')
        source.write_text('Changed synthetic source.\n')
        try:
            bind_original_review(data, review, source_root)
        except ValueError:
            negatives += 1
        else:
            raise AssertionError('Changed sign source accepted')
    bad = ET.fromstring(data)
    bad.find(f"road[@id='1']/signals/signal[@id='{SIGN_ID}']").set('s', '234')
    try:
        inspect(ET.tostring(bad, encoding='utf-8'))
    except ValueError:
        negatives += 1
    else:
        raise AssertionError('Sign after junction accepted')
    return data, {'format': 'c111071-conditional-sign-reference-v1',
                  'selected': False, 'review_available': False,
                  'physical_import_verified': False,
                  'source_map_sha256': sha(SOURCE.read_bytes()),
                  'sign_only_map_sha256': sha(data), 'plan': plan,
                  'synthetic_source_gate_negatives_rejected': negatives}


if __name__ == '__main__':
    data, receipt = proof()
    target = PACKAGE / 'conditional-sign'
    target.mkdir(exist_ok=True)
    (target / 'authored-sign-only.xodr').write_bytes(data)
    (target / 'source-proof.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print(json.dumps(receipt, sort_keys=True))
