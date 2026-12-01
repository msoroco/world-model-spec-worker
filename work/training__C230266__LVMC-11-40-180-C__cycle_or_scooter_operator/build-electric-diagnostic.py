"""Create explicitly synthetic electric software-compatibility source recipes.

These files exercise source joins; they do not establish a Native device class.
"""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def build(inventory, case_id):
    plan = json.loads((HERE / 'electric-alternative-plan.json').read_text())
    matches = [row for row in plan['cases'] if row['case_id'] == case_id]
    if len(matches) != 1:
        raise ValueError('Exact pending electric case required')
    selected = matches[0]
    asset = next((row for row in inventory['assets']
                  if row['device_class'] == selected['device_class']), None)
    if asset is None:
        raise ValueError('Missing source-inventory class')
    suffix = case_id.rsplit('__', 1)[-1]
    base = ('probe_a' if selected['requested_signal'] and selected['requested_yield_pause']
            else 'probe_b' if selected['requested_yield_pause'] else 'probe_c')
    base_recipe = json.loads((HERE / ('diagnostic-recipe-' + base + '.json')).read_text())
    source = HERE / 'conditional-electric-diagnostic-source' / suffix
    source.mkdir(parents=True, exist_ok=True)
    blueprint = asset['blueprint_id']
    original = HERE / 'diagnostic-source' / base / 'sidewalk-actors.jsonl'
    rows = [json.loads(line) for line in original.read_text().splitlines()]
    for index, row in enumerate(rows):
        row['rider_device_blueprint'] = blueprint
        row['signal_request'] = selected['requested_signal'] and index == 80
        row['requested_speed_mps'] = (0.0 if selected['requested_yield_pause']
                                      and 80 <= index < 110 else 1.4)
    actors = source / 'sidewalk-actors.jsonl'
    actors.write_text(''.join(json.dumps(row, separators=(',', ':'), allow_nan=False) + '\n'
                              for row in rows))
    evidence = source / 'electric-device-evidence.json'
    dump(evidence, {'source_kind': 'original_native_electric_device_binding',
                    'device_class_requested': selected['device_class'],
                    'blueprint_id': blueprint, 'actor_id': 17,
                    'source_hashes': {prefix: asset[prefix + '_sha256'] for prefix in
                                      ('native_asset', 'legal_class', 'device_type',
                                       'motor_power')},
                    'independent_class_review_complete': False,
                    'original_motor_power_measured': False,
                    'synthetic_diagnostic': True})
    recorder = source / 'recorder_info.txt'
    recorder.write_text('Create 17: ' + blueprint + '\n'
                        'Create 19: walker.synthetic.pedestrian\n')
    replacements = {'sidewalk-actors.jsonl': actors,
                    'electric-device-evidence.json': evidence,
                    'capture/recorder_info.txt': recorder}
    items = [item for item in base_recipe['sources']
             if item['path'] not in replacements]
    for target, path in replacements.items():
        items.append({'path': target, 'source': str(path.relative_to(REPO)),
                      'sha256': sha(path)})
    recipe = HERE / ('diagnostic-recipe-' + suffix + '.json')
    dump(recipe, {'format': 'worker-fixture-recipe', 'sources': items,
                  'generator': base_recipe['generator'],
                  'synthetic_electric_class_diagnostic': True})
    return {'case_id': case_id, 'recipe': str(recipe.relative_to(REPO)),
            'recipe_sha256': sha(recipe), 'actor_rows_sha256': sha(actors),
            'electric_evidence_sha256': sha(evidence)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    inventory = json.loads(args.inventory.read_text())
    plan = json.loads((HERE / 'electric-alternative-plan.json').read_text())
    rows = [build(inventory, item['case_id']) for item in plan['cases']]
    dump(args.output, {'format': 'c230266-electric-synthetic-diagnostic-v1',
                       'cases': rows, 'native_electric_asset_verified': False,
                       'delivery_ready': False})
    print(json.dumps({'cases': len(rows), 'synthetic_diagnostic': True}))


if __name__ == '__main__':
    main()
