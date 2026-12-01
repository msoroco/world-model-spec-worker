"""Bind one selected long candidate to the existing public diagnostic recipe.

This draft is intentionally not selected. It tests the frozen public interface
without changing an accepted construction or claiming delivery readiness.
"""

import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
CASE = HERE.name + '__tour_bus_above'


def main():
    source = HERE / 'execution-manifest.json'
    target = HERE / 'current-long-public-fallback3-draft-manifest.json'
    initial_target = HERE / 'current-long-public-fallback3-initial-manifest.json'
    recipe_path = HERE / 'current-long-public-fallback3-draft-recipe.json'
    recipe = json.loads((HERE / 'current-full-concat-trace-recipe-smoke.json').read_text())
    for name in ('statutory-context.json', 'native-map-readback.json'):
        path = HERE / 'current-staged-long-static-source' / name
        recipe['sources'].append({
            'path': name,
            'source': str(path.relative_to(HERE.parents[1])),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        })
    recipe_path.write_text(json.dumps(recipe, sort_keys=True, indent=2) + '\n')
    manifest = json.loads(source.read_text())
    matches = [item for item in manifest['cases'] if item['case_id'] == CASE]
    if len(matches) != 1:
        raise ValueError('Selected long case missing or duplicated')
    entry = matches[0]
    candidates = {item['id'] for item in entry['candidates']}
    if 'fallback3' not in candidates:
        raise ValueError('Selected long fallback3 missing')
    if entry.get('fixture_recipe') is not None:
        raise ValueError('Selected manifest already binds a fixture recipe')
    entry['fixture_recipe'] = str((HERE / 'current-full-concat-trace-recipe-smoke.json').relative_to(HERE.parents[1]))
    initial_target.write_text(json.dumps(manifest, sort_keys=True, indent=2) + '\n')
    entry['fixture_recipe'] = str(recipe_path.relative_to(HERE.parents[1]))
    target.write_text(json.dumps(manifest, sort_keys=True, indent=2) + '\n')
    print(target)


if __name__ == '__main__':
    main()
