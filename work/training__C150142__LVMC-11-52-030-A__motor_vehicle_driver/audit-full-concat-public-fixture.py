"""Recompute the pinned public fixture fingerprint for the long camera recipe smoke test."""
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

recipe = ROOT / 'current-full-concat-recipe-smoke.json'
folder = REPO / '.runtime-work/c150142-public-long-fixture-smoke'
spec = json.loads((ROOT / 'current-full-concat-diagnostic.json').read_text())
inspect(REPO, recipe)
source_fingerprints = fixture_fingerprint(folder, spec)
fixture_sha = digest(source_fingerprints)
if fixture_sha != 'b182028c428e5709e427577e1cddc5c401a1d6451d982b78caf024c2566e3dfb':
    raise ValueError('Public materialized fixture fingerprint differs')
check_four_view_sources({name: folder / f'{name}.mkv' for name in
    ('overview', 'approach', 'reference_corner', 'driver_reference')})
map_path = folder / 'video_frames.jsonl'
if map_path.stat().st_size != 2068717 or sha(map_path) != '11aa505bde38e4118f8681cd99cd557829f14f8661a01a594dbd7d05d13bffdc':
    raise ValueError('Materialized long frame map differs')
proof = {'format': 'c150142-full-concat-public-fixture-smoke-v1', 'passed': True,
         'scope': 'public fixture materialization and generated segment audits, not case compatibility',
         'recipe_sha256': sha(recipe), 'generator_spec_sha256': sha(ROOT / 'current-full-concat-diagnostic.json'),
         'fixture_sha256': fixture_sha, 'fixture_manifest': source_fingerprints,
         'full_length_source_ffprobe_and_overview_decode_proof_sha256': sha(ROOT / 'current-full-concat-camera-proof.json'),
         'twenty_frame_four_view_composition_proof_sha256': sha(ROOT / 'current-concat-fixture-camera-proof.json'),
         'official_case_compatibility_passed': False, 'original_native_observed': False,
         'physical_acceptance_claimed': False, 'legal_acceptance_claimed': False}
path = ROOT / 'current-full-concat-public-fixture-proof.json'
path.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                  'fixture_sha256': fixture_sha}, sort_keys=True))
