"""Build inventoried public compatibility fixtures for short parking drafts."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


WORK = Path(__file__).resolve().parent
REPO = WORK.parents[1]
ROOT = REPO / '.runtime-work/c150142-dec04'
SOURCE_NAMES = (
    'acquisition-provenance.json', 'capture/evidence.jsonl',
    'capture/manifest.json', 'capture/native/frames.jsonl',
    'capture/recorder_info.txt', 'native-map-readback.json',
    'native-raw-actors.jsonl', 'road.xodr', 'statutory-context.json',
    'trace.jsonl', 'video_frames.jsonl',
)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, data):
    Path(path).write_text(json.dumps(data, separators=(',', ':')) + '\n')


def build(name, candidate='primary'):
    if name not in {service + '_' + boundary
                    for service in ('tour_bus', 'shuttle_bus', 'rtc_bus', 'limo')
                    for boundary in ('below', 'at', 'above', 'no_loading')}:
        raise ValueError('Unexpected short parking case')
    env = os.environ.copy()
    output_root = Path(env.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '/')).resolve()
    if REPO / '.runtime-work' not in output_root.parents:
        raise ValueError('Export runtime output root beneath .runtime-work')
    env['PYTHONPATH'] = str(REPO / 'runtime/scenario_pipeline') + os.pathsep + str(REPO / 'runtime/python')
    if candidate not in ('primary', 'fallback1', 'fallback2', 'fallback3'):
        raise ValueError('Unknown candidate')
    source = ROOT / 'v2-saved-proof' / name / candidate
    attempt = (ROOT / 'all-short-public-source' / name if candidate == 'primary'
               else ROOT / 'all-short-public-fallback-source' / name / candidate)
    if attempt.exists():
        raise ValueError('Use fresh source attempt: ' + name)
    attempt.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, attempt)
    subprocess.run([sys.executable, '-B', str(WORK / 'build-tour-bus-native-diagnostic.py'),
                    str(attempt)], env=env, cwd=REPO, check=True, capture_output=True, text=True)
    folder = (WORK / 'short-public-sources' / name if candidate == 'primary'
              else WORK / 'short-public-fallback-sources' / name / candidate)
    folder.mkdir(parents=True, exist_ok=False)
    names = list(SOURCE_NAMES)
    names.append('native-passenger-inventory.jsonl' if name.endswith('no_loading')
                 else 'native-passenger-actors.jsonl')
    sources = []
    for relative in names:
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(attempt / relative, target)
        sources.append({'path': relative, 'source': str(target.relative_to(REPO)),
                        'sha256': sha(target)})
    graphs = []
    for path in sorted((attempt / 'capture/native/graphs/base').glob('*.adapter.json')):
        graph = json.loads(path.read_text())
        graphs.append({'path': str(path.relative_to(attempt)),
                       'attributes': graph['metadata'], 'nodes': [], 'edges': []})
    config = json.loads((attempt / 'config.json').read_text())
    videos = [{'path': camera['name'] + '.mkv', 'frames': 600,
               'width': camera['width'], 'height': camera['height'],
               'fps': 20, 'color': 'black'} for camera in config['cameras']]
    spec = {'files': {}, 'graphs': graphs, 'videos': videos}
    stem = 'short-public-' + name + ('' if candidate == 'primary' else '-' + candidate)
    spec_path = WORK / (stem + '-diagnostic.json')
    write(spec_path, spec)
    recipe = {'format': 'worker-fixture-recipe', 'sources': sources,
              'generator': {'source': str(spec_path.relative_to(REPO)),
                            'sha256': sha(spec_path)}}
    recipe_path = WORK / (stem + '-recipe.json')
    write(recipe_path, recipe)
    manifest = json.loads((WORK / 'execution-manifest.json').read_text())
    entry = next(case for case in manifest['cases']
                 if case['case_id'] == WORK.name + '__' + name)
    entry['construction'] = 'short-parking-history-drafts-v2/' + name + '/primary/construction.json'
    entry['construction_sha256'] = sha(WORK / entry['construction'])
    entry['fixture_recipe'] = str(recipe_path.relative_to(REPO))
    for fallback in entry['candidates']:
        fallback['construction'] = ('short-parking-history-drafts-v2/' + name + '/'
                                    + fallback['id'] + '/construction.json')
        fallback['construction_sha256'] = sha(WORK / fallback['construction'])
    manifest_path = WORK / (stem + '-manifest.json')
    write(manifest_path, manifest)
    for path in (spec_path, recipe_path, manifest_path, *(folder.rglob('*'))):
        if path.is_file() and path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError('Oversize returned file: ' + str(path))
    return {'name': name, 'candidate': candidate, 'case_id': entry['case_id'],
            'manifest': str(manifest_path.relative_to(REPO)),
            'recipe_sha256': sha(recipe_path), 'source_count': len(sources),
            'graph_count': len(graphs)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--candidate', default='primary')
    args = parser.parse_args()
    print(json.dumps(build(args.case, args.candidate), sort_keys=True))
