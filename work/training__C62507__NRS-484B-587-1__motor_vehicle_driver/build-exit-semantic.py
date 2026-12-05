"""Author exact C62507 exit semantic stages for local review."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSIGNMENT = json.loads((HERE / 'assignment.json').read_text())
AID = HERE.name
LAW = ASSIGNMENT['law_id']
ACTOR = ASSIGNMENT['actor']
TEXT = ASSIGNMENT['law']['text']
TEMPLATE = LAW + '@' + ACTOR


def write(name, value):
    path = HERE / 'proposals' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n')
    return {'path': str(path.relative_to(HERE)),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    refs = {}
    relevance = {'cell_id': 'C62507', 'actor': ACTOR, 'status': 'draft',
        'relevant_laws': [{'law_id': LAW, 'quote': TEXT, 'applies_to': [ACTOR],
            'relevance_type': 'specific_match', 'confidence': 'low',
            'notes': 'Grounded exit_road cell supplies the from-highway branch; original controlled-access and official-device authority require review.'}],
        'borderline_excluded': []}
    refs['relevance_batch'] = write('relevance-batch.json', relevance)
    refs['relevance'] = write('relevance.json', relevance)
    judgments = [
        {'phrase': 'controlled-access highway',
         'note': 'Original public-authority access determination and highway boundary require independent sources.'},
        {'phrase': 'official traffic-control devices are erected giving notice',
         'note': 'Original official device authority, content, erection and indicated exit extent require separate review.'},
        {'phrase': 'onto or from',
         'note': 'This supplement measures the from-highway exit; original C228131 retains the onto-highway entry comparison.'}]
    template = {'template_id': TEMPLATE, 'law_id': LAW, 'actor': ACTOR,
        'status': 'draft', 'quote': TEXT,
        'structure': {
            'activation': {'description': 'Motor vehicle leaves a source-established controlled-access highway under erected official-device notice.',
                'source_clause': 'When official traffic-control devices are erected giving notice thereof'},
            'obligation': {'description': 'Review original exit point against source-indicated exits; the companion original assignment addresses entry.',
                'type': 'must_not',
                'source_clause': 'shall not drive a vehicle onto or from any controlled-access highway except at those entrances and exits which are indicated by such devices',
                'numeric_conditions': []},
            'exceptions': [],
            'timing': {'description': 'Retain original body trajectory across the from-highway exit point; no invented statutory distance or time cutoff.'},
            'judgment_calls_needed': judgments},
        'parameter_refs': [
            {'name': 'controlled_access_and_device_context', 'kind': 'world_setup',
             'range_or_domain': 'independently reviewed access authority and official device sources'},
            {'name': 'requested_crossing_x_m', 'kind': 'controller',
             'range_or_domain': '0 or 60 m relative to sourced indicated exit'},
            {'name': 'measured_exit_point', 'kind': 'subject_behavior',
             'range_or_domain': 'original body/frame from-highway exit event'}]}
    refs['template'] = write('template.json', template)
    observations = []
    for index, (judgment, name) in enumerate(zip(
            judgments, ('st.controlled_access', 'dev.regulatory_sign', 'kin.position')), 1):
        requirement = {'observables': [{'name': name, 'unit': 'structured',
            'description': 'Original source-joined observation of ' + name}],
            'context_inputs': [], 'sweep_dimensions': [], 'landmarks': [],
            'recording_needs': [{'name': name, 'unit': 'structured',
                'description': 'Retain original source and independent review for ' + name}],
            'limitations': ['Synthetic context exercises software joins; original authority, motion and legal outcome remain open.']}
        observations.append(write('judgment-' + str(index) + '.json', {
            'template_id': TEMPLATE, 'phrase': judgment['phrase'],
            'note': judgment['note'], 'status': 'draft',
            'observable_requirements': requirement}))
    refs['judgment_observables'] = observations
    binding = {'cell_id': 'C62507', 'actor': ACTOR, 'status': 'draft',
        'established_contexts': [],
        'law_refs': [{'template_id': TEMPLATE, 'binding_kind': 'direct'}],
        'context_refs': [],
        'fixed_parameters': [{'name': 'authored_highway_exit_context',
            'value': 'same controlled highway, frontage, indicated exit, candidate device and four camera profile in both exit modes',
            'rationale': 'Grounded exit_road cell; original official authority and Native connectivity remain for review.'}],
        'variable_parameters': [
            {'name': 'measured_exit_point', 'kind': 'subject_behavior',
             'range_or_domain': 'original body exit location', 'used_by_laws': [LAW]},
            {'name': 'requested_crossing_x_m', 'kind': 'controller',
             'range_or_domain': '0 or 60 m crossing request', 'used_by_laws': [LAW]},
            {'name': 'controlled_access_and_device_context', 'kind': 'world_setup',
             'range_or_domain': 'separate original access and device reviews',
             'used_by_laws': [LAW]}]}
    refs['bindings'] = write('bindings.json', binding)
    cases = json.loads((HERE / 'proposals/cases.json').read_text())
    cases['status'] = 'draft'
    cases['sweep_specs'] = [{'sweep_id': 'exit-authority-review',
        'target_law_id': LAW, 'judgment_refs': judgments, 'status': 'incomplete',
        'rationale': 'Source-shaped exit diagnostics preserve the exit point while original highway and device authority remain for review.',
        'missing_inputs': ['Original controlled-access designation, authority and installed official-device sources.']}]
    baseline = {'case_id': AID + '__baseline', 'target_law_id': None,
        'target_type': 'baseline',
        'rationale': 'Observe the authored controlled-access road and exit device without a selected exit target.',
        'variable_assignments': {
            'measured_exit_point': {'kind': 'subject_behavior', 'value': None},
            'requested_crossing_x_m': {'kind': 'controller', 'value': None},
            'controlled_access_and_device_context': {'kind': 'world_setup',
                                                       'value': 'review_pending'}},
        'unresolved_judgment_calls': [item['phrase'] for item in judgments],
        'recording_description': cases['cases'][0]['recording_description']}
    cases['cases'] = [baseline] + [case for case in cases['cases']
                                   if case['target_type'] != 'baseline']
    for case in cases['cases']:
        if case['target_type'] == 'baseline':
            continue
        mode = case['case_id'].rsplit('__', 1)[-1]
        case['paired_probe_id'] = 'controlled_exit_pair'
        case['deliberate_differences'] = ['requested_crossing_x_m']
        case['probe'] = {'primary_variable': 'measured_exit_point',
            'comparison_or_standard': 'original source-reviewed indicated exit extent',
            'target_value_or_branch': mode}
    refs['cases'] = write('cases.json', cases)
    write('semantic-index.json', {'format': 'worker-semantic-delivery',
        'assignment_id': AID, 'stages': refs})


if __name__ == '__main__':
    main()
