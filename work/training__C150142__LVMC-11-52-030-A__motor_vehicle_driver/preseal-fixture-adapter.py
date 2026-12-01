"""Source-bound preseal expansion prototype for the selected long CPU fixture.

This is assignment-owned integration code. The frozen public compatibility
command does not call it, and its output is not an official compatibility proof.
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RECIPE = HERE / 'current-full-concat-trace-recipe-smoke.json'
ARCHIVES = {
    'actors': ('current-long-actor-rle.json', 'af5b8bbcea8188e29c23cc4e36871b63063ac120bcb9776f47868318424739ec'),
    'capture': ('current-long-capture-rle.json', '84d35e28822645350ad10b3f45668256bb475fd2b13ea8a3bbb6567da0c22220'),
    'index': ('current-long-native-frame-index.json', 'bf6defb53c90cc977d9d14ed30ceb40103c7871566894f7bedb92547a2a971f4'),
    'graphs': ('current-long-native-graph-bundle.json', '761aedf21b21e9a86ab440cf2212115ff1a9fa5516f24d8ec38d92004a59387e'),
}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inspect_archives(paths):
    bound = {}
    for name, (filename, expected) in ARCHIVES.items():
        path = Path(paths[name]).resolve()
        require(path.name == filename and path.is_file(), 'Missing compact source: ' + name)
        require(path.stat().st_size <= 2 * 1024 * 1024, 'Compact source exceeds return cap: ' + name)
        actual = sha(path)
        require(actual == expected, 'Changed compact source: ' + name)
        bound[name] = {'path': str(path.relative_to(REPO)), 'sha256': actual}
    return bound


def materialize_presealed(repo, recipe, output, paths=None):
    """Prototype hook after official materialization and before capture sealing."""
    repo, recipe, output = Path(repo).resolve(), Path(recipe).resolve(), Path(output).resolve()
    require(repo == REPO and recipe == RECIPE, 'Unexpected repository or recipe')
    require(REPO / '.runtime-work' in output.parents and not output.exists(),
            'Use a fresh .runtime-work fixture')
    paths = paths or {name: HERE / filename for name, (filename, _) in ARCHIVES.items()}
    bound = inspect_archives(paths)
    from scenario_pipeline.worker_exchange.fixture_recipe import materialize
    from scenario_pipeline.worker_exchange.common import tree, digest
    base = materialize(repo, recipe, output)
    mapping = output / 'video_frames.jsonl'
    require(sha(mapping) == '11aa505bde38e4118f8681cd99cd557829f14f8661a01a594dbd7d05d13bffdc',
            'Materialized compact map changed')
    commands = [
        ('actor-rle-transport.py', 'unpack', '--map', str(mapping), '--archive', str(paths['actors']), '--output-dir', str(output)),
        ('capture-rle-transport.py', 'unpack', '--map', str(mapping), '--archive', str(paths['capture']), '--output', str(output / 'capture/evidence.jsonl')),
        ('native-frame-index-transport.py', 'unpack', '--map', str(mapping), '--archive', str(paths['index']), '--output', str(output / 'capture/native/frames.jsonl')),
        ('native-graph-bundle-transport.py', 'unpack', '--directory', str(output / 'capture/native/graphs/base'), '--archive', str(paths['graphs'])),
    ]
    for parts in commands:
        subprocess.run([sys.executable, str(HERE / parts[0]), *parts[1:]], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    full_mapping = output / 'video_frames.full.jsonl'
    subprocess.run([sys.executable, str(HERE / 'expand-current-long-frame-map.py'),
                    '--source', str(mapping), '--output', str(full_mapping)],
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    full_mapping.replace(mapping)
    static_sources = {
        'statutory-context.json': '7521ffd57616e75af263a17a373a55953b21092ad1da9d05f352df8a23afc271',
        'native-map-readback.json': 'e29e8f0aed297e14223900401abfbf83cff31f6dc2a51880531e8f323c726119',
    }
    for name, expected in static_sources.items():
        source = HERE / 'current-staged-long-static-source' / name
        require(sha(source) == expected and not (output / name).exists(),
                'Changed or duplicate static source: ' + name)
        shutil.copyfile(source, output / name)
    spec = importlib.util.spec_from_file_location('source_coherence', HERE / 'prove-current-long-native-source-coherence.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    joined = module.inspect(output)
    require(joined['status'] == 'passed' and joined['frame_count'] == 36122,
            'Expanded Native source join differs')
    stage_spec = importlib.util.spec_from_file_location('saved_stage', HERE / 'stage-current-long-saved-attempt.py')
    stage = importlib.util.module_from_spec(stage_spec)
    stage_spec.loader.exec_module(stage)
    full_trace = output / 'full-trace.jsonl'
    stage.expand_trace(output, full_trace)
    full_trace.replace(output / 'trace.jsonl')
    original_index_sha = joined['expanded_sha256']['capture/native/frames.jsonl']
    with tempfile.TemporaryDirectory(dir=REPO / '.runtime-work', prefix='c150142-graph-source-') as temporary:
        source = Path(temporary) / 'capture'
        (source / 'native').mkdir(parents=True)
        shutil.copyfile(output / 'capture/evidence.jsonl', source / 'evidence.jsonl')
        shutil.copyfile(output / 'capture/native/frames.jsonl', source / 'native/frames.jsonl')
        shutil.rmtree(output / 'capture/native/graphs/base')
        projection = stage.project_native_graphs(Path(temporary), output / 'capture', original_index_sha)
    require(projection['projected_frame_index_sha256'] ==
            'ae5c372d20fef7488c0f9d12f1ff57bd44f7b6c2a46b95b45783912c41394f04' and
            projection['projected_graph_sequence_sha256'] ==
            '2fba30f4ec30b99e398bd7231ca670152f93e19e98ac92c8ed2e7586b710bcad',
            'Projected Native graph sequence differs')
    road_source = HERE / 'current-long-isolated-red-curb-road.xodr'
    require(sha(road_source) == '0041dcfb9f50cd7685327fbcf86fb57dccc81deaef2d66fa518cd7c48879e076',
            'Changed selected long road source')
    shutil.copyfile(road_source, output / 'road.xodr')
    capture = output / 'capture'
    (capture / 'recorder_info.txt').write_text(
        'Synthetic CPU diagnostic; CARLA recorder did not run.\n'
        'Create 1: vehicle.mitsubishi.fusorosa\n'
        'Create 2: walker.pedestrian.0001\n')
    (capture / 'manifest.json').write_text(json.dumps({
        'extraction_confirmed': True, 'frames': 36122,
        'acquisition': 'synthetic_cpu_fixture',
        'observation_contract_version': 2, 'required_observations': [],
        'sources': {'road.xodr': sha(output / 'road.xodr'),
                    'trace.jsonl': sha(output / 'trace.jsonl')}},
        sort_keys=True, indent=2) + '\n')
    inventory = tree(output)
    require('capture/evidence.jsonl' in inventory and 'capture/native/frames.jsonl' in inventory,
            'Preseal fixture lacks required Native sources')
    return {'format': 'c150142-preseal-fixture-adapter-v1', 'status': 'passed',
            'source_kind': 'synthetic_native_sample', 'frames': 36122,
            'recipe_sha256': base['recipe_sha256'], 'base_fixture_sha256': base['fixture_sha256'],
            'compact_archives': bound, 'static_sources': static_sources,
            'full_frame_map_sha256': sha(mapping),
            'full_trace_sha256': sha(output / 'trace.jsonl'),
            'projection': projection, 'native_join': joined,
            'preseal_fixture_sha256': digest(inventory), 'preseal_file_count': len(inventory),
            'capture_evidence_sha256': inventory['capture/evidence.jsonl'],
            'native_index_sha256': inventory['capture/native/frames.jsonl'],
            'official_public_compatibility_passed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    require(str(Path(os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve()).startswith(str(REPO / '.runtime-work') + os.sep),
            'Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work')
    require(args.proof.parent.resolve() == HERE, 'Proof belongs in assignment')
    result = materialize_presealed(REPO, RECIPE, args.output)
    args.proof.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'frames': result['frames']}, sort_keys=True))


if __name__ == '__main__':
    main()
