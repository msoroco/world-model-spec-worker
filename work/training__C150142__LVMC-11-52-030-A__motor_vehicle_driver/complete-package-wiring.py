"""Bind the canonical C150142 executable and exact GPU command templates."""

import json
import os
from pathlib import Path
import hashlib


WORK = Path(__file__).resolve().parent
REPO = WORK.parents[1]
ASSIGNMENT = WORK.name
PREFIX = 'PYTHONPATH=runtime/scenario_pipeline python3.11 -m worker_exchange '
VIEWS = ('overview', 'approach', 'reference_corner', 'driver_reference')


def write(path, value):
    temp = REPO / '.runtime-work/c150142-dec04' / (path.name + '.wiring.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n')
    os.replace(temp, path)


def gpu(case):
    selected = ' --assignment ' + ASSIGNMENT + ' --case ' + case
    manifest = 'work/' + ASSIGNMENT + '/execution-manifest.json'
    commands = {
        'prepare_command': PREFIX + 'prepare-delivery --repo . --batch full-train-delivery --db "$DB"' + selected,
        'execute_command': PREFIX + 'execute-delivery --repo . --batch full-train-delivery --db "$DB" --run "$RUN"' + selected + ' --job "$JOB_ID" --python "$CARLA_PYTHON" --host "$CARLA_HOST" --port "$CARLA_PORT"',
        'accept_command': PREFIX + 'accept-delivery --repo . --batch full-train-delivery --db "$DB" --run "$RUN"' + selected + ' --job "$JOB_ID" --attempt "$ATTEMPT_ID" --audit "$DELIVERY_AUDIT" --review-archive "$REVIEW_ARCHIVE"',
        'capture_command': '.venv-cpu/bin/python runtime.py capture --manifest ' + manifest + ' --case ' + case + ' --output "$ATTEMPT_DIR" --host "$CARLA_HOST" --port "$CARLA_PORT" --python "$CARLA_PYTHON"',
        'postprocessing_command': '.venv-cpu/bin/python runtime.py process-saved --manifest ' + manifest + ' --case ' + case + ' --attempt "$ATTEMPT_DIR" --output "$PROCESSED_DIR" --library runtime/library --validator "$LEAN_VALIDATOR" --owner-release-receipt "$OWNER_RELEASE_RECEIPT"',
        'owner_release_command': 'CASE_ID=' + case + ' .venv-cpu/bin/python runtime.py owner-released --attempt "$ATTEMPT_DIR" --receipt "$OWNER_RELEASE_RECEIPT" --acknowledge-owner-released',
        'additional_source_audit_command': '.venv-cpu/bin/python work/' + ASSIGNMENT + '/native/delivery_audit.py --case ' + case + ' --job-id "$JOB_ID" --attempt-number "$ATTEMPT_NUMBER" --recording-id "$RECORDING_ID" --attempt "$ATTEMPT_DIR" --review "$REVIEW_RECEIPT" --primary "$PRIMARY_VIDEO" --decode-receipt "$DECODE_RECEIPT" --output "$DELIVERY_AUDIT"',
        'candidate_commands': {candidate: PREFIX + 'prepare-delivery --repo . --batch full-train-delivery --db "$DB"' + selected + ' --candidate ' + candidate for candidate in ('fallback1', 'fallback2', 'fallback3')},
    }
    return commands


def main():
    plan_path = WORK / 'case-plan.json'
    plan = json.loads(plan_path.read_text())
    manifest_path = WORK / 'execution-manifest.json'
    manifest = json.loads(manifest_path.read_text())
    cases = [entry['case_id'] for entry in manifest['cases']]
    if set(cases) != {row['case_id'] for row in plan['cases']} or len(cases) != 30:
        raise ValueError('Canonical case coverage differs')
    for entry in manifest['cases']:
        entry['gpu_commands'] = gpu(entry['case_id'])
    for comparison in plan['comparisons']:
        comparison['gpu_audit_command'] = (
            '.venv-cpu/bin/python work/' + ASSIGNMENT
            + '/native/comparison_audit.py --plan work/' + ASSIGNMENT
            + '/case-plan.json --bundle "$COMPARISON_BUNDLE" --comparison '
            + comparison['comparison_id'])
    coverage = [
        {'view': 'overview', 'subject': 'complete vehicle body, red curb, governing sign and activity at the curb', 'interval': 'entire selected capture'},
        {'view': 'approach', 'subject': 'vehicle approach and full body at the painted red curb', 'interval': 'approach through final observation'},
        {'view': 'reference_corner', 'subject': 'red curb, governing sign, mailbox and passenger activity', 'interval': 'entire selected capture'},
        {'view': 'driver_reference', 'subject': 'driver perspective, curb reference and adjacent road users', 'interval': 'approach through final observation'},
    ]
    base = json.loads((WORK / manifest['cases'][0]['construction']).read_text())
    config = json.loads(next(row['content'] for row in base['files'] if row['path'] == 'config.json'))
    config['supported_case_ids'] = cases
    plan['camera_plan'] = {'profile': 'overview1080-capability',
                           'duration_s': config['duration_s'],
                           'composition': 'synchronized_four_view_primary',
                           'coverage': coverage}
    write(plan_path, plan)
    config['case_plan_sha256'] = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    base['mechanisms'] = {'source': 'selected Native runner and explicit red curb context',
                          'scope': 'thirty exact manifest cases with independently hashed candidate bundles',
                          'physical_completion': 'requires original Native attempt and source review'}
    base['static_checks'] = ['selected offline and public compatibility receipts',
                             'independent source and comparison audit negatives']
    base['delivery_ready'] = True
    for row in base['files']:
        if row['path'] == 'config.json':
            row['content'] = json.dumps(config, indent=2) + '\n'
        elif row['path'] == 'case-plan.json':
            row['content'] = plan_path.read_text()
        target = WORK / row['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        if row.get('source'):
            if (REPO / row['source']).read_text() != row['content']:
                raise ValueError('Frozen source differs: ' + row['source'])
        else:
            target.write_text(row['content'].rstrip('\n') + '\n')
            row['content'] = target.read_text()
    write(WORK / 'construction.json', base)
    write(manifest_path, manifest)
    result_path = WORK / 'result.json'
    result = json.loads(result_path.read_text())
    result['first_gpu_delivery_command'] = manifest['cases'][0]['gpu_commands']['execute_command']
    result['remaining_gpu_checks'] = [
        'Original Native motion, parking history and physical service activity',
        'Four-camera physical visibility and source pixels',
        'Independent accepted-recording and legal review',
    ]
    result['status'] = 'partial'
    write(result_path, result)
    return {'cases': len(cases), 'comparisons': len(plan['comparisons']),
            'top_level_files': len(base['files'])}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
