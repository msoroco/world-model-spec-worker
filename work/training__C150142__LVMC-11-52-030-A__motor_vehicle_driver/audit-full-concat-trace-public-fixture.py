"""Recompute source hashes for public long camera, frame-map and trace materialization."""
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
OUTPUT = Path(os.environ['SCENARIO_PIPELINE_OUTPUT_ROOT']).resolve()
if not OUTPUT.is_relative_to(REPO / '.runtime-work'):
    raise RuntimeError('Pipeline output root must be under .runtime-work')
sys.path.insert(0, str(REPO / 'runtime'))
from scenario_pipeline.worker_exchange.common import digest, sha
from scenario_pipeline.worker_exchange.fixture_recipe import fixture_fingerprint, inspect
from scenario_pipeline.worker_exchange.media import check_four_view_sources

recipe = ROOT / 'current-full-concat-trace-recipe-smoke.json'
folder = REPO / '.runtime-work/c150142-public-long-fixture-trace-smoke'
spec = json.loads((ROOT / 'current-full-concat-diagnostic.json').read_text())
inspect(REPO, recipe)
fingerprints = fixture_fingerprint(folder, spec)
for name, expected in [('video_frames.jsonl', ROOT / 'current-compact-long-video-frames.jsonl'),
                       ('trace.jsonl', ROOT / 'current-compact-long-trace.jsonl')]:
    if fingerprints.get(name) != sha(expected) or sha(folder / name) != sha(expected):
        raise ValueError('Materialized long source differs: ' + name)
check_four_view_sources({name: folder / f'{name}.mkv' for name in
    ('overview', 'approach', 'reference_corner', 'driver_reference')})
mapping = [json.loads(line) for line in (folder / 'video_frames.jsonl').read_text().splitlines()]
count = 0
for count, (line, frame) in enumerate(zip((folder / 'trace.jsonl').open(), mapping), start=1):
    row = json.loads(line)
    if row['frame'] != frame['carla_frame'] or row['time_s'] != frame['time_s']:
        raise ValueError('Materialized long source join differs')
if count != len(mapping) or count != 36122:
    raise ValueError('Long source length differs')
proof = {'format': 'c150142-full-concat-trace-public-fixture-v1',
         'scope': 'public fixture materialization and exact trace/frame-map joins only',
         'recipe_sha256': sha(recipe), 'fixture_sha256': digest(fingerprints),
         'trace_sha256': sha(folder / 'trace.jsonl'),
         'frame_map_sha256': sha(folder / 'video_frames.jsonl'),
         'frames': count, 'four_camera_sources_checked': True,
         'official_case_compatibility_passed': False,
         'original_native_observed': False, 'readiness_claim': False}
dest = ROOT / 'current-full-concat-trace-public-fixture-proof.json'
dest.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': hashlib.sha256(dest.read_bytes()).hexdigest(),
                  'fixture_sha256': proof['fixture_sha256']}, sort_keys=True))
