"""Create source-aligned textual CPU diagnostics for two stop variants."""

import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
from prove_variant_native_bridge import variant
from source_bridge import convert


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / '.runtime-work/c111071-owner'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_lines(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(row, allow_nan=False) + '\n' for row in rows))


def build(suffix, branch):
    target = HERE / 'conditional-stop' / suffix
    files = target / 'fixture'
    files.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='c111071-fixture-source-', dir=SCRATCH) as tmp:
        attempt, review_path, _ = variant(Path(tmp) / branch, branch)
        convert(attempt, review_path)
        for name in ('native_samples.jsonl', 'road_geometry.json', 'video_frames.jsonl'):
            shutil.copyfile(attempt / name, files / name)
        # The public Native validator joins the saved trace to its canonical
        # CARLA frame field. The source bridge retains native_frame separately.
        mapped = [json.loads(line) for line in (files / 'video_frames.jsonl').read_text().splitlines()]
        for row in mapped:
            row['carla_frame'] = row['native_frame']
        write_lines(files / 'video_frames.jsonl', mapped)
        geometry_path = files / 'road_geometry.json'
        geometry = json.loads(geometry_path.read_text())
        geometry['original_source_sha256']['video_frames.jsonl'] = sha(files / 'video_frames.jsonl')
        geometry_path.write_text(json.dumps(geometry, indent=2) + '\n')
        shutil.copyfile(attempt / 'road.xodr', files / 'road.xodr')
        raw = [json.loads(line) for line in (attempt / 'native_raw_readback.jsonl').read_text().splitlines()]
        frames = [json.loads(line) for line in (attempt / 'video_frames.jsonl').read_text().splitlines()]
        native = [json.loads(line) for line in (attempt / 'native_samples.jsonl').read_text().splitlines()]
    trace = []
    evidence = []
    native_frames = []
    for row, frame, sample in zip(raw, frames, native):
        body = row['body_vertices_m']
        center = [sum(vertex[axis] for vertex in body) / len(body) for axis in range(3)]
        speed = row['speed_mps']
        trace.append({'frame': row['native_frame'], 'time_s': row['time_s'],
                      'position': dict(zip(('x', 'y', 'z'), center)), 'heading_deg': 90.0,
                      'speed_mps': speed, 'position_m': center,
                      'speed_mph': speed * 2.2369362920544025,
                      'velocity_mps': [0.0, speed, 0.0],
                      'control': {'throttle': 0, 'brake': 0, 'hand_brake': False}})
        evidence.append({'original_frame': row['native_frame'],
                         'recording_time_s': row['time_s'],
                         'replay_frame': row['native_frame'],
                         'replay_simulation_time_s': row['time_s'],
                         'actor_id': 107,
                         'ego': {'body_vertices_m': body, 'position_m': center,
                                 'heading_deg': 90.0, 'speed_mps': speed,
                                 'speed_provenance': 'synthetic_native_sample'},
                         'world': {'weather': {}, 'road_projection': {
                             'road_id': row['road_id'], 'section_id': 0,
                             'lane_id': -1, 's_m': max(0.0, center[1] + 240.0)}}})
        native_frames.append({'frame': row['native_frame'],
                              'simulation_time': row['time_s'], 'time_s': row['time_s'],
                              'adapter_graph': f"graphs/base/{row['native_frame']:08d}.adapter.json",
                              'synthetic_diagnostic': True})
    write_lines(files / 'trace.jsonl', trace)
    write_lines(files / 'capture/evidence.jsonl', evidence)
    write_lines(files / 'capture/native/frames.jsonl', native_frames)
    shutil.copyfile(HERE / 'current-v2-probe-1-fixture/capture/recorder_info.txt',
                    files / 'capture/recorder_info.txt')
    manifest = {'extraction_confirmed': True, 'frames': 600,
                'synthetic_diagnostic': True,
                'sources': {'road.xodr': sha(files / 'road.xodr'),
                            'trace.jsonl': sha(files / 'trace.jsonl')}}
    (files / 'capture/manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    spec = json.loads((HERE / 'current-v2-probe-1-fixture-spec.json').read_text())
    for graph, row in zip(spec['graphs'], raw):
        body = row['body_vertices_m']
        center = [sum(vertex[axis] for vertex in body) / len(body) for axis in range(3)]
        graph['nodes'][0]['attributes'].update(vertex=center, carla_speed=row['speed_mps'])
    spec_path = target / 'fixture-spec.json'
    spec_path.write_text(json.dumps(spec, indent=2) + '\n')
    sources = []
    for path in sorted(files.rglob('*')):
        if path.is_file():
            sources.append({'path': str(path.relative_to(files)),
                            'source': str(path.relative_to(REPO)), 'sha256': sha(path)})
    recipe = {'format': 'worker-fixture-recipe', 'sources': sources,
              'generator': {'source': str(spec_path.relative_to(REPO)),
                            'sha256': sha(spec_path)}}
    recipe_path = target / 'fixture-recipe.json'
    recipe_path.write_text(json.dumps(recipe, indent=2) + '\n')
    return {'case': suffix, 'sources': len(sources), 'recipe_sha256': sha(recipe_path),
            'spec_sha256': sha(spec_path)}


if __name__ == '__main__':
    print(json.dumps([build('stop_no_reference', 'no_reference'),
                      build('stop_sign_only', 'sign_only')]))
