"""Run the selected saved finalizer on the reconstructed synthetic source.

This direct CPU check is distinct from pinned public recipe compatibility.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MANIFEST = HERE / 'execution-manifest.json'
CASE = 'training__C150142__LVMC-11-52-030-A__motor_vehicle_driver__tour_bus_above'
CANDIDATE = 'fallback3'
SOURCES = ('overview.mkv', 'approach.mkv', 'reference_corner.mkv',
           'driver_reference.mkv', 'native-raw-actors.jsonl',
           'native-passenger-actors.jsonl', 'trace.jsonl', 'capture/evidence.jsonl')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def materialize(attempt):
    command = [sys.executable, str(REPO / 'runtime.py'), 'materialize',
               '--manifest', str(MANIFEST), '--case', CASE,
               '--candidate', CANDIDATE, '--output', str(attempt)]
    subprocess.run(command, check=True, capture_output=True, text=True)


def sources(attempt, staged, full_map, missing=None):
    for name in SOURCES:
        if name == missing:
            continue
        target = attempt / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staged / name, target)
    for name in ('statutory-context.json', 'native-map-readback.json'):
        shutil.copyfile(HERE / 'current-staged-long-static-source' / name, attempt / name)
    shutil.copyfile(full_map, attempt / 'video_frames.jsonl')


def analyze(attempt):
    env = dict(os.environ)
    output_root = Path(env.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve()
    if REPO / '.runtime-work' not in output_root.parents:
        raise ValueError('Set runtime output under .runtime-work')
    env['PYTHONPATH'] = os.pathsep.join((str(REPO / 'runtime/scenario_pipeline'),
                                        env.get('PYTHONPATH', '')))
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    command = [sys.executable, str(attempt / 'finalize_selected.py'),
               '--attempt', str(attempt), '--output', str(attempt / 'analysis-report.json')]
    return subprocess.run(command, cwd=attempt, env=env, capture_output=True, text=True)


def prove(staged, full_map, output):
    staged, full_map, output = staged.resolve(), full_map.resolve(), output.resolve()
    if REPO / '.runtime-work' not in output.parents or output.exists():
        raise ValueError('Use fresh proof output under .runtime-work')
    output.mkdir(parents=True)
    positive = output / 'positive'
    materialize(positive)
    sources(positive, staged, full_map)
    pass_run = analyze(positive)
    if pass_run.returncode or not (positive / 'analysis-report.json').is_file():
        raise ValueError('Selected saved positive failed: ' + pass_run.stderr[-1000:])
    report = json.loads((positive / 'analysis-report.json').read_text())
    if report.get('case_id') != CASE:
        raise ValueError('Selected saved report case differs')
    negative = output / 'negative'
    materialize(negative)
    sources(negative, staged, full_map, missing='native-passenger-actors.jsonl')
    fail_run = analyze(negative)
    if fail_run.returncode == 0 or 'Missing required source: native-passenger-actors.jsonl' not in fail_run.stderr:
        raise ValueError('Missing passenger source was accepted')
    return {'format': 'c150142-staged-long-saved-finalizer-v1',
            'passed': True, 'case_id': CASE, 'candidate_id': CANDIDATE,
            'source_kind': 'synthetic_native_sample', 'frames': 36122,
            'manifest_sha256': sha(MANIFEST),
            'full_frame_map_sha256': sha(full_map),
            'staged_source_sha256': {name: sha(staged / name) for name in SOURCES},
            'static_source_sha256': {name: sha(HERE / 'current-staged-long-static-source' / name)
                                     for name in ('statutory-context.json', 'native-map-readback.json')},
            'analysis_report_sha256': sha(positive / 'analysis-report.json'),
            'negative_removed': 'native-passenger-actors.jsonl',
            'negative_rejected': True, 'script_sha256': sha(Path(__file__)),
            'official_public_compatibility_passed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--staged', type=Path, required=True)
    parser.add_argument('--full-map', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prove(args.staged, args.full_map, args.output), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
