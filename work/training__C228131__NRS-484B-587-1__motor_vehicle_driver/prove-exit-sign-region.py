"""Synthetic source-video pixel-region proof for the unselected exit review."""
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUTPUT_ROOT = Path(os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve()
SCRATCH_ROOT = (REPO / '.runtime-work').resolve()
if OUTPUT_ROOT != SCRATCH_ROOT and SCRATCH_ROOT not in OUTPUT_ROOT.parents:
    raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work')
sys.path.insert(0, str(HERE / 'native'))
from exit_finalize import _review_frame_rgb_evidence


def main():
    video = SCRATCH_ROOT / 'c228131-exit-media' / 'overview.mkv'
    if not video.is_file():
        raise ValueError('Materialize the existing synthetic media proof first')
    evidence = _review_frame_rgb_evidence(video, 100, (1920, 1080),
                                          [100, 100, 200, 200])
    if len(evidence['region_rgb_sha256']) != 64:
        raise AssertionError('Reviewed region was not decoded')
    bad_region_rejected = False
    try:
        _review_frame_rgb_evidence(video, 100, (1920, 1080),
                                   [1900, 100, 1930, 200])
    except ValueError as exc:
        bad_region_rejected = 'pixel region invalid' in str(exc)
    if not bad_region_rejected:
        raise AssertionError('Out-of-frame reviewed region was accepted')
    proof = {'format': 'c228131-unselected-exit-sign-region-cpu-proof-v1',
             'synthetic_only': True, 'selected_for_delivery': False,
             'original_native_observed': False,
             'video_sha256': hashlib.sha256(video.read_bytes()).hexdigest(),
             'reviewed_video_frame': 100, **evidence,
             'out_of_frame_region_rejected': bad_region_rejected,
             'device_visible_verified': False,
             'official_device_authority_verified': False}
    path = HERE / 'exit-sign-region-cpu-proof.json'
    path.write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps({'proof': str(path.relative_to(REPO)),
                      'proof_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
