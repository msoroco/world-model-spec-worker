"""Construct four full-length cameras from bounded generated segments and text playlists."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
SCRATCH = REPO / '.runtime-work/c150142-full-concat-fixture'
SPEC_PATH = ROOT / 'current-full-concat-diagnostic.json'
PROOF_PATH = ROOT / 'current-full-concat-camera-proof.json'
OUTPUT_ROOT = Path(os.environ['SCENARIO_PIPELINE_OUTPUT_ROOT']).resolve()
if not OUTPUT_ROOT.is_relative_to(REPO / '.runtime-work'):
    raise RuntimeError('Pipeline output root must be under .runtime-work')
sys.path.insert(0, str(REPO / 'runtime'))
from scenario_pipeline.worker_exchange.fixture_generator import generate, inspect
from scenario_pipeline.worker_exchange.media import audit, check_four_view_sources

profile = {'overview': (1920, 1080), 'approach': (1280, 720),
           'reference_corner': (1280, 720), 'driver_reference': (1280, 720)}
files, videos, sources = {}, [], {}
for name, (width, height) in profile.items():
    base, tail = f'segments/{name}-base.mkv', f'segments/{name}-tail.mkv'
    files[f'{name}.mkv'] = 'ffconcat version 1.0\n' + (f"file '{base}'\n" * 18) + f"file '{tail}'\n"
    for path, count in ((base, 2000), (tail, 122)):
        videos.append({'path': path, 'frames': count, 'width': width, 'height': height,
                       'fps': 20, 'color': 'black'})
    sources[name] = SCRATCH / f'{name}.mkv'
spec = {'files': files, 'graphs': [], 'videos': videos}
inspect(spec)
SPEC_PATH.write_text(json.dumps(spec, indent=2, sort_keys=True) + '\n', encoding='utf-8')
if SPEC_PATH.stat().st_size > 2 * 1024 * 1024:
    raise RuntimeError('Full source specification exceeds return cap')
if SCRATCH.exists():
    raise RuntimeError('Use a fresh scratch fixture directory')
SCRATCH.mkdir(parents=True)
generate(spec, SCRATCH)
check_four_view_sources(sources)
source_proofs = {}
for name, path in sources.items():
    probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
        '-count_frames', '-show_entries', 'stream=nb_read_frames,width,height,r_frame_rate', '-of', 'json', str(path)], text=True))['streams'][0]
    if int(probe['nb_read_frames']) != 36122 or probe['r_frame_rate'] != '20/1':
        raise RuntimeError(f'Full concat source frame count or rate differs: {name}')
    source_proofs[name] = {'decoded_frames_ffprobe': int(probe['nb_read_frames']),
                           'dimensions': [probe['width'], probe['height']],
                           'playlist_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
# Decode one complete source with the pinned auditor; ffprobe counts every frame in all four.
full_audit = audit(sources['overview'], 36122)
proof = {'format': 'c150142-full-concat-fixture-camera-proof-v1', 'passed': True,
         'scope': 'synthetic 36,122-frame camera transport through pinned bounded generator and FFconcat',
         'frames': 36122, 'camera_count': 4, 'base_segment_frames': 2000, 'base_repeats': 18,
         'tail_segment_frames': 122, 'generator_spec_sha256': hashlib.sha256(SPEC_PATH.read_bytes()).hexdigest(),
         'sources': source_proofs, 'overview_full_media_audit': {
             'frames': full_audit['frames'], 'dimensions': full_audit['dimensions'],
             'rgb_sequence_sha256': full_audit['rgb_sequence_sha256']},
         'official_fixture_recipe_compatibility_passed': False, 'original_native_observed': False,
         'physical_acceptance_claimed': False, 'legal_acceptance_claimed': False}
PROOF_PATH.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof_sha256': hashlib.sha256(PROOF_PATH.read_bytes()).hexdigest(),
                  'spec_sha256': proof['generator_spec_sha256'], 'frames': 36122}, sort_keys=True))
