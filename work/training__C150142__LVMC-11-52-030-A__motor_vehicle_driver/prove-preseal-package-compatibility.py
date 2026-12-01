"""Exercise the pinned package chain with an assignment-owned preseal hook.

This diagnostic patches the materializer only inside this CPU process. It does
not alter the frozen public CLI or create an official compatibility receipt.
"""

import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = REPO / '.runtime-work'
MANIFEST = HERE / 'execution-manifest.json'
CASE = HERE.name + '__tour_bus_above'
RECIPE = HERE / 'current-full-concat-trace-recipe-smoke.json'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(output, candidate):
    from scenario_pipeline.worker_exchange import fixture_recipe, package_compatibility
    spec = importlib.util.spec_from_file_location('preseal_adapter', HERE / 'preseal-fixture-adapter.py')
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    original_materialize = fixture_recipe.materialize
    original_read = package_compatibility.read

    def materialize_with_hook(repo, recipe, fixture):
        # The adapter calls the original pinned materializer before expansion.
        fixture_recipe.materialize = original_materialize
        try:
            proof = adapter.materialize_presealed(repo, recipe, fixture)
        finally:
            fixture_recipe.materialize = materialize_with_hook
        return {'recipe_sha256': proof['recipe_sha256'],
                'fixture_sha256': proof['preseal_fixture_sha256'],
                'fixture_manifest': {'source_kind': 'synthetic_native_sample',
                                     'compact_archives': proof['compact_archives'],
                                     'capture_evidence_sha256': proof['capture_evidence_sha256'],
                                     'native_index_sha256': proof['native_index_sha256'],
                                     'preseal_file_count': proof['preseal_file_count']},
                'output': str(fixture)}

    def read_with_recipe(path):
        content = original_read(path)
        if Path(path).resolve() == MANIFEST:
            content = copy.deepcopy(content)
            exact = [entry for entry in content['cases'] if entry['case_id'] == CASE]
            require(len(exact) == 1, 'Selected case missing')
            exact[0]['fixture_recipe'] = RECIPE.relative_to(REPO).as_posix()
        return content

    fixture_recipe.materialize = materialize_with_hook
    package_compatibility.read = read_with_recipe
    try:
        receipt = package_compatibility.run(MANIFEST, CASE, output,
                                             REPO / 'runtime/library',
                                             REPO / '.runtime-work/owner150142/current-decoder/.lake/build/bin/adapterCheck',
                                             candidate=candidate)
    finally:
        fixture_recipe.materialize = original_materialize
        package_compatibility.read = original_read
    return {'format': 'c150142-preseal-package-compatibility-diagnostic-v1',
            'status': 'passed', 'case_id': CASE, 'candidate_id': candidate,
            'source_kind': 'synthetic_native_sample',
            'adapter_sha256': sha(HERE / 'preseal-fixture-adapter.py'),
            'fixture_recipe_sha256': sha(RECIPE),
            'pinned_package_compatibility_sha256': sha(REPO / 'runtime/scenario_pipeline/worker_exchange/package_compatibility.py'),
            'receipt_sha256': sha(output / 'compatibility.json'),
            'receipt_passed': receipt['passed'],
            'selected_measurements': receipt['measurement_keys'],
            'negative_removed': receipt['negative_removed'],
            'negative_log_sha256': receipt['negative_log_sha256'],
            'official_public_compatibility_passed': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--proof', type=Path, required=True)
    parser.add_argument('--candidate', default='fallback3')
    args = parser.parse_args()
    require(str(Path(os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve()).startswith(str(ROOT) + os.sep),
            'Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work')
    require(args.output.resolve() != ROOT and ROOT in args.output.resolve().parents and
            not args.output.exists(), 'Use a fresh .runtime-work output')
    require(args.proof.parent.resolve() == HERE, 'Proof belongs in assignment')
    result = run(args.output.resolve(), args.candidate)
    args.proof.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'candidate_id': result['candidate_id']}, sort_keys=True))


if __name__ == '__main__':
    main()
