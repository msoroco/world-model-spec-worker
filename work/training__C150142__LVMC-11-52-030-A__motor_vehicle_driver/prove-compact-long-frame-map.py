"""Compare compact synthetic frame mapping with one retained long source and trace."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
MAP = ROOT / 'current-compact-long-video-frames.jsonl'
SOURCE = REPO / '.runtime-work/c150142-1201-tour-bus-above-fallback3-direct/fixture/video_frames.jsonl'
TRACE = REPO / '.runtime-work/c150142-1201-tour-bus-above-fallback3-direct/fixture/trace.jsonl'
DEST = ROOT / 'current-compact-long-frame-map-proof.json'
LIMIT = 2 * 1024 * 1024

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

count = 0
with MAP.open(encoding='utf-8') as compact, SOURCE.open(encoding='utf-8') as original, TRACE.open(encoding='utf-8') as trace:
    while True:
        lines = [stream.readline() for stream in (compact, original, trace)]
        if not any(lines):
            break
        if not all(lines):
            raise ValueError(f'Frame count differs at {count}')
        row, source, point = (json.loads(line) for line in lines)
        if set(row) != {'video_frame', 'carla_frame', 'time_s'}:
            raise ValueError(f'Frame map field set differs at {count}')
        if row['video_frame'] != count or row['carla_frame'] != source['carla_frame'] or row['video_frame'] != source['video_frame']:
            raise ValueError(f'Frame identity differs at {count}')
        if row['carla_frame'] != point['frame'] or abs(row['time_s'] - point['time_s']) > 1e-6 or row['time_s'] != source['time_s']:
            raise ValueError(f'Frame timestamp differs at {count}')
        count += 1
assert count == 36122
assert MAP.stat().st_size <= LIMIT
proof = {
    'format': 'c150142-compact-long-frame-map-proof-v1',
    'passed': True,
    'scope': 'synthetic selected tour_bus_above/fallback3 frame identity and timestamp join',
    'frames': count,
    'map_bytes': MAP.stat().st_size,
    'map_sha256': sha(MAP),
    'source_frame_map_sha256': sha(SOURCE),
    'source_trace_sha256': sha(TRACE),
    'fields': ['video_frame', 'carla_frame', 'time_s'],
    'official_fixture_recipe_compatibility_passed': False,
    'original_native_observed': False,
    'physical_acceptance_claimed': False,
    'legal_acceptance_claimed': False,
}
DEST.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof': str(DEST), 'proof_sha256': sha(DEST), 'frames': count, 'bytes': MAP.stat().st_size}, sort_keys=True))
