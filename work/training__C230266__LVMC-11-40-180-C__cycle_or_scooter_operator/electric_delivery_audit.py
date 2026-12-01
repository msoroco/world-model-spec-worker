"""Conditional original electric sidewalk delivery audit.

The six electric cases remain unselected until separately sourced Native assets
are available. This auditor extends the bicycle original-source audit without
changing its selected proof binding.
"""
import argparse
import json
from pathlib import Path

from delivery_audit import audit as base_audit, sha, source

HERE = Path(__file__).resolve().parent
PREFIX = HERE.name + '__'
SOURCES = ('native_asset', 'legal_class', 'device_type', 'motor_power')


def validate(attempt, case, review_name):
    attempt = Path(attempt).resolve()
    config = json.loads(source(attempt, 'config.json').read_text())
    result = json.loads(source(attempt, 'result.json').read_text())
    evidence_path = source(attempt, 'electric-device-evidence.json')
    evidence = json.loads(evidence_path.read_text())
    review = json.loads(source(attempt, review_name).read_text())
    plan = json.loads((HERE / 'electric-alternative-plan.json').read_text())
    selected = [row for row in plan['cases'] if row['case_id'] == case]
    if len(selected) != 1 or config.get('case_id') != case or not case.startswith(PREFIX):
        raise ValueError('Exact electric case absent from pending plan')
    if (config.get('device_class') != selected[0]['device_class'] or
            evidence.get('device_class_requested') != config['device_class'] or
            evidence.get('source_kind') != 'original_native_electric_device_binding' or
            evidence.get('blueprint_id') != config.get('source_bound_blueprint_id')):
        raise ValueError('Original electric class or blueprint binding differs')
    measured = result.get('measured_values', {})
    if (evidence.get('actor_id') != measured.get('rider_id') or
            result.get('electric_device_evidence', {}).get('blueprint_id') != evidence['blueprint_id'] or
            result.get('electric_device_evidence', {}).get('source_hashes') != evidence.get('source_hashes')):
        raise ValueError('Saved electric result differs from original actor binding')
    actors = [json.loads(line) for line in source(attempt, 'sidewalk-actors.jsonl').read_text().splitlines()]
    if len(actors) != 600 or any(row.get('rider_id') != evidence['actor_id'] or
            row.get('rider_device_blueprint') != evidence['blueprint_id'] for row in actors):
        raise ValueError('Original electric actor readback incomplete or changed')
    for prefix in SOURCES:
        path = Path(config.get(prefix + '_source', ''))
        expected = config.get(prefix + '_sha256')
        if (not path.is_file() or sha(path) != expected or
                evidence.get('source_hashes', {}).get(prefix) != expected):
            raise ValueError('Original electric source differs: ' + prefix)
    if (review.get('electric_device_evidence_sha256') != sha(evidence_path) or
            review.get('electric_asset_class_reviewed') is not True or
            review.get('electric_type_reviewed') is not True or
            review.get('electric_motor_power_reviewed') is not True):
        raise ValueError('Independent electric class/type/power review incomplete')
    if review.get('legal_verdict_claimed') is True:
        raise ValueError('Electric review cannot prelabel legal outcome')
    return {'case_id': case, 'electric_evidence_sha256': sha(evidence_path),
            'device_class': config['device_class'], 'blueprint_id': evidence['blueprint_id'],
            'source_hashes': evidence['source_hashes']}


def audit(args):
    binding = validate(args.attempt, args.case, args.review)
    proof = base_audit(args)
    proof['base_auditor_sha256'] = proof['auditor_sha256']
    proof['auditor_sha256'] = sha(Path(__file__).resolve())
    proof['electric_source_binding'] = binding
    proof['electric_source_reviewed'] = True
    Path(args.output).write_text(json.dumps(proof, indent=2) + '\n')
    return proof


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--attempt', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--review', default='independent-sidewalk-review.json')
    parser.add_argument('--trace', default='trace.jsonl')
    parser.add_argument('--video', default='raw.mkv')
    parser.add_argument('--job', default='unbound')
    parser.add_argument('--attempt-number', type=int, default=1)
    parser.add_argument('--recording-id', default='unbound')
    args = parser.parse_args()
    print(json.dumps(audit(args)))
