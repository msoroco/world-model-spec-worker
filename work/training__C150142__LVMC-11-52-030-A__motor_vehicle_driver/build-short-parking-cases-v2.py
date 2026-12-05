"""Build short-capture drafts with conditional saved-duration measurement.

Outputs are diagnostic scratch under .runtime-work. The selected manifest is
untouched until the public and saved-delivery chains can be proved.
"""

import argparse
import hashlib
import json
from pathlib import Path


WORK = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_once(value, old, new):
    if value.count(old) != 1:
        raise ValueError('Expected one source expression: ' + old)
    return value.replace(old, new)


def build(output, case_name):
    case_id = WORK.name + '__' + case_name
    output = Path(output).resolve()
    if '.runtime-work' not in output.parts:
        raise ValueError('Draft destination must be under .runtime-work')
    output.mkdir(parents=True, exist_ok=True)
    proposal = json.loads((WORK / 'short-parking-history-proposal.json').read_text())
    source_manifest = json.loads((WORK / 'execution-manifest.json').read_text())
    source_case = next(c for c in source_manifest['cases'] if c['case_id'] == case_id)
    rows = [r for r in proposal['rows'] if r['case_id'] == case_id]
    if len(rows) != 4:
        raise ValueError('Expected four exact long parking candidates')
    entry = dict(source_case)
    candidates = []
    for row in rows:
        source = WORK / row['source_construction']
        if sha(source) != row['source_construction_sha256']:
            raise ValueError('Source construction changed')
        construction = json.loads(source.read_text())
        for item in construction['files']:
            name = item['path']
            if name == 'config.json':
                item['content'] = json.dumps(row['proposed_config'], indent=2) + '\n'
            elif name == 'exception_duration.py':
                content = item['content']
                content = replace_once(content,
                    '    intervals = duration * RATE_HZ\n',
                    "    assumption = case.get('parking_history_assumption')\n"
                    "    if not isinstance(assumption, dict) or not assumption.get('statement') or not assumption.get('conditions'):\n"
                    "        raise ValueError('Missing conditional prior parking history')\n"
                    "    prior = Decimal(str(assumption['prior_elapsed_s']))\n"
                    "    recorded = Decimal(str(case['recorded_stationary_duration_s']))\n"
                    "    if not prior.is_finite() or prior < 0 or not recorded.is_finite() or recorded <= 0 or prior + recorded != duration:\n"
                    "        raise ValueError('Assumed and recorded parking time differ from target')\n"
                    '    intervals = recorded * RATE_HZ\n')
                item['content'] = content
            elif name in ('runner.py', 'finalize_selected.py'):
                content = item['content']
                if name == 'runner.py':
                    content = replace_once(content,
                        "        'requested_stationary_duration_s': cfg['requested_stationary_duration_s']},",
                        "        'requested_stationary_duration_s': cfg['requested_stationary_duration_s'],\n"
                        "        'recorded_stationary_duration_s': cfg['recorded_stationary_duration_s'],\n"
                        "        'parking_history_assumption': cfg['parking_history_assumption']},")
                else:
                    content = replace_once(content,
                        "        'requested_stationary_duration_s':config.get('requested_stationary_duration_s')},",
                        "        'requested_stationary_duration_s':config.get('requested_stationary_duration_s'),\n"
                        "        'recorded_stationary_duration_s':config.get('recorded_stationary_duration_s'),\n"
                        "        'parking_history_assumption':config.get('parking_history_assumption')},")
                    content = replace_once(content,
                        "    expected_activity=config.get('activity_request')",
                        "    from worker_exchange.measurement_contract import parking_elapsed\n"
                        "    elapsed=parking_elapsed(config,exception['red_curb_stationary_duration_s'])\n"
                        "    boundary=('below' if elapsed['total_elapsed_s']<1800 else\n"
                        "              'at' if elapsed['total_elapsed_s']==1800 else 'above')\n"
                        "    expected_activity=config.get('activity_request')")
                    content = replace_once(content,
                        "        'measured_values':{'red_curb_stop_or_park_observed':red_occupancy(observation),",
                        "        'measured_values':{'conditional_parking_elapsed':elapsed,\n"
                        "                           'red_curb_stop_or_park_observed':red_occupancy(observation),")
                    content = replace_once(content,
                        "                 'measured':exception['duration_relative_to_30_minutes'],",
                        "                 'measured':boundary,")
                    content = replace_once(content,
                        "                 'method':'retained Native body and velocity interval at 20 Hz',",
                        "                 'method':'conditional assumed prior plus retained Native body and velocity interval at 20 Hz',")
                    content = replace_once(content,
                        "                 'matched':exception['duration_relative_to_30_minutes']==",
                        "                 'matched':boundary==")
                    content = replace_once(content,
                        "                 'cause_evidence':['native-raw-actors.jsonl',\n"
                        "                                   'native-map-readback.json']}],",
                        "                 'cause_evidence':['config.json','native-raw-actors.jsonl',\n"
                        "                                   'native-map-readback.json']}],")
                item['content'] = content
            elif name == 'tests/test_selected.py':
                item['content'] = replace_once(item['content'],
                                                "self.assertEqual(result['frames']," + str(row['source_config_frames']) + ")",
                                                "self.assertEqual(result['frames'],600)")
        relative = case_name + '/' + row['candidate_id'] + '/construction.json'
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(construction, indent=2) + '\n')
        if row['candidate_id'] == 'primary':
            entry['construction'] = relative
            entry['construction_sha256'] = sha(target)
        else:
            candidate = next(c for c in source_case['candidates']
                             if c['id'] == row['candidate_id'])
            candidate = dict(candidate, construction=relative,
                             construction_sha256=sha(target))
            candidates.append(candidate)
    entry['candidates'] = candidates
    manifest = dict(source_manifest, cases=[entry])
    manifest_path = output / 'draft-manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    return {'case_id': case_id, 'manifest': str(manifest_path),
            'manifest_sha256': sha(manifest_path),
            'candidate_count': 4, 'scope': 'conditional offline draft, unselected'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    parser.add_argument('--case', required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.case), sort_keys=True))
