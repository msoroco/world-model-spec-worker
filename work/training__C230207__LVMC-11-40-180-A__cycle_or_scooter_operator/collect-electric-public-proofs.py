"""Retain compact receipts for four unselected synthetic electric diagnostics."""
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MINI = ROOT / '.runtime-work/c230207-electric-public-compat-mini'
DEST = HERE / 'electric-public-diagnostics'
SUFFIXES = (
    'electric_bicycle_walk_cycle', 'electric_bicycle_mounted_sidewalk',
    'electric_scooter_walk_cycle', 'electric_scooter_mounted_sidewalk',
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_text(source, destination):
    content = source.read_text().rstrip() + '\n'
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content)
    if destination.stat().st_size > 2 * 1024 * 1024:
        raise ValueError('Returned proof exceeds 2 MiB: ' + str(destination))
    return sha(destination)


def collect():
    manifest = MINI / 'work' / HERE.name / 'manifest.json'
    index = {'format': 'worker-synthetic-electric-public-diagnostic-index',
             'assignment_id': HERE.name,
             'synthetic_test_only': True,
             'selected_for_delivery': False,
             'physical_acceptance_claimed': False,
             'manifest_sha256': sha(manifest), 'cases': []}
    for suffix in SUFFIXES:
        case = HERE.name + '__' + suffix
        source = MINI / '.runtime-work' / suffix
        positive = MINI / '.runtime-work' / ('saved-source-only-' + suffix + '-output') / 'v0001'
        negative = MINI / '.runtime-work' / ('saved-negative-' + suffix + '-output') / 'v0001'
        compatibility = json.loads((source / 'compatibility.json').read_text())
        saved = json.loads((positive / 'processing.json').read_text())
        missing = json.loads((negative / 'processing.json').read_text())
        feedback = json.loads((negative / 'feedback.json').read_text())
        if not (compatibility['passed'] and saved['passed'] and missing['passed']
                and saved['recorded_only'] and missing['recorded_only']
                and not saved['missing_evidence'] and missing['missing_evidence']
                and not saved['physical_acceptance_claimed']
                and not missing['physical_acceptance_claimed']
                and case == compatibility['case_id'] == saved['case_id'] == missing['case_id']
                and feedback['classification'] == 'incomplete_or_unavailable_law_evidence'
                and 'Missing required source: restriction-context.json' in feedback['error']):
            raise ValueError('Incomplete positive/negative public diagnostic chain: ' + suffix)
        files = {
            'compatibility.json': source / 'compatibility.json',
            'compat-analysis.log': source / 'compatibility-analysis.log',
            'negative-analysis.log': source / 'negative-analysis.log',
            'saved-positive-processing.json': positive / 'processing.json',
            'saved-positive-analysis.log': positive / 'analysis.log',
            'saved-positive-final-decode.json': positive / 'final-decode.json',
            'saved-negative-processing.json': negative / 'processing.json',
            'saved-negative-feedback.json': negative / 'feedback.json',
            'saved-negative-analysis.log': negative / 'analysis.log',
        }
        outputs = {}
        for name, path in files.items():
            outputs[name] = copy_text(path, DEST / suffix / name)
        index['cases'].append({
            'case_id': case, 'construction_sha256': compatibility['construction_sha256'],
            'fixture_sha256': compatibility['fixture_sha256'],
            'fixture_source_count': len(compatibility['fixture_manifest']),
            'positive_saved_source_count': len(saved['original_source_hashes']),
            'negative_saved_source_count': len(missing['original_source_hashes']),
            'positive_compatibility_passed': True,
            'negative_compatibility_rejected_missing_context': True,
            'positive_saved_recorded_only_passed': True,
            'negative_saved_incomplete_evidence_classified': True,
            'receipt_sha256': outputs,
        })
    destination = DEST / 'index.json'
    destination.write_text(json.dumps(index, indent=2) + '\n')
    return {'index': str(destination.relative_to(ROOT)),
            'sha256': sha(destination), 'case_count': len(index['cases'])}


if __name__ == '__main__':
    print(json.dumps(collect(), sort_keys=True))
