"""Stage a fresh synthetic source-only attempt for public saved processing.

The supplied compatibility receipt binds the fixture source inventory. Generated
diagnostic video hashes bind decoded pixels; copied bytes are checked by decoding.
Everything this script creates stays under .runtime-work.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MINI = ROOT / '.runtime-work/c230207-electric-public-compat-mini'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('suffix', choices=(
        'electric_bicycle_walk_cycle', 'electric_bicycle_mounted_sidewalk',
        'electric_scooter_walk_cycle', 'electric_scooter_mounted_sidewalk'))
    parser.add_argument('--negative', action='store_true')
    args = parser.parse_args()
    output_root = Path(os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve()
    if ROOT / '.runtime-work' not in output_root.parents:
        raise ValueError('Set SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work first')
    manifest = MINI / 'work' / HERE.name / 'manifest.json'
    source = MINI / '.runtime-work' / args.suffix
    receipt = json.loads((source / 'compatibility.json').read_text())
    if receipt.get('passed') is not True:
        raise ValueError('Positive compatibility proof required first')
    case_id = HERE.name + '__' + args.suffix
    if receipt.get('case_id') != case_id:
        raise ValueError('Compatibility receipt belongs to another case')
    label = 'negative-source-only-' if args.negative else 'source-only-'
    destination = MINI / '.runtime-work' / (label + args.suffix)
    if destination.exists():
        raise ValueError('Retain prior attempt; choose a fresh scratch directory')
    sys.path.insert(0, str(ROOT / 'runtime/scenario_pipeline'))
    from worker_exchange.runtime_cli import materialize
    from worker_exchange.fixture_recipe import fixture_fingerprint
    materialize(manifest, case_id, destination)
    removed = receipt['negative_removed'] if args.negative else None
    if args.negative and removed not in receipt['fixture_manifest']:
        raise ValueError('Negative source absent from positive receipt')
    for name, checksum in receipt['fixture_manifest'].items():
        if name == removed:
            continue
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, target)
        if not name.endswith('.mkv') and digest(target) != checksum:
            raise ValueError('Copied fixture source changed: ' + name)
    recipe_path = MINI / json.loads(manifest.read_text())['cases'][
        ('electric_bicycle_walk_cycle', 'electric_bicycle_mounted_sidewalk',
         'electric_scooter_walk_cycle', 'electric_scooter_mounted_sidewalk').index(args.suffix)
    ]['fixture_recipe']
    recipe = json.loads(recipe_path.read_text())
    specification = json.loads((MINI / recipe['generator']['source']).read_text())
    observed = fixture_fingerprint(destination, specification)
    for name, expected in receipt['fixture_manifest'].items():
        if name != removed and observed.get(name) != expected:
            raise ValueError('Fixture source fingerprint changed: ' + name)
    print(json.dumps({'case_id': case_id, 'source_only_attempt': str(destination),
                      'sources_verified': len(receipt['fixture_manifest']) - int(args.negative),
                      'removed': removed, 'synthetic_test_only': True}, sort_keys=True))


if __name__ == '__main__':
    main()
