"""Prove bounded diagnostic segments form four pinned-accepted camera sources."""
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
SCRATCH = REPO / '.runtime-work/c150142-concat-generator-probe'
DEST = ROOT / 'current-concat-fixture-camera-proof.json'
OUTPUT_ROOT = Path(os.environ['SCENARIO_PIPELINE_OUTPUT_ROOT']).resolve()
if not OUTPUT_ROOT.is_relative_to(REPO / '.runtime-work'):
    raise RuntimeError('Pipeline output root must be under .runtime-work')
sys.path.insert(0, str(REPO / 'runtime'))
from scenario_pipeline.worker_exchange.fixture_generator import generate, inspect
from scenario_pipeline.worker_exchange.media import audit, check_four_view_sources, compose_four_views

if SCRATCH.exists():
    shutil.rmtree(SCRATCH)
SCRATCH.mkdir(parents=True)
profile = {'overview': (1920, 1080), 'approach': (1280, 720),
           'reference_corner': (1280, 720), 'driver_reference': (1280, 720)}
files, videos, sources = {}, [], {}
for name, (width, height) in profile.items():
    segment_paths = [f'segments/{name}-{i}.mkv' for i in range(2)]
    files[f'{name}.mkv'] = 'ffconcat version 1.0\n' + ''.join(f"file '{path}'\n" for path in segment_paths)
    for path in segment_paths:
        videos.append({'path': path, 'frames': 10, 'width': width, 'height': height,
                       'fps': 20, 'color': 'black'})
    sources[name] = SCRATCH / f'{name}.mkv'
spec = {'files': files, 'graphs': [], 'videos': videos}
inspect(spec)
generate(spec, SCRATCH)
check_four_view_sources(sources)
audits = {name: audit(path, 20) for name, path in sources.items()}
frame_map = SCRATCH / 'video_frames.jsonl'
frame_map.write_text(''.join(json.dumps({'video_frame': i, 'carla_frame': i,
    'time_s': round(i / 20, 2)}, separators=(',', ':')) + '\n' for i in range(20)), encoding='utf-8')
composed = SCRATCH / 'raw.mkv'
composition = compose_four_views(sources, frame_map, composed)
composed_audit = audit(composed, 20)
proof = {'format': 'c150142-concat-fixture-camera-proof-v1', 'passed': True,
         'scope': '20-frame synthetic diagnostic source transport through pinned generator, full media audits and composition',
         'segments_per_camera': 2, 'segment_frames': 10, 'composed_source_frames': 20,
         'camera_count': 4, 'camera_sources': {name: {'dimensions': audits[name]['dimensions'],
             'decoded_frames': audits[name]['frames'], 'playlist_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
             'rgb_sequence_sha256': audits[name]['rgb_sequence_sha256']} for name, path in sources.items()},
         'composed_primary': {'frames': composed_audit['frames'], 'dimensions': composed_audit['dimensions'],
             'rgb_sequence_sha256': composed_audit['rgb_sequence_sha256'],
             'source_mapping_sha256': composition['frame_map_sha256']},
         'full_length_36122_tested': False, 'official_fixture_recipe_compatibility_passed': False,
         'original_native_observed': False, 'physical_acceptance_claimed': False,
         'legal_acceptance_claimed': False}
DEST.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof': str(DEST), 'proof_sha256': hashlib.sha256(DEST.read_bytes()).hexdigest(),
                  'sources_passed': len(audits)}, sort_keys=True))
