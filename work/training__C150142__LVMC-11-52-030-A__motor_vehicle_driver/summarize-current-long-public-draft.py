"""Summarize one exact pinned public long-case compatibility attempt."""

import hashlib
import json
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / '.runtime-work'
CASE = HERE.name + '__tour_bus_above'


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(part)
    return digest.hexdigest()


def main():
    first = SCRATCH / 'c150142-dec01d-public-fallback3'
    revised = SCRATCH / 'c150142-dec01d-draft-fixture'
    first_manifest = HERE / 'current-long-public-fallback3-initial-manifest.json'
    revised_manifest = HERE / 'current-long-public-fallback3-draft-manifest.json'
    revised_recipe = HERE / 'current-long-public-fallback3-draft-recipe.json'
    public = (first / 'public.log').read_text()
    analysis = (first / 'compatibility/compatibility-analysis.log').read_text()
    next_probe = (first / 'probe-after-static.log').read_text()
    fixture = json.loads((revised / 'fixture.log').read_text())
    if ('CalledProcessError' not in public or
            'Missing required source: statutory-context.json' not in analysis or
            'Missing required source: native-raw-actors.jsonl' not in next_probe):
        raise ValueError('Observed public failure sequence differs')
    if fixture.get('recipe_sha256') != sha(revised_recipe):
        raise ValueError('Revised public recipe was not materialized')
    recipe = json.loads(revised_recipe.read_text())
    targets = {source['path'] for source in recipe['sources']}
    if not {'statutory-context.json', 'native-map-readback.json'} <= targets:
        raise ValueError('Revised recipe omits required static sources')
    for name in ('statutory-context.json', 'native-map-readback.json'):
        if sha(revised / 'fixture' / name) != next(x['sha256'] for x in recipe['sources'] if x['path'] == name):
            raise ValueError('Revised fixture static source differs')
    original = json.loads((HERE / 'execution-manifest.json').read_text())
    drafted = json.loads(revised_manifest.read_text())
    before = next(x for x in original['cases'] if x['case_id'] == CASE)
    after = next(x for x in drafted['cases'] if x['case_id'] == CASE)
    if {key: value for key, value in after.items() if key != 'fixture_recipe'} != before:
        raise ValueError('Draft changed the selected case beyond its fixture recipe')
    duration = float(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1',
        str(first / 'compatibility/raw.mkv')], text=True).strip())
    if duration != 1806.1:
        raise ValueError('Public composition duration differs')
    proof = {
        'format': 'c150142-long-public-draft-boundary-v1',
        'case_id': CASE,
        'candidate_id': 'fallback3',
        'status': 'partial',
        'selected_manifest_unchanged': True,
        'initial_draft_manifest_sha256': sha(first_manifest),
        'revised_draft_manifest_sha256': sha(revised_manifest),
        'revised_recipe_sha256': sha(revised_recipe),
        'public_command_exit_code': 1,
        'public_log_sha256': sha(first / 'public.log'),
        'public_analysis_log_sha256': sha(first / 'compatibility/compatibility-analysis.log'),
        'public_first_missing_source': 'statutory-context.json',
        'composed_video_duration_s': duration,
        'revised_fixture_command_exit_code': 0,
        'revised_fixture_log_sha256': sha(revised / 'fixture.log'),
        'revised_fixture_sha256': fixture['fixture_sha256'],
        'revised_static_sources_sha256': {
            name: sha(revised / 'fixture' / name)
            for name in ('statutory-context.json', 'native-map-readback.json')},
        'post_static_finalizer_probe_exit_code': 1,
        'post_static_probe_log_sha256': sha(first / 'probe-after-static.log'),
        'next_missing_source': 'native-raw-actors.jsonl',
        'official_positive_negative_passed': False,
    }
    target = HERE / 'current-long-public-fallback3-boundary.json'
    target.write_text(json.dumps(proof, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'proof_sha256': sha(target), 'next_missing_source': proof['next_missing_source']}))


if __name__ == '__main__':
    main()
