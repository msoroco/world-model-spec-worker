"""Run an unselected saved-only long finalizer with the compact source map."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
SOURCE = REPO / '.runtime-work/c150142-1201-tour-bus-above-fallback3-direct/positive'
SCRATCH = REPO / '.runtime-work/c150142-compact-map-fallback3-finalizer-v3'
DRAFT = ROOT / 'current-compact-map-tour-bus-above-fallback3-construction.json'
PROOF = ROOT / 'current-compact-map-fallback3-finalizer-proof.json'
OUTPUT = Path(os.environ['SCENARIO_PIPELINE_OUTPUT_ROOT']).resolve()
if not OUTPUT.is_relative_to(REPO / '.runtime-work'):
    raise RuntimeError('Pipeline output root must be under .runtime-work')
if SCRATCH.exists():
    raise RuntimeError('Use a fresh scratch directory')
SCRATCH.mkdir(parents=True)
needed = ('construction.json', 'config.json', 'assignment-source.json',
    'statutory-context.json', 'red-curb-road.xodr', 'native-map-readback.json',
    'native-raw-actors.jsonl', 'native-passenger-actors.jsonl', 'trace.jsonl',
    'overview.mkv', 'approach.mkv', 'reference_corner.mkv', 'driver_reference.mkv')
for name in needed:
    shutil.copy2(SOURCE / name, SCRATCH / name)
(SCRATCH / 'capture').mkdir()
shutil.copy2(SOURCE / 'capture/evidence.jsonl', SCRATCH / 'capture/evidence.jsonl')
shutil.copy2(ROOT / 'current-compact-long-video-frames.jsonl', SCRATCH / 'video_frames.jsonl')
draft = json.loads(DRAFT.read_text())
for item in draft['files']:
    if item['path'].endswith('.py') and not item['path'].startswith('tests/') and item['path'] != 'runner.py':
        path = SCRATCH / item['path']
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(item['content'], encoding='utf-8')
env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(REPO / 'runtime'),
    str(REPO / 'runtime/scenario_pipeline'))), PYTHONDONTWRITEBYTECODE='1')
command = [sys.executable, str(SCRATCH / 'finalize_selected.py'), '--attempt', str(SCRATCH),
           '--output', str(SCRATCH / 'analysis-report.json')]
run = subprocess.run(command, cwd=SCRATCH, env=env, capture_output=True, text=True, timeout=300)
if run.returncode:
    raise RuntimeError('Compact-map draft finalizer failed: ' + run.stdout[-1000:] + run.stderr[-2000:])
actual = json.loads((SCRATCH / 'analysis-report.json').read_text())
prior = json.loads((SOURCE / 'analysis-report.json').read_text())
old_measurements = json.loads(json.dumps(prior['measurements']))
new_measurements = json.loads(json.dumps(actual['measurements']))
for measurement in (old_measurements, new_measurements):
    for item in measurement.values():
        item.get('sources', {}).pop('video_frames.jsonl', None)
if new_measurements != old_measurements:
    raise RuntimeError('Compact map changed saved-only selected measurement values or other source hashes')
result = json.loads((SCRATCH / 'result.json').read_text())
if result['video_frame_map_reference'] != 'video_frames.jsonl' or result.get('accepted') is not False:
    raise RuntimeError('Draft result source or acceptance differs')
sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
proof = {'format': 'c150142-compact-map-fallback3-finalizer-proof-v1', 'passed': True,
    'scope': 'unselected synthetic direct saved-only finalizer; no public case compatibility',
    'case_id': actual['case_id'], 'candidate_id': actual['candidate_id'],
    'frames': 36122, 'draft_construction_sha256': sha(DRAFT),
    'compact_map_sha256': sha(SCRATCH / 'video_frames.jsonl'),
    'source_analysis_sha256': sha(SOURCE / 'analysis-report.json'),
    'draft_analysis_sha256': sha(SCRATCH / 'analysis-report.json'),
    'measurement_values_and_other_source_hashes_identical': True,
    'official_case_compatibility_passed': False, 'original_native_observed': False,
    'physical_acceptance_claimed': False, 'legal_acceptance_claimed': False}
PROOF.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': sha(PROOF), 'measurement_values_equal': True}, sort_keys=True))
