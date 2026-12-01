"""Check that the compact-map draft still rejects a missing passenger source."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
SOURCE = REPO / '.runtime-work/c150142-compact-map-fallback3-finalizer-v3'
NEGATIVE = REPO / '.runtime-work/c150142-compact-map-fallback3-negative'
OUTPUT = Path(os.environ['SCENARIO_PIPELINE_OUTPUT_ROOT']).resolve()
if not OUTPUT.is_relative_to(REPO / '.runtime-work'):
    raise RuntimeError('Pipeline output root must be under .runtime-work')
if NEGATIVE.exists():
    raise RuntimeError('Use a fresh negative scratch directory')
NEGATIVE.mkdir(parents=True)
for name in ('construction.json', 'config.json', 'assignment-source.json', 'statutory-context.json',
             'red-curb-road.xodr', 'native-map-readback.json', 'native-raw-actors.jsonl',
             'video_frames.jsonl', 'trace.jsonl', 'overview.mkv', 'approach.mkv',
             'reference_corner.mkv', 'driver_reference.mkv', 'finalize_selected.py',
             'measure_red_curb.py', 'measure_exceptions.py', 'exception_road.py',
             'exception_duration.py', 'passenger_activity.py'):
    (NEGATIVE / name).symlink_to(SOURCE / name)
(NEGATIVE / 'capture').mkdir()
(NEGATIVE / 'capture/evidence.jsonl').symlink_to(SOURCE / 'capture/evidence.jsonl')
env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(REPO / 'runtime'),
    str(REPO / 'runtime/scenario_pipeline'))), PYTHONDONTWRITEBYTECODE='1')
run = subprocess.run([sys.executable, str(NEGATIVE / 'finalize_selected.py'), '--attempt', str(NEGATIVE),
    '--output', str(NEGATIVE / 'analysis-report.json')], cwd=NEGATIVE, env=env,
    capture_output=True, text=True, timeout=30)
needle = 'Missing required source: native-passenger-actors.jsonl'
if run.returncode == 0 or needle not in run.stderr or (NEGATIVE / 'result.json').exists():
    raise RuntimeError('Missing passenger source was not rejected')
proof = {'format': 'c150142-compact-map-fallback3-negative-v1', 'passed': True,
    'scope': 'unselected synthetic direct finalizer missing-source check',
    'removed': 'native-passenger-actors.jsonl', 'error_contains': needle,
    'draft_positive_proof_sha256': hashlib.sha256((ROOT / 'current-compact-map-fallback3-finalizer-proof.json').read_bytes()).hexdigest(),
    'official_case_compatibility_passed': False, 'original_native_observed': False}
path = ROOT / 'current-compact-map-fallback3-negative-proof.json'
path.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'negative_rejected': True}, sort_keys=True))
