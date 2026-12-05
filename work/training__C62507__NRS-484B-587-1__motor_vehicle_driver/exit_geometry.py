"""Unselected C62507 single-map exit paving with two linked route branches.

Authored links propose topology; exit_runner independently surveys the imported
Native waypoint graph before any original acquisition can proceed.
"""
import math
import xml.etree.ElementTree as ET

from geometry import _road, HIGHWAY_EDGE_Y_M

RAMP_START = (-40 * (2.5 / 9), 0.0)
RAMP_END = (RAMP_START[0] + 40.0, -9.0)
OUTSIDE_OFFSET_X_M = 60.0


def _link(road, predecessor=None, successor=None):
    link = road.find('link')
    for kind, junction in (('predecessor', predecessor), ('successor', successor)):
        if junction is not None:
            ET.SubElement(link, kind, elementType='junction', elementId=str(junction))
    lane_link = ET.SubElement(road.find('lanes/laneSection/right/lane'), 'link')
    if predecessor is not None:
        ET.SubElement(lane_link, 'predecessor', id='-1')
    if successor is not None:
        ET.SubElement(lane_link, 'successor', id='-1')


def _junction(root, ident, pairs):
    junction = ET.SubElement(root, 'junction', id=str(ident), name='authored-exit-merge')
    for index, (incoming, connecting) in enumerate(pairs):
        connection = ET.SubElement(junction, 'connection', id=str(index),
                                   incomingRoad=str(incoming), connectingRoad=str(connecting),
                                   contactPoint='start')
        ET.SubElement(connection, 'laneLink', **{'from': '-1', 'to': '-1'})


def open_drive():
    root = ET.Element('OpenDRIVE')
    ET.SubElement(root, 'header', revMajor='1', revMinor='4',
                  name='C62507 exit candidate only', version='1', date='2026-12-01',
                  north='20', south='-20', east='120', west='-100', vendor='worker')
    x0, f0 = RAMP_START[0], RAMP_END[0]
    x1, f1 = x0 + OUTSIDE_OFFSET_X_M, f0 + OUTSIDE_OFFSET_X_M
    roads = (
        (1, 'upstream controlled highway', (-100, 0), x0 + 100, 'motorway', None, 100, -1),
        (6, 'middle controlled highway', (x0, 0), x1 - x0, 'motorway', 100, 101, 100),
        (7, 'downstream controlled highway', (x1, 0), 120 - x1, 'motorway', 101, None, 101),
        (8, 'upstream frontage', (-100, -9), f0 + 100, 'town', None, 102, -1),
        (2, 'middle frontage', (f0, -9), f1 - f0, 'town', 102, 103, 102),
        (9, 'downstream frontage', (f1, -9), 120 - f1, 'town', 103, None, 103))
    for road_id, name, origin, length, kind, pred, succ, junction in roads:
        _road(root, road_id, name, origin, 0, length, kind)
        road = root.findall('road')[-1]
        road.set('junction', str(junction))
        _link(road, pred, succ)
    dx, dy = RAMP_END[0] - x0, RAMP_END[1]
    for road_id, name, offset, pred, succ in (
            (4, 'indicated exit paving', 0, 100, 102),
            (5, 'outside non-indicated exit paving', OUTSIDE_OFFSET_X_M, 101, 103)):
        _road(root, road_id, name, (x0 + offset, 0), math.atan2(dy, dx),
              math.hypot(dx, dy), 'rural')
        road = root.findall('road')[-1]
        road.set('junction', str(pred))
        _link(road, pred, succ)
    _junction(root, 100, ((1, 4), (1, 6)))
    _junction(root, 101, ((6, 5), (6, 7)))
    _junction(root, 102, ((4, 2), (8, 2)))
    _junction(root, 103, ((5, 9), (2, 9)))
    return ET.tostring(root, encoding='unicode')


