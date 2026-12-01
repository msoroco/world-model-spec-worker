"""Condense the pinned saved-processing receipt without returning bulky media."""

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CASE = HERE.name + '__tour_bus_above'
VIEWS = ('overview.mkv', 'approach.mkv', 'reference_corner.mkv',
         'driver_reference.mkv')


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def summarize(version, attempt):
    version, attempt = Path(version).resolve(), Path(attempt).resolve()
    scratch = (REPO / '.runtime-work').resolve()
    if scratch not in version.parents or scratch not in attempt.parents:
        raise ValueError('Saved sources must remain under .runtime-work')
    stage = json.loads((HERE / 'current-staged-long-saved-attempt-proof.json').read_text())
    receipt_path = version / 'processing.json'
    receipt = json.loads(receipt_path.read_text())
    if (receipt.get('format') != 'worker-saved-processing' or
            receipt.get('case_id') != CASE or
            receipt.get('candidate_id') != 'fallback3' or
            receipt.get('passed') is not True or
            receipt.get('recorded_only') is not True or
            receipt.get('originals_preserved') is not True or
            receipt.get('missing_evidence') is not False or
            receipt.get('physical_acceptance_claimed') is not False or
            receipt.get('legal_acceptance_claimed') is not False):
        raise ValueError('Pinned saved-processing receipt is incomplete')
    if receipt['timestamp_joins'] != {
            'frames': 36122, 'passed': True,
            'missing_original_trace_or_map': False}:
        raise ValueError('Pinned saved-processing timestamp joins differ')
    sources = receipt['original_source_hashes']
    expected = {
        'trace.jsonl': stage['full_trace_sha256'],
        'video_frames.jsonl': stage['full_frame_map_sha256'],
        'capture/native/frames.jsonl': stage['native_frame_index_sha256'],
        'capture/manifest.json': stage['capture_manifest_sha256'],
    }
    expected.update({view: stage['camera_playlist_sha256'][view[:-4]]
                     for view in VIEWS})
    for name, checksum in expected.items():
        if sources.get(name) != checksum or sha(attempt / name) != checksum:
            raise ValueError('Pinned original source binding differs: ' + name)
    decodes = {}
    expected_by_sha = {expected[view]: view for view in VIEWS}
    if len(expected_by_sha) != len(VIEWS):
        raise ValueError('Selected camera sources are not distinct')
    for index in range(len(VIEWS)):
        path = version / f'source-{index}.json'
        data = json.loads(path.read_text())
        view = expected_by_sha.get(data.get('video_sha256'))
        if (data.get('passed') is not True or data.get('frames') != 36122 or
                view is None or view in decodes):
            raise ValueError('Pinned source video decode differs')
        decodes[view] = sha(path)
    final_path = version / 'final-decode.json'
    final = json.loads(final_path.read_text())
    if final.get('passed') is not True or final.get('frames') != 36122:
        raise ValueError('Pinned final video decode differs')
    return {
        'format': 'c150142-current-long-pinned-saved-summary-v1',
        'passed': True, 'case_id': CASE, 'candidate_id': 'fallback3',
        'source_kind': 'synthetic_native_sample', 'frames': 36122,
        'recorded_only': True, 'originals_preserved': True,
        'processing_sha256': sha(receipt_path),
        'analysis_log_sha256': sha(version / 'analysis.log'),
        'result_sha256': sha(version / 'analysis/result.json'),
        'source_decode_sha256': decodes,
        'final_decode_sha256': sha(final_path),
        'bound_original_sha256': expected,
        'script_sha256': sha(Path(__file__)),
        'official_public_compatibility_passed': False,
        'original_native_observed': False,
        'physical_acceptance_claimed': False,
        'legal_acceptance_claimed': False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', type=Path, required=True)
    parser.add_argument('--attempt', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(summarize(args.version, args.attempt), sort_keys=True,
                     indent=2))


if __name__ == '__main__':
    main()
