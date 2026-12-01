"""Resume a presealed diagnostic core probe after its selected finalizer ran."""

import argparse
import hashlib
import json
import os
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CASE = HERE.name + '__tour_bus_above'
MANIFEST = HERE / 'current-long-public-fallback3-draft-manifest.json'


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def run(scratch, validator):
    from scenario_pipeline.worker_exchange.common import read
    from scenario_pipeline.worker_exchange.media import audit
    from scenario_pipeline.worker_exchange.native_output import validate_result
    from scenario_pipeline.worker_exchange.runtime_cli import materialize, process, render
    from scenario_pipeline.batch_pipeline.carla import validate_attempt

    scratch = scratch.resolve()
    if REPO / '.runtime-work' not in scratch.parents:
        raise ValueError('Scratch output must be under .runtime-work')
    fixture, output = scratch / 'fixture', scratch / 'compatibility'
    if not (output / 'analysis-report.json').is_file() or not (output / 'result.json').is_file():
        raise ValueError('Selected finalizer did not finish')
    if (output / 'converted').exists():
        raise ValueError('Use the unconverted selected output')
    # The pinned core verified every acquired source and capture digest after
    # analysis, immediately before the import that stopped the first process.
    for name in ('capture/evidence.jsonl', 'capture/native/frames.jsonl',
                 'trace.jsonl', 'video_frames.jsonl'):
        if sha(fixture / name) != sha(output / name):
            raise ValueError('Original fixture source changed: ' + name)
    proposal = materialize(MANIFEST, CASE, scratch / 'resume-proposal-v3', 'fallback3')
    config = read(output / 'config.json')
    case = next(c for c in read(MANIFEST.parent / 'proposals/cases.json')['cases']
                if c['case_id'] == CASE)
    request = {'case': case, 'cell': {'cell_id': config['cell_id']},
               'actor': config['actor']}
    result = validate_result(read(output / 'result.json'))
    count = sum(1 for _ in (output / result['trace_reference']).open())
    mapping_sha = sha(output / result['video_frame_map_reference'])
    audits = {ref: audit(output / ref, count, mapping_sha256=mapping_sha,
                         receipt=output / ('source-%d.json' % i))
              for i, ref in enumerate(result['video_references'])}
    validate_attempt(output, request, proposal, {'recorded_exit_code': 0}, {},
                     source_audits=audits)
    process(output, output / 'converted', REPO / 'runtime/library',
            validator.resolve(), diagnostic_fixture=True)
    video = render(output, output / 'converted', case)
    final = audit(video['video'], count, receipt=output / 'final-decode.json')
    return {'format': 'c150142-presealed-public-core-resume-v1',
            'status': 'passed', 'case_id': CASE, 'candidate_id': 'fallback3',
            'source_kind': 'synthetic_native_sample', 'frames': count,
            'source_evidence_sha256': sha(fixture / 'capture/evidence.jsonl'),
            'frame_index_sha256': sha(fixture / 'capture/native/frames.jsonl'),
            'analysis_report_sha256': sha(output / 'analysis-report.json'),
            'converted_report_sha256': sha(output / 'converted/adapter_report.json'),
            'final_video_sha256': sha(video['video']),
            'final_decode': final,
            'official_public_compatibility_passed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--validator', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    if not os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '').startswith(str(REPO / '.runtime-work')):
        raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work first')
    if args.proof.parent.resolve() != HERE:
        raise ValueError('Proof must be under this assignment folder')
    result = run(args.scratch, args.validator)
    args.proof.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'frames': result['frames']}))


if __name__ == '__main__':
    main()
