"""Bind exact C62507 GPU handoff commands without dispatching them."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
AID = HERE.name
MANIFEST = HERE / 'execution-manifest.json'
PLAN = HERE / 'case-plan.json'


def main():
    manifest = json.loads(MANIFEST.read_text())
    plan = json.loads(PLAN.read_text())
    package = 'work/' + AID + '/execution-manifest.json'
    worker = 'PYTHONPATH=runtime/scenario_pipeline python3.11 -m worker_exchange'
    for entry in manifest['cases']:
        case = entry['case_id']
        selected = ' --assignment ' + AID + ' --case ' + case
        common = worker + ' --repo . --batch full-train-delivery --db "$DB"'
        prepare = worker + ' prepare-delivery --repo . --batch full-train-delivery --db "$DB"' + selected
        execute = worker + ' execute-delivery --repo . --batch full-train-delivery --db "$DB" --run "$RUN"' + selected + ' --job "$JOB_ID" --python "$CARLA_PYTHON" --host "$CARLA_HOST" --port "$CARLA_PORT"'
        accept = worker + ' accept-delivery --repo . --batch full-train-delivery --db "$DB" --run "$RUN"' + selected + ' --job "$JOB_ID" --attempt "$ATTEMPT_ID" --audit "$DELIVERY_AUDIT" --review-archive "$REVIEW_ARCHIVE"'
        entry['gpu_commands'] = {
            'prepare_command': prepare,
            'execute_command': execute,
            'accept_command': accept,
            'capture_command': '.venv-cpu/bin/python runtime.py capture --manifest ' + package + ' --case ' + case + ' --output "$ATTEMPT_DIR" --host "$CARLA_HOST" --port "$CARLA_PORT" --python "$CARLA_PYTHON"',
            'postprocessing_command': '.venv-cpu/bin/python runtime.py process-saved --manifest ' + package + ' --case ' + case + ' --attempt "$ATTEMPT_DIR" --output "$PROCESSED_DIR" --library runtime/library --validator "$LEAN_VALIDATOR" --owner-release-receipt "$OWNER_RELEASE_RECEIPT"',
            'owner_release_command': 'CASE_ID=' + case + ' .venv-cpu/bin/python runtime.py owner-released --attempt "$ATTEMPT_DIR" --receipt "$OWNER_RELEASE_RECEIPT" --acknowledge-owner-released',
            'additional_source_audit_command': '.venv-cpu/bin/python work/' + AID + '/native/delivery_audit.py --case ' + case + ' --attempt "$ANALYSIS_DIR" --analysis-report "$ANALYSIS_REPORT" --output "$DELIVERY_AUDIT"',
            'candidate_commands': {item['id']: prepare + ' --candidate ' + item['id']
                                   for item in entry['candidates']}}
    comparison = plan['comparisons'][0]
    comparison['gpu_audit_command'] = (
        '.venv-cpu/bin/python work/' + AID + '/native/comparison_audit.py'
        ' --comparison ' + comparison['comparison_id'] +
        ' --indicated-attempt "$INDICATED_ANALYSIS_DIR"'
        ' --outside-attempt "$OUTSIDE_ANALYSIS_DIR"'
        ' --output "$COMPARISON_AUDIT"')
    MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')
    PLAN.write_text(json.dumps(plan, indent=2) + '\n')
    result_path = HERE / 'result.json'
    result = json.loads(result_path.read_text())
    result['first_gpu_delivery_command'] = manifest['cases'][0]['gpu_commands']['execute_command']
    result_path.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
