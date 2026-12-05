"""CPU check for the new Native actor and four-camera review binding."""
import json
from copy import deepcopy

from bridge_entry_source import VIEWS, derive, verify_review
from entry_construction import construction
from entry_native_core import _body
from prove_entry_native_core import Actor


def raw(value):
    return json.dumps(value, sort_keys=True, allow_nan=False).encode()


def rejected(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


def prove():
    config = construction('ample_observed_gap', 'primary')
    ego = Actor(1, -100, -30)
    near = Actor(2, -5, -1.75)
    far = Actor(3, -120, -1.75)
    actors = {'ego': _body(ego), 'approach_1': _body(near),
              'approach_2': _body(far)}
    actor_rows, camera_rows = [], []
    for index in range(config['frame_count']):
        native_frame = 1001 + index
        actor_rows.append({
            'video_frame': index, 'native_frame': native_frame,
            'time_s': index / config['frame_rate_hz'], 'actors': actors,
            'all_vehicle_bodies': {str(item['actor_id']): item
                                   for item in actors.values()},
            'controller_legal_safety_conclusion': None,
        })
        camera_rows.append({
            'video_frame': index, 'native_frame': native_frame,
            'time_s': index / config['frame_rate_hz'],
            'camera_native_frames': {view: native_frame for view in VIEWS},
        })
    actor_source = b''.join(raw(row) + b'\n' for row in actor_rows)
    camera_source = b''.join(raw(row) + b'\n' for row in camera_rows)
    bridge = derive(actor_source, camera_source, [0.0, -10.0], [0.0, 1.0])
    assert bridge['frame_count'] == 600
    assert bridge['rows'][0]['ego_origin_side'] is True
    assert bridge['rows'][0]['ego_moving'] is False
    assert not any(row['ego_highway_side'] for row in bridge['rows'])
    review = {'case_id': config['case_id'], 'source_sha256': {
        'private-entry-actors.jsonl': bridge['actor_source_sha256'],
        'entry-camera-frames.jsonl': bridge['frame_map_source_sha256']}}
    bound = verify_review(raw(review), bridge)
    assert bound['source_case_id'] == config['case_id']
    bad_camera = deepcopy(camera_rows)
    bad_camera[42]['camera_native_frames']['overview'] += 1
    bad_join = rejected(lambda: derive(
        actor_source, b''.join(raw(row) + b'\n' for row in bad_camera),
        [0.0, -10.0], [0.0, 1.0]))
    bad_review = deepcopy(review)
    bad_review['source_sha256']['entry-camera-frames.jsonl'] = '0' * 64
    stale_review = rejected(lambda: verify_review(raw(bad_review), bridge))
    wrong_case = deepcopy(review)
    wrong_case['case_id'] = wrong_case['case_id'].replace('NRS-484B-410',
                                                        'NRS-484B-411')
    wrong_law = rejected(lambda: verify_review(raw(wrong_case), bridge))
    old_case = deepcopy(review)
    old_case['case_id'] = old_case['case_id'].replace('NRS-484B-410',
                                                    'NRS-484B-260')
    old_case['source_sha256']['video_frames.jsonl'] = old_case[
        'source_sha256'].pop('entry-camera-frames.jsonl')
    legacy_bound = verify_review(raw(old_case), bridge)
    assert legacy_bound['source_case_id'] == old_case['case_id']
    assert bad_join and stale_review and wrong_law
    return {'source_rows': len(actor_rows), 'camera_joins': len(camera_rows),
            'new_review_binding': True, 'legacy_review_binding': True,
            'mutations_rejected': 3, 'physical_entry_claimed': False,
            'legal_safety_claimed': False}


if __name__ == '__main__':
    print(json.dumps(prove(), sort_keys=True))
