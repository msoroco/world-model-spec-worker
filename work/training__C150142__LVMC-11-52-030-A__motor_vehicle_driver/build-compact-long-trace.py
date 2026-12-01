"""Make a returnable synthetic trace with exact frame, time and horizontal position."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
SOURCE = REPO / '.runtime-work/c150142-1201-tour-bus-above-fallback3-direct/fixture/trace.jsonl'
FRAME_MAP = ROOT / 'current-compact-long-video-frames.jsonl'
DEST = ROOT / 'current-compact-long-trace.jsonl'
PROOF = ROOT / 'current-compact-long-trace-proof.json'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

frames = [json.loads(line) for line in FRAME_MAP.read_text(encoding='utf-8').splitlines()]
count = 0
z_values = set()
with SOURCE.open(encoding='utf-8') as original, DEST.open('w', encoding='utf-8') as out:
    for count, (line, mapped) in enumerate(zip(original, frames), start=1):
        row = json.loads(line)
        if row['frame'] != mapped['carla_frame'] or row['time_s'] != mapped['time_s']:
            raise RuntimeError('Original trace/frame-map join differs')
        position = row['position_m']
        if len(position) != 3 or any(type(v) not in (float, int) for v in position):
            raise RuntimeError('Unexpected position source')
        z_values.add(position[2])
        compact = {'frame': row['frame'], 'time_s': row['time_s'], 'position_m': position[:2]}
        out.write(json.dumps(compact, separators=(',', ':'), allow_nan=False) + '\n')
    if original.readline():
        raise RuntimeError('Original trace has extra rows')
if count != len(frames) or z_values != {0}:
    raise RuntimeError('Frame count or omitted constant z coordinate differs')
if DEST.stat().st_size > 2 * 1024 * 1024:
    raise RuntimeError('Compact trace exceeds return cap')
proof = {'format': 'c150142-compact-synthetic-trace-proof-v1',
         'source_sha256': digest(SOURCE), 'frame_map_sha256': digest(FRAME_MAP),
         'compact_sha256': digest(DEST), 'frames': count,
         'omitted_z_values': sorted(z_values), 'bytes': DEST.stat().st_size,
         'original_native_observed': False, 'readiness_claim': False}
PROOF.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': digest(PROOF), 'compact_sha256': digest(DEST), 'bytes': DEST.stat().st_size}, sort_keys=True))
