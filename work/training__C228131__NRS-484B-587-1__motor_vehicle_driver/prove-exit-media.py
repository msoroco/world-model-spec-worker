"""Full-frame CPU source audit for the unselected controlled-access exit plan."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / '.runtime-work' / 'c228131-exit-media'
OUTPUT_ROOT = Path(os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve()
if OUTPUT_ROOT != (REPO / '.runtime-work').resolve() and (REPO / '.runtime-work').resolve() not in OUTPUT_ROOT.parents:
    raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work before runtime import')
sys.path.insert(0, str(REPO / 'runtime' / 'scenario_pipeline'))
sys.path.insert(0, str(HERE / 'native'))
from worker_exchange.media import audit, check_four_view_sources, verify_receipt
from exit_finalize import _decode_original_sources, _review_frame_rgb_sha256

FRAMES = 600
SIZES = {'overview': (1920, 1080), 'approach': (1280, 720),
         'reference_corner': (1280, 720), 'driver_reference': (1280, 720)}
COLORS = {'overview': 'blue', 'approach': 'green',
          'reference_corner': 'yellow', 'driver_reference': 'red'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    mapping = SCRATCH / 'video_frames.jsonl'
    if not mapping.exists():
        with mapping.open('w') as stream:
            for index in range(FRAMES):
                native = index + 100
                row = {'video_frame': index, 'native_frame': native,
                       'time_s': index / 20,
                       'camera_native_frames': {name: native for name in SIZES}}
                stream.write(json.dumps(row, sort_keys=True, separators=(',', ':')) + '\n')
    sources = {}
    for name, (width, height) in SIZES.items():
        path = SCRATCH / (name + '.mkv')
        if not path.exists():
            command = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                       '-f', 'lavfi', '-i', f'color=c={COLORS[name]}:s={width}x{height}:r=20',
                       '-frames:v', str(FRAMES), '-an', '-c:v', 'libx264',
                       '-preset', 'ultrafast', '-threads', '2', '-pix_fmt', 'yuv420p', str(path)]
            subprocess.run(command, check=True, timeout=1200)
        sources[name] = path
    check_four_view_sources(sources)
    receipts = {}
    map_hash = sha(mapping)
    for name, video in sources.items():
        receipt = SCRATCH / (name + '-source-decode.json')
        result = audit(video, FRAMES, mapping_sha256=map_hash, threads=2, receipt=receipt)
        assert result['frames'] == FRAMES
        receipts[name] = {'video_sha256': sha(video), 'decode_receipt_sha256': sha(receipt),
                          'decoded_frames': result['frames'], 'dimensions': result['dimensions']}
    decoded_by_finalizer = _decode_original_sources(
        {name + '.mkv': path for name, path in sources.items()}, map_hash)
    if set(decoded_by_finalizer) != set(SIZES) or any(
            decoded_by_finalizer[name]['video_sha256'] != sha(path)
            for name, path in sources.items()):
        raise AssertionError('Saved exit finalizer did not bind four full source decodes')
    frame_hash = _review_frame_rgb_sha256(sources['overview'], 100, SIZES['overview'])
    if len(frame_hash) != 64:
        raise AssertionError('Reviewed overview frame was not decoded')
    missing_frame_rejected = False
    try:
        _review_frame_rgb_sha256(sources['overview'], FRAMES, SIZES['overview'])
    except ValueError as exc:
        missing_frame_rejected = 'reviewed pixel frame missing' in str(exc)
    if not missing_frame_rejected:
        raise AssertionError('Missing reviewed frame was accepted')
    stale = False
    try:
        verify_receipt(sources['overview'], SCRATCH / 'overview-source-decode.json',
                       FRAMES - 1, mapping_sha256=map_hash)
    except ValueError as exc:
        stale = 'Stale/incompatible' in str(exc)
    if not stale:
        raise AssertionError('Changed expected frame count did not reject decode receipt')
    swapped = False
    try:
        verify_receipt(sources['approach'], SCRATCH / 'overview-source-decode.json',
                       FRAMES, mapping_sha256=map_hash)
    except ValueError as exc:
        swapped = 'Stale/incompatible' in str(exc)
    if not swapped:
        raise AssertionError('Swapped camera source did not reject decode receipt')
    proof = {'format': 'c228131-unselected-exit-media-cpu-proof-v1',
             'synthetic_only': True, 'selected_for_delivery': False,
             'original_native_observed': False, 'frame_map_sha256': map_hash,
             'four_camera_sources_checked': True,
             'saved_finalizer_full_decode_passed': True,
             'reviewed_overview_frame': 100,
             'reviewed_overview_frame_rgb_sha256': frame_hash,
             'missing_reviewed_frame_rejected': missing_frame_rejected,
             'full_decode_receipts': receipts,
             'stale_frame_count_receipt_rejected': stale,
             'swapped_camera_receipt_rejected': swapped,
             'physical_visibility_verified': False}
    path = HERE / 'exit-media-cpu-proof.json'
    path.write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps({'proof': str(path.relative_to(REPO)), 'proof_sha256': sha(path),
                      'frames_per_camera': FRAMES, 'all_source_decodes_passed': True}))


if __name__ == '__main__':
    main()
