"""Exercise variant-aware Native writer geometry and saved source bridge."""

import hashlib
import json
from pathlib import Path
import tempfile

from conditional_sign_reference import construct as construct_sign
from conditional_stop_reference import construct_absence_variant, source_check
from live_capture import body_road_relation, map_check, road_reference
from prove_source_bridge import fixture, write
from saved_measurement import analyze
from source_bridge import convert, sha


HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parents[2] / '.runtime-work'


def variant(root: Path, branch: str):
    attempt, review_path, review = fixture(root)
    marked, _ = source_check()
    map_bytes = (construct_absence_variant(marked) if branch == 'no_reference'
                 else construct_sign())
    map_path = attempt / 'road.xodr'
    map_path.write_bytes(map_bytes)
    assert map_check(map_path)['stop_reference_branch'] == branch
    reference = road_reference(map_path)
    survey = json.loads((attempt / 'map-import-survey.json').read_text())
    survey['map_sha256'] = sha(map_path)
    survey['road_reference'] = reference
    write(attempt / 'map-import-survey.json', survey)
    raw_path = attempt / 'native_raw_readback.jsonl'
    rows = [json.loads(line) for line in raw_path.read_text().splitlines()]
    for row in rows:
        row['road_relation_from_original_body'] = body_road_relation(row, reference)
    raw_path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
    review['source_sha256']['native_raw_readback.jsonl'] = sha(raw_path)
    review['source_sha256']['map-import-survey.json'] = sha(attempt / 'map-import-survey.json')
    source_ref = {'path': 'road.xodr', 'sha256': sha(map_path)}
    if branch == 'no_reference':
        review['no_crosswalk_sign_or_marking_reviewed'] = True
        review['stop_reference_source_refs'] = [source_ref]
    else:
        review['stop_reference_sign_review'] = {
            'sign_id': '505', 'indicates_stop_location': True,
            'source_refs': [source_ref]}
    write(review_path, review)
    return attempt, review_path, review


def main():
    positives = {}
    negatives = []
    with tempfile.TemporaryDirectory(prefix='c111071-variant-bridge-', dir=SCRATCH) as tmp:
        root = Path(tmp)
        for branch in ('no_reference', 'sign_only'):
            attempt, review_path, review = variant(root / branch, branch)
            receipt = convert(attempt, review_path)
            measurement = analyze(attempt)
            geometry = json.loads((attempt / 'road_geometry.json').read_text())
            assert receipt['frames'] == 600
            assert measurement['case_observation']['two_cycles_before_entry']
            assert geometry['stop_reference_kind'] == (
                'intersection_edge' if branch == 'no_reference' else 'stop_sign_or_marking')
            positives[branch] = {
                'map_sha256': sha(attempt / 'road.xodr'),
                'road_geometry_sha256': sha(attempt / 'road_geometry.json'),
                'stop_reference_coordinate_m': geometry['stop_reference_coordinate_m'],
                'entry_frame': measurement['case_observation']['entry_frame']}
            bad_attempt, bad_review_path, bad_review = variant(root / (branch + '-bad'), branch)
            if branch == 'no_reference':
                bad_review['no_crosswalk_sign_or_marking_reviewed'] = False
            else:
                bad_review['stop_reference_sign_review']['indicates_stop_location'] = False
            write(bad_review_path, bad_review)
            try:
                convert(bad_attempt, bad_review_path)
            except ValueError:
                negatives.append(branch + '-missing-review')
            else:
                raise AssertionError('Unreviewed stop-reference variant accepted')
    receipt = {'format': 'c111071-variant-native-bridge-cpu-v1',
               'passed': True, 'positive_branches': positives,
               'negative_rejections': negatives, 'synthetic_source_only': True,
               'original_native_observed': False, 'physical_acceptance_claimed': False,
               'writer_sha256': sha(HERE / 'live_capture.py'),
               'bridge_sha256': sha(HERE / 'source_bridge.py')}
    target = HERE.parent / 'conditional-stop/variant-native-bridge-proof.json'
    target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'branches': list(positives), 'negative_rejections': negatives,
                      'receipt_sha256': hashlib.sha256(target.read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
