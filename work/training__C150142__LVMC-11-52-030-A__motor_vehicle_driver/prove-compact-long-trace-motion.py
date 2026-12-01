"""Compare pinned physical motion assessment on the full and compact synthetic trace."""
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
SCRATCH = REPO / '.runtime-work/c150142-compact-trace-assess'
SOURCE = REPO / '.runtime-work/c150142-1201-tour-bus-above-fallback3-current'
TRACE = ROOT / 'current-compact-long-trace.jsonl'
DEST = ROOT / 'current-compact-long-trace-motion-proof.json'

os.environ['SCENARIO_PIPELINE_OUTPUT_ROOT'] = str(REPO / '.runtime-work/c150142-compact-trace-output')
os.environ['TMPDIR'] = str(REPO / '.runtime-work/c150142-compact-trace-tmp')
os.environ['MPLCONFIGDIR'] = str(REPO / '.runtime-work/c150142-compact-trace-mpl')
for name in ('SCENARIO_PIPELINE_OUTPUT_ROOT', 'TMPDIR', 'MPLCONFIGDIR'):
    Path(os.environ[name]).mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(REPO / 'runtime/scenario_pipeline'))
from worker_exchange.native_output import assess_physical

SCRATCH.mkdir(parents=True, exist_ok=True)
for name, target in [('config.json', SOURCE / 'config.json'),
                     ('video_frames.jsonl', SOURCE / 'video_frames.jsonl'),
                     ('trace.jsonl', TRACE)]:
    link = SCRATCH / name
    if link.exists() or link.is_symlink():
        if link.resolve() != target.resolve():
            raise RuntimeError('Unexpected scratch source: ' + name)
    else:
        link.symlink_to(target)
config = json.loads((SOURCE / 'config.json').read_text(encoding='utf-8'))
full = assess_physical(SOURCE, config)
compact = assess_physical(SCRATCH, config)
statuses = {}
for key in ('setup', 'target', 'maneuver'):
    a = full['physical_checks'][key]['status']
    b = compact['physical_checks'][key]['status']
    if a != b:
        raise RuntimeError('Pinned physical status changed: ' + key)
    statuses[key] = b
original = full['realized_observables']['original_motion']
short = compact['realized_observables']['original_motion']
for key in ('frames', 'times_s', 'body_centers_xy_m'):
    if original[key] != short[key]:
        raise RuntimeError('Pinned motion observations changed: ' + key)
proof = {'format': 'c150142-compact-trace-motion-proof-v1',
         'frames': len(short['frames']), 'statuses': statuses,
         'motion_observations_equal': True,
         'full_trace_sha256': hashlib.sha256((SOURCE / 'trace.jsonl').read_bytes()).hexdigest(),
         'compact_trace_sha256': hashlib.sha256(TRACE.read_bytes()).hexdigest(),
         'original_native_observed': False, 'readiness_claim': False}
DEST.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': hashlib.sha256(DEST.read_bytes()).hexdigest(),
                  'frames': proof['frames'], 'statuses': statuses}, sort_keys=True))