def check():
    root = ET.fromstring(open_drive())
    roads = {int(road.get('id')): road for road in root.findall('road')}
    if set(roads) != {1, 2, 4, 5, 6, 7, 8, 9}:
        raise ValueError('Highway/frontage/exit road identity differs')
    kinds = {ident: road.find('type').get('type') for ident, road in roads.items()}
    if any(kinds[ident] != 'motorway' for ident in (1, 6, 7)) or \
            any(kinds[ident] != 'town' for ident in (2, 8, 9)) or \
            any(kinds[ident] != 'rural' for ident in (4, 5)):
        raise ValueError('Controlled-access exit road types differ')
    if not RAMP_END[1] < HIGHWAY_EDGE_Y_M < RAMP_START[1]:
        raise ValueError('Exit paving does not cross highway edge')
    crossing_fraction = (-2.5 - RAMP_START[1]) / (RAMP_END[1] - RAMP_START[1])
    crossings = {4: RAMP_START[0] + 40 * crossing_fraction,
                 5: RAMP_START[0] + OUTSIDE_OFFSET_X_M + 40 * crossing_fraction}
    if abs(crossings[4]) > 1e-9 or abs(crossings[5] - OUTSIDE_OFFSET_X_M) > 1e-9:
        raise ValueError('Exit paving misses footprint crossing')
    expected = {100: {(1, 4), (1, 6)}, 101: {(6, 5), (6, 7)},
                102: {(4, 2), (8, 2)}, 103: {(5, 9), (2, 9)}}
    expected_links = {1: (None, 100), 6: (100, 101), 7: (101, None),
                      8: (None, 102), 2: (102, 103), 9: (103, None),
                      4: (100, 102), 5: (101, 103)}
    for ident, (pred, succ) in expected_links.items():
        road = roads[ident]
        for kind, junction in (('predecessor', pred), ('successor', succ)):
            link = road.find('link/' + kind)
            lane = road.find('lanes/laneSection/right/lane/link/' + kind)
            if junction is None:
                if link is not None or lane is not None:
                    raise ValueError('Authored exit road link differs')
            elif (link is None or lane is None or
                  link.get('elementType') != 'junction' or
                  link.get('elementId') != str(junction) or lane.get('id') != '-1'):
                raise ValueError('Authored exit road link differs')

    def endpoint(ident, end):
        geom = roads[ident].find('planView/geometry')
        s = float(geom.get('length')) if end else 0.0
        return (float(geom.get('x')) + s * math.cos(float(geom.get('hdg'))),
                float(geom.get('y')) + s * math.sin(float(geom.get('hdg'))))

    if len(root.findall('junction')) != 4:
        raise ValueError('Authored exit junctions missing')
    for junction in root.findall('junction'):
        ident = int(junction.get('id'))
        pairs = {(int(c.get('incomingRoad')), int(c.get('connectingRoad')))
                 for c in junction.findall('connection')}
        if ident not in expected or pairs != expected[ident] or any(
                len(c.findall('laneLink')) != 1 or
                c.find('laneLink').get('from') != '-1' or
                c.find('laneLink').get('to') != '-1'
                for c in junction.findall('connection')):
            raise ValueError('Authored exit junction lane links differ')
        for incoming, connecting in pairs:
            if math.dist(endpoint(incoming, True), endpoint(connecting, False)) > 1e-7:
                raise ValueError('Authored exit junction endpoints differ')
    return {'catalog_candidate_cell': 'C62507', 'road_ids': sorted(roads),
            'authored_junction_ids': sorted(expected), 'authored_lane_connections': 8,
            'exit_paving_crosses_edge': True, 'outside_paving_crosses_edge': True,
            'indicated_exit_footprint_crossing_x_m': crossings[4],
            'outside_exit_footprint_crossing_x_m': crossings[5],
            'native_lane_connectivity_verified': False,
            'controlled_access_or_official_authority_verified': False,
            'catalog_actor_eligibility_reviewed': False}
