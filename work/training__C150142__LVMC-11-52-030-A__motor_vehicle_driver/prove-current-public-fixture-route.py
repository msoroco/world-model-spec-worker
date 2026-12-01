"""Exercise the pinned public fixture boundary for compact long Native sources."""

import argparse
import hashlib
import json
import os
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ARCHIVES = {
    'actors': 'current-long-actor-rle.json',
    'capture': 'current-long-capture-rle.json',
    'index': 'current-long-native-frame-index.json',
    'graphs': 'current-long-native-graph-bundle.json',
}


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def run(scratch):
    from scenario_pipeline.worker_exchange.fixture_recipe import materialize
    from scenario_pipeline.traffic_spec_adapter.adapter import rows

    scratch = scratch.resolve()
    if REPO / '.runtime-work' not in scratch.parents or scratch.exists():
        raise ValueError('Choose a fresh .runtime-work destination')
    scratch.mkdir(parents=True)
    sources = []
    for name, filename in ARCHIVES.items():
        src = HERE / filename
        if src.stat().st_size > 2 * 1024 * 1024:
            raise ValueError('Archive exceeds return limit: ' + filename)
        sources.append({'path': 'compact/' + filename,
                        'source': str(src.relative_to(REPO)), 'sha256': sha(src)})
    recipe = {'format': 'worker-fixture-recipe', 'sources': sources}
    recipe_path = scratch / 'recipe.json'
    recipe_path.write_text(json.dumps(recipe, sort_keys=True, indent=2) + '\n')
    fixture = scratch / 'fixture'
    materialized = materialize(REPO, recipe_path, fixture)
    for item in sources:
        if sha(fixture / item['path']) != item['sha256']:
            raise ValueError('Pinned fixture copy changed source')
    changed = json.loads(recipe_path.read_text())
    changed['sources'][0]['sha256'] = '0' * 64
    changed_path = scratch / 'changed-recipe.json'
    changed_path.write_text(json.dumps(changed, sort_keys=True, indent=2) + '\n')
    try:
        materialize(REPO, changed_path, scratch / 'rejected-fixture')
    except ValueError as exc:
        changed_rejection = str(exc)
    else:
        raise ValueError('Pinned fixture accepted changed source binding')
    try:
        rows(fixture / 'capture/evidence.jsonl')
    except FileNotFoundError as exc:
        exact_path_rejection = type(exc).__name__
    else:
        raise ValueError('Pinned converter unexpectedly found expanded capture')
    floor = json.loads((HERE / 'current-long-required-evidence-floor.json').read_text())
    selected = next(row for row in floor['long_cases']
                    if row['case_id'].endswith('__tour_bus_above'))
    if selected['frames'] != 36122 or selected['evidence_lower_bound_bytes'] <= 2097152:
        raise ValueError('Long evidence floor changed')
    return {
        'format': 'c150142-current-public-fixture-route-v1',
        'status': 'passed',
        'source_kind': 'synthetic_native_sample',
        'frames': selected['frames'],
        'archive_sha256': {name: sha(HERE / filename)
                           for name, filename in ARCHIVES.items()},
        'pinned_fixture_recipe_sha256': sha(REPO / 'runtime/scenario_pipeline/worker_exchange/fixture_recipe.py'),
        'pinned_fixture_generator_sha256': sha(REPO / 'runtime/scenario_pipeline/worker_exchange/fixture_generator.py'),
        'pinned_converter_sha256': sha(REPO / 'runtime/scenario_pipeline/traffic_spec_adapter/adapter.py'),
        'materialized_fixture_sha256': materialized['fixture_sha256'],
        'changed_source_rejection': changed_rejection,
        'exact_capture_path_rejection': exact_path_rejection,
        'minimum_required_capture_evidence_bytes': selected['evidence_lower_bound_bytes'],
        'returned_file_limit_bytes': 2097152,
        'public_recipe_expands_archives': False,
        'official_public_compatibility_passed': False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    args = parser.parse_args()
    if not os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '').startswith(str(REPO / '.runtime-work')):
        raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work')
    if args.proof.parent.resolve() != HERE:
        raise ValueError('Proof must be under this assignment')
    result = run(args.scratch)
    args.proof.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'frames': result['frames']}))


if __name__ == '__main__':
    main()
