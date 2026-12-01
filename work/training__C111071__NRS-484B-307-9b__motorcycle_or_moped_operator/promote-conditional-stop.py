"""Bind same-cell stop-reference alternatives for exact public CPU proof work."""

import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
VARIANTS = ('stop_no_reference', 'stop_sign_only')
BRANCHES = ('no crosswalk, sign or marking stop-reference fallback',
            'sign-only stop-reference location')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def run():
    assigned = read(REPO / 'inputs' / HERE.name / 'assignment.json')
    cell = assigned['cell']
    if (cell['layout'], cell['maneuver'], cell['control'], assigned['actor']) != (
            'intersection', 'straight', 'inoperative_signal',
            'motorcycle_or_moped_operator'):
        raise ValueError('Frozen same-cell stop variant eligibility differs')
    plan_path = HERE / 'case-plan.json'
    plan = read(plan_path)
    ids = [HERE.name + '__' + suffix for suffix in VARIANTS]
    if plan['assignment_id'] != HERE.name:
        raise ValueError('Case plan binds another assignment')
    by_id = {row['case_id']: row for row in plan['cases']}
    reference = copy.deepcopy(by_id[HERE.name + '__probe_1'])
    for suffix, branch, case_id in zip(VARIANTS, BRANCHES, ids):
        if case_id not in by_id:
            row = copy.deepcopy(reference)
            row.update(case_id=case_id, target_type='branch_variant',
                       comparison_variable='source_reviewed_stop_reference',
                       source_branch=branch,
                       physical_target=('stop before the source-reviewed sign reference'
                                        if suffix == 'stop_sign_only' else
                                        'stop before entering the intersection where no crosswalk, sign or marking exists'))
            plan['cases'].append(row)
    for index in (0, 1, 2):
        for case_id in ids:
            if case_id not in plan['requirement_dispositions'][index]['case_ids']:
                plan['requirement_dispositions'][index]['case_ids'].append(case_id)
    for index, case_id in zip((5, 6), ids):
        row = plan['requirement_dispositions'][index]
        row['status'] = 'selected_required'
        row['case_ids'] = [case_id]
        row['evidence_or_gap'] = ('Source-derived exact Native variant has an authored map, '
                                  'offline construction and synthetic saved diagnostics; '
                                  'original physical stop and applicable reference review remain unverified.')
    comparison_id = HERE.name + '__stop_reference_comparison'
    if comparison_id not in {x['comparison_id'] for x in plan['comparisons']}:
        plan['comparisons'].append({
            'comparison_id': comparison_id, 'case_ids': ids,
            'deliberate_differences': ['source_reviewed_stop_reference'],
            'fixed_conditions': ['frozen intersection, straight route, actor and inoperative signal',
                                 'governing face, detector, participants, 20 Hz timing and four cameras'],
            'source_audit_command_template':
                '.venv-cpu/bin/python work/' + HERE.name +
                '/native/conditional_stop_comparison.py --no-reference $NO_REFERENCE_ATTEMPT'
                ' --sign-only $SIGN_ONLY_ATTEMPT --output $COMPARISON_AUDIT_OUTPUT',
            'source_audit_requires_original_native': True,
            'cpu_diagnostic_proof': 'conditional-stop/variant-comparison-proof.json'})
    write(plan_path, plan)
    for name in ('cases.json', 'canonical-cases.json'):
        path = HERE / 'proposals' / name
        doc = read(path)
        template = next(x for x in doc['cases'] if x['case_id'] == HERE.name + '__probe_1')
        known = {x['case_id'] for x in doc['cases']}
        for suffix, branch, case_id in zip(VARIANTS, BRANCHES, ids):
            if case_id in known:
                continue
            row = copy.deepcopy(template)
            row.update(case_id=case_id, paired_probe_id='c111071_stop_reference',
                       deliberate_differences=['source_reviewed_stop_reference'],
                       rationale='Same frozen straight cell; source-reviewed stop-reference hierarchy varies.',
                       probe={'primary_variable': 'source_reviewed_stop_reference',
                              'comparison_or_standard': 'original imported-map reference and full-body halt before it',
                              'target_value_or_branch': branch})
            row['variable_assignments']['source_reviewed_stop_reference'] = {
                'kind': 'world_setup', 'value': suffix}
            row['recording_description'] = read(HERE / 'conditional-stop' / suffix / 'construction.json')['recording_description']
            doc['cases'].append(row)
        for row in doc['cases']:
            suffix = row['case_id'].split('__')[-1]
            row['variable_assignments']['source_reviewed_stop_reference'] = {
                'kind': 'world_setup',
                'value': suffix if suffix in VARIANTS else 'marked_reference'}
        write(path, doc)
    bindings_path = HERE / 'proposals/bindings.json'
    bindings = read(bindings_path)
    if not any(x['name'] == 'source_reviewed_stop_reference'
               for x in bindings['variable_parameters']):
        bindings['variable_parameters'].append({
            'name': 'source_reviewed_stop_reference', 'kind': 'world_setup',
            'range_or_domain': 'source-reviewed sign-only or absence-of-all-reference branch',
            'used_by_laws': [assigned['law_id']]})
    for variable in bindings['variable_parameters']:
        if variable['name'] == 'source_reviewed_stop_reference':
            variable['kind'] = 'world_setup'
    write(bindings_path, bindings)
    index_path = HERE / 'proposals/semantic-index.json'
    index = read(index_path)
    index['stages']['bindings']['sha256'] = sha(bindings_path)
    index['stages']['cases']['sha256'] = sha(HERE / 'proposals/canonical-cases.json')
    write(index_path, index)
    original_contract = read(HERE / 'selected-native/probe_1/measurement-contract.json')
    offline_manifest = read(HERE / 'conditional-stop/conditional-execution-manifest.json')
    entries = []
    for row, suffix, case_id, index in zip(offline_manifest['cases'], VARIANTS, ids, (5, 6)):
        contract = copy.deepcopy(original_contract)
        contract['case_id'] = case_id
        contract['requirements'].append({
            'disposition_index': index, 'requirement': assigned['law_id'],
            'source': 'NRS 484B.307(9)(b)', 'output_key': 'stop_reference',
            'method': 'measure_stop_reference', 'value_type': 'object',
            'kind': 'measured', 'inputs': ['native_samples.jsonl', 'road_geometry.json']})
        contract_path = HERE / 'conditional-stop' / suffix / 'measurement-contract.json'
        write(contract_path, contract)
        construction_path = HERE / 'conditional-stop' / row['construction']
        entries.append({
            'case_id': case_id, 'kind': 'delivery', 'id': 'primary',
            'construction': str(construction_path.relative_to(HERE)),
            'construction_sha256': sha(construction_path),
            'fixture_recipe': str((HERE / 'conditional-stop' / suffix / 'fixture-recipe.json').relative_to(REPO)),
            'measurement_contract': str(contract_path.relative_to(HERE)),
            'measurement_procedure': {'entrypoint': 'finalize.py',
                                      'output_schema': 'c111071-saved-finalizer-report-v1'},
            'candidate_risk': {'status': 'physical',
                               'reason': 'Imported sign or absent reference may change the achievable full-body stop'},
            'candidates': [{
                'id': 'fallback1',
                'construction': str((HERE / 'conditional-stop' / row['candidates'][0]['construction']).relative_to(HERE)),
                'construction_sha256': row['candidates'][0]['construction_sha256'],
                'trigger': {'source': 'original Native full-body approach readback',
                            'metric': 'initial reference distance and safe stop progress within 600 frames',
                            'failure_condition': 'primary spawn fails to reach source-reviewed boundary with enough stopping room'},
                'changed_knobs': ['motorcycle initial longitudinal spawn y -30 m to -28 m, preserving exact cell and capture contract'],
            }],
            'native_handoff': {'python_env_var': 'CARLA_PYTHON',
                               'host_env_var': 'CARLA_HOST', 'port_env_var': 'CARLA_PORT'},
        })
    manifest = {'format': 'worker-execution-manifest', 'assignment_id': HERE.name,
                'runtime_manifest_sha256': sha(REPO / 'runtime/SOURCE-MANIFEST.json'),
                'status': 'conditional_same_cell_cpu_in_progress', 'cases': entries}
    target = HERE / 'conditional-selected-manifest.json'
    write(target, manifest)
    print(json.dumps({'same_cell_eligible': True, 'selected_case_ids': ids,
                      'shadow_manifest_sha256': sha(target)}, sort_keys=True))


if __name__ == '__main__':
    run()
