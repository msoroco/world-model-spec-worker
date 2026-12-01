"""Source-bound imported-map stop reference for proposed straight variants."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from conditional_sign_reference import construct as construct_sign
from conditional_stop_controller import bind_map
from conditional_stop_reference import ROOT, source_check, construct_absence_variant


PACKAGE = Path(__file__).resolve().parent.parent


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def bind_imported_map(map_bytes: bytes, branch: str, survey: dict,
                      review: dict, source_root: Path) -> dict:
    """Reject a changed map or unreviewed absent/sign reference before capture."""
    map_hash = sha(map_bytes)
    if (survey.get('map_sha256') != map_hash or
            survey.get('source_kind') != 'native_imported_map_survey' or
            review.get('review_kind') != 'original_stop_reference_review' or
            review.get('map_sha256') != map_hash or
            review.get('branch') != branch or
            not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip()):
        raise ValueError('Original imported map and stop-reference review differ')
    refs = review.get('source_refs')
    if not isinstance(refs, list) or not refs:
        raise ValueError('Original stop-reference source references absent')
    source_root = Path(source_root).resolve()
    source_hashes = {}
    for ref in refs:
        name = ref.get('path') if isinstance(ref, dict) else None
        if not isinstance(name, str) or not name or name in source_hashes:
            raise ValueError('Original stop-reference source path invalid')
        path = (source_root / name).resolve()
        if source_root not in path.parents or not path.is_file():
            raise ValueError('Original stop-reference source unavailable')
        digest = sha(path.read_bytes())
        if ref.get('sha256') != digest:
            raise ValueError('Original stop-reference source changed')
        source_hashes[name] = digest
    if branch == 'sign_only':
        sign_review = review.get('sign_review')
        if not isinstance(sign_review, dict):
            raise ValueError('Original sign review absent')
        binding = bind_map(map_bytes, branch, original_sign_review=sign_review,
                           source_root=source_root)
        reference_kind = 'stop_sign_or_marking'
    elif branch == 'no_reference':
        if review.get('no_applicable_stop_sign') is not True:
            raise ValueError('Original stop-sign absence review absent')
        binding = bind_map(map_bytes, branch)
        reference_kind = 'intersection_edge'
    elif branch == 'marked_reference':
        binding = bind_map(map_bytes, branch)
        reference_kind = 'stop_sign_or_marking'
    else:
        raise ValueError('Unknown stop-reference branch')
    if survey.get('junction_entry_y_m') != binding['junction_entry_y_m']:
        raise ValueError('Original imported junction boundary differs')
    return {'format': 'c111071-imported-stop-reference-binding-v1',
            'branch': branch, 'map_sha256': map_hash,
            'stop_reference_kind': reference_kind,
            'stop_reference_coordinate_m': binding['front_limit_y_m'],
            'junction_entry_y_m': binding['junction_entry_y_m'],
            'source_sha256': source_hashes,
            'review_sha256': sha(json.dumps(review, sort_keys=True).encode()),
            'original_native_observed': False, 'legal_verdict_claimed': False}


def proof() -> dict:
    marked_root, source = source_check()
    maps = {'marked_reference': Path(__file__).with_name('authored-road.xodr').read_bytes(),
            'no_reference': construct_absence_variant(marked_root),
            'sign_only': construct_sign()}
    scratch = ROOT / '.runtime-work/c111071-imported-stop-binding'
    scratch.mkdir(parents=True, exist_ok=True)
    source_file = scratch / 'synthetic-imported-map-survey.txt'
    source_file.write_text('Synthetic map import survey fixture only.\n')
    source_ref = {'path': source_file.name, 'sha256': sha(source_file.read_bytes())}
    positives = {}
    negatives = 0

    def reject(call):
        nonlocal negatives
        try:
            call()
        except ValueError:
            negatives += 1
        else:
            raise AssertionError('Changed imported stop-reference source accepted')

    for branch, map_bytes in maps.items():
        binding = bind_map(map_bytes, branch,
                           original_sign_review=None if branch != 'sign_only' else {
                               'source_kind': 'original_native_sign_review', 'sign_id': '505',
                               'map_sha256': sha(map_bytes), 'reviewer': 'synthetic-cpu-fixture',
                               'review_date': 'synthetic-cpu-fixture',
                               'indicates_stop_location': True, 'source_refs': [source_ref]},
                           source_root=scratch if branch == 'sign_only' else None)
        survey = {'source_kind': 'native_imported_map_survey', 'map_sha256': sha(map_bytes),
                  'junction_entry_y_m': binding['junction_entry_y_m']}
        review = {'review_kind': 'original_stop_reference_review', 'map_sha256': sha(map_bytes),
                  'branch': branch, 'reviewer': 'synthetic-cpu-fixture',
                  'source_refs': [source_ref], 'no_applicable_stop_sign': True}
        if branch == 'sign_only':
            review['sign_review'] = {
                'source_kind': 'original_native_sign_review', 'sign_id': '505',
                'map_sha256': sha(map_bytes), 'reviewer': 'synthetic-cpu-fixture',
                'review_date': 'synthetic-cpu-fixture',
                'indicates_stop_location': True, 'source_refs': [source_ref]}
        positives[branch] = bind_imported_map(map_bytes, branch, survey, review, scratch)
        reject(lambda m=map_bytes, b=branch, s=survey, r=review:
               bind_imported_map(m, b, {**s, 'map_sha256': '0' * 64}, r, scratch))
        reject(lambda m=map_bytes, b=branch, s=survey, r=review:
               bind_imported_map(m, b, s, {**r, 'source_refs': []}, scratch))
        reject(lambda m=map_bytes, b=branch, s=survey, r=review:
               bind_imported_map(m, b, {**s, 'junction_entry_y_m': -999}, r, scratch))
    reject(lambda: bind_imported_map(maps['no_reference'], 'no_reference',
                                    {'source_kind': 'native_imported_map_survey',
                                     'map_sha256': sha(maps['no_reference']),
                                     'junction_entry_y_m': -7.0},
                                    {'review_kind': 'original_stop_reference_review',
                                     'map_sha256': sha(maps['no_reference']),
                                     'branch': 'no_reference', 'reviewer': 'synthetic-cpu-fixture',
                                     'source_refs': [source_ref],
                                     'no_applicable_stop_sign': False}, scratch))
    return {'format': 'c111071-imported-stop-reference-binding-proof-v1',
            'selected': False, 'source': source, 'positive_branches': positives,
            'negative_mutations_rejected': negatives,
            'synthetic_review_only': True, 'original_native_observed': False}


if __name__ == '__main__':
    result = proof()
    target = PACKAGE / 'conditional-stop/imported-binding-proof.json'
    target.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'branches': list(result['positive_branches']),
                      'negative_mutations_rejected': result['negative_mutations_rejected']}))
