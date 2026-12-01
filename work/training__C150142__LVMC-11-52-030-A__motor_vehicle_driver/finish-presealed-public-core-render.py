"""Finish the selected long synthetic render audit from a pinned presealed core.

This is a diagnostic continuation, not an official public compatibility receipt.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CASE = HERE.name + '__tour_bus_above'


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    if REPO / '.runtime-work' not in scratch.parents:
        raise ValueError('Scratch must be under .runtime-work')
    if args.proof.resolve().parent != HERE:
        raise ValueError('Proof must stay in this assignment')
    if not os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '').startswith(str(REPO / '.runtime-work')):
        raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work')

    from scenario_pipeline.worker_exchange.media import audit
    from scenario_pipeline.worker_exchange.common import read

    fixture = scratch / 'fixture'
    output = scratch / 'compatibility'
    expected = read(HERE / 'current-presealed-public-core-converter-boundary.json')
    if expected['case_id'] != CASE or expected['frames'] != 36122:
        raise ValueError('Selected source boundary changed')
    if not expected['acquired_source_and_capture_seal_passed'] or not expected['pinned_full_core_decoder']['passed']:
        raise ValueError('Pinned source and Core gates have not passed')
    for name in ('capture/evidence.jsonl', 'capture/native/frames.jsonl',
                 'trace.jsonl', 'video_frames.jsonl'):
        if sha(fixture / name) != sha(output / name):
            raise ValueError('Acquired source differs: ' + name)
    for name, details in expected['converter_outputs'].items():
        if sha(output / 'converted' / name) != details['sha256']:
            raise ValueError('Converted source differs: ' + name)
    result = read(output / 'result.json')
    if result['case_id'] != CASE:
        raise ValueError('Analysis selects another case')
    frames = sum(1 for _ in (output / result['trace_reference']).open())
    if frames != 36122:
        raise ValueError('Trace frame count changed')
    video = output / 'event_review.webm'
    if not video.is_file() or video.stat().st_size == 0:
        raise ValueError('Review render is missing')
    first_decode_error = None
    try:
        final = audit(video, frames, receipt=output / 'final-decode-continuation.json')
    except ValueError as exc:
        first_decode_error = str(exc)
        from scenario_pipeline.worker_exchange.runtime_cli import render
        case = next(c for c in read(HERE / 'proposals/cases.json')['cases']
                    if c['case_id'] == CASE)
        render(output, output / 'converted', case)
        final = audit(video, frames, receipt=output / 'final-decode-continuation.json')

    negative = None
    with tempfile.TemporaryDirectory(dir=REPO / '.runtime-work', prefix='c150142-render-negative-') as tmp:
        corrupt = Path(tmp) / 'truncated.webm'
        with video.open('rb') as src, corrupt.open('wb') as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.truncate(min(video.stat().st_size // 2, 1024 * 1024))
        try:
            audit(corrupt, frames)
        except Exception as exc:
            negative = str(exc)
    if not negative:
        raise ValueError('Truncated review video was accepted')
    proof = {
        'format': 'c150142-presealed-public-render-continuation-v1',
        'case_id': CASE,
        'candidate_id': 'fallback3',
        'source_kind': 'synthetic_native_sample',
        'frames': frames,
        'source_boundary_sha256': sha(HERE / 'current-presealed-public-core-converter-boundary.json'),
        'analysis_report_sha256': sha(output / 'analysis-report.json'),
        'render_sha256': sha(video),
        'final_decode': final,
        'initial_incomplete_render_error': first_decode_error,
        'negative_truncated_render_rejected': True,
        'negative_error': negative,
        'official_public_compatibility_passed': False,
        'original_native_observed': False,
    }
    args.proof.write_text(json.dumps(proof, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'frames': frames, 'render_sha256': proof['render_sha256'],
                      'negative_rejected': True}, sort_keys=True))


if __name__ == '__main__':
    main()
