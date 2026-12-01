"""Unselected source-derived stop-reference variants for the straight cell.

The statute names a before-intersection fallback when no nearest crosswalk,
stop sign, or pavement marking exists. These are construction inputs only;
neither an authored map nor an engineering stop margin establishes compliance.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
ROOT = PACKAGE.parents[1]
ASSIGNMENT = PACKAGE.name
SOURCE = HERE / 'authored-road.xodr'
LAW = ROOT / 'inputs' / ASSIGNMENT / 'assignment.json'
REFERENCE_IDS = {'501': 'nearest_crosswalk', '502': 'pavement_marking'}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_check() -> tuple[ET.Element, dict]:
    law_bytes = LAW.read_bytes()
    law = json.loads(law_bytes)
    text = law['law']['text']
    if (law['law_id'] != 'NRS-484B-307-9b' or
            law['cell']['maneuver'] != 'straight' or
            'in the absence of any such crosswalk, sign or marking, before entering the intersection' not in text):
        raise ValueError('Frozen stop-reference statute or straight cell differs')
    map_bytes = SOURCE.read_bytes()
    root = ET.fromstring(map_bytes)
    road = root.find("road[@id='1']")
    if road is None or road.find('link/successor').get('elementType') != 'junction':
        raise ValueError('Source approach junction absent')
    objects = {obj.get('id'): obj for obj in road.findall('objects/object')}
    if set(REFERENCE_IDS) - set(objects) or '504' not in objects:
        raise ValueError('Source crosswalk, marking or detector absent')
    return root, {'assignment_sha256': sha(law_bytes), 'source_map_sha256': sha(map_bytes)}


def reference_plan(root: ET.Element) -> dict:
    road = root.find("road[@id='1']")
    if road is None:
        raise ValueError('Source approach road absent')
    geometry = road.find('planView/geometry')
    if geometry is None or geometry.get('hdg') != '1.5707963267948966':
        raise ValueError('Source approach direction differs')
    origin_y = float(geometry.get('y'))
    junction_y = origin_y + float(road.get('length'))
    objects = road.findall('objects/object')
    references = []
    for obj in objects:
        kind = REFERENCE_IDS.get(obj.get('id'))
        if kind is not None:
            references.append({'kind': kind, 'source_id': obj.get('id'),
                               'boundary_y_m': origin_y + float(obj.get('s'))})
    # A stop sign would also need a source-located, reviewed applicable signal.
    # Reject an unrecognized sign instead of declaring the absence branch.
    other_signs = [signal for signal in road.findall('signals/signal')
                   if signal.get('name', '').startswith('stop-')]
    if other_signs:
        raise ValueError('Source stop sign needs separate applicability review')
    if any(row['boundary_y_m'] >= junction_y for row in references):
        raise ValueError('Stop reference not before intersection')
    if references:
        chosen = min(references, key=lambda row: row['boundary_y_m'])
        branch = 'source_located_reference'
        target = chosen['boundary_y_m']
    else:
        branch = 'no_crosswalk_sign_or_marking'
        target = junction_y
    return {'branch': branch, 'source_references': references,
            'engineering_front_limit_y_m': target,
            'junction_entry_y_m': junction_y,
            'must_stop_with_full_body_front_before_limit': True,
            'legal_verdict_claimed': False, 'native_import_verified': False}


def construct_absence_variant(root: ET.Element) -> bytes:
    road = root.find("road[@id='1']")
    objects = road.find('objects')
    for obj in list(objects):
        if obj.get('id') in REFERENCE_IDS:
            objects.remove(obj)
    data = ET.tostring(root, encoding='utf-8') + b'\n'
    if reference_plan(ET.fromstring(data))['branch'] != 'no_crosswalk_sign_or_marking':
        raise ValueError('No-reference construction failed')
    return data


def proof() -> tuple[bytes, dict]:
    root, sources = source_check()
    marked = reference_plan(root)
    if (marked['branch'] != 'source_located_reference' or
            {r['source_id'] for r in marked['source_references']} != {'501', '502'}):
        raise ValueError('Original marked-stop source differs')
    absent_bytes = construct_absence_variant(root)
    absent = reference_plan(ET.fromstring(absent_bytes))
    if absent['engineering_front_limit_y_m'] != absent['junction_entry_y_m']:
        raise ValueError('Absent-reference stop target differs from junction entry')
    negatives = 0
    bad = ET.fromstring(absent_bytes)
    bad.find("road[@id='1']/link/successor").set('elementType', 'road')
    try:
        source_check_map(bad)
    except ValueError:
        negatives += 1
    bad = ET.fromstring(absent_bytes)
    signal = ET.SubElement(bad.find("road[@id='1']/signals"), 'signal',
                           {'id': '999', 'name': 'stop-sign-unreviewed'})
    try:
        reference_plan(bad)
    except ValueError:
        negatives += 1
    bad = ET.fromstring(absent_bytes)
    bad.find("road[@id='1']/planView/geometry").set('hdg', '0')
    try:
        reference_plan(bad)
    except ValueError:
        negatives += 1
    return absent_bytes, {'format': 'c111071-conditional-stop-reference-v1',
                          'selected': False, 'physical_import_verified': False,
                          'source': sources, 'absence_map_sha256': sha(absent_bytes),
                          'marked_plan': marked, 'absence_plan': absent,
                          'controlled_negatives_rejected': negatives}


def source_check_map(root: ET.Element) -> None:
    road = root.find("road[@id='1']")
    if road is None or road.find('link/successor').get('elementType') != 'junction':
        raise ValueError('Source approach junction absent')


if __name__ == '__main__':
    data, receipt = proof()
    target = PACKAGE / 'conditional-stop'
    target.mkdir(exist_ok=True)
    (target / 'authored-no-reference.xodr').write_bytes(data)
    (target / 'source-proof.json').write_text(json.dumps(receipt, sort_keys=True, indent=2) + '\n')
    print(json.dumps(receipt, sort_keys=True))
