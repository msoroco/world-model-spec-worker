"""Check selected diagnostic bindings without claiming public compatibility."""

import copy
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MANIFEST = HERE / 'execution-manifest.json'
CASE = HERE.name + '__tour_bus_above'
SIDECAR = HERE / 'current-preseal-transport-bindings.json'
TRANSPORT_SOURCES = (
    'actor-rle-transport.py',
    'capture-rle-transport.py',
    'native-frame-index-transport.py',
    'native-graph-bundle-transport.py',
    'expand-current-long-frame-map.py',
    'prove-current-long-native-source-coherence.py',
    'stage-current-long-saved-attempt.py',
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(manifest, sidecar=None):
    entries = [entry for entry in manifest['cases'] if entry['case_id'] == CASE]
    require(len(entries) == 1, 'Selected case missing')
    entry = entries[0]
    selected = {'primary'} | {item['id'] for item in entry['candidates']}
    bindings = entry.get('preseal_diagnostics')
    require(isinstance(bindings, list) and len(bindings) == 4,
            'Expected four selected preseal diagnostics')
    require({item['candidate_id'] for item in bindings} ==
            {'primary', 'fallback1', 'fallback2', 'fallback3'},
            'Selected candidates changed')
    sidecar = sidecar or json.loads(SIDECAR.read_text())
    require(sidecar.get('format') == 'c150142-preseal-transport-bindings-v1' and
            sidecar.get('case_id') == CASE and
            sidecar.get('official_public_compatibility_passed') is False and
            sidecar.get('selected_manifest_sha256') == sha(MANIFEST) and
            sidecar.get('candidate_receipts') ==
            {item['candidate_id']: item['receipt_sha256'] for item in bindings},
            'Preseal sidecar differs from selected diagnostics')
    transports = sidecar.get('transport_sources')
    require(isinstance(transports, dict) and
            set(transports) == set(TRANSPORT_SOURCES),
            'Preseal transport inventory changed')
    for source in TRANSPORT_SOURCES:
        require((HERE / source).is_file() and
                sha(HERE / source) == transports[source],
                'Preseal transport source changed: ' + source)
    for item in bindings:
        require(item['candidate_id'] in selected, 'Diagnostic candidate unselected')
        require(item['status'] == 'passed_diagnostic_only' and
                item['official_public_compatibility_passed'] is False,
                'Diagnostic cannot claim public compatibility')
        require(item['source_kind'] == 'synthetic_native_sample',
                'Diagnostic source kind changed')
        for name, digest in [('adapter', 'adapter_sha256'),
                             ('wrapper', 'wrapper_sha256'),
                             ('proof', 'proof_sha256')]:
            path = HERE / item[name]
            require(path.is_file() and sha(path) == item[digest],
                    'Bound diagnostic file changed: ' + name)
        proof = json.loads((HERE / item['proof']).read_text())
        require(proof['case_id'] == CASE and
                proof['candidate_id'] == item['candidate_id'] and
                proof['receipt_sha256'] == item['receipt_sha256'] and
                proof['adapter_sha256'] == item['adapter_sha256'] and
                proof['selected_measurements'] == item['selected_measurements'] and
                proof['negative_removed'] == item['negative_removed'] and
                proof['receipt_passed'] is True and
                proof['official_public_compatibility_passed'] is False,
                'Diagnostic proof differs from selected binding')
        require(proof['pinned_package_compatibility_sha256'] ==
                sha(REPO / 'runtime/scenario_pipeline/worker_exchange/package_compatibility.py'),
                'Diagnostic binds another pinned package checker')
    return bindings


def rejects(manifest):
    cases = []

    def changed(label, mutate):
        candidate = copy.deepcopy(manifest)
        mutate(next(entry for entry in candidate['cases'] if entry['case_id'] == CASE)
               ['preseal_diagnostics'])
        try:
            verify(candidate)
        except ValueError:
            cases.append(label)
        else:
            raise AssertionError('Mutation accepted: ' + label)

    changed('changed_proof_hash', lambda items: items[0].__setitem__('proof_sha256', '0' * 64))
    changed('changed_receipt_hash', lambda items: items[0].__setitem__('receipt_sha256', '0' * 64))
    changed('duplicate_candidate', lambda items: items[1].__setitem__('candidate_id', 'fallback1'))
    changed('false_public_claim', lambda items: items[0].__setitem__('official_public_compatibility_passed', True))
    changed('wrong_source_kind', lambda items: items[0].__setitem__('source_kind', 'original_native'))
    changed('missing_source', lambda items: items[0].__setitem__('proof', 'absent.json'))
    sidecar = json.loads(SIDECAR.read_text())
    for label, mutate in (
            ('changed_transport_hash', lambda s: s['transport_sources'].__setitem__(
                'actor-rle-transport.py', '0' * 64)),
            ('missing_transport', lambda s: s['transport_sources'].pop(
                'capture-rle-transport.py')),
            ('changed_candidate_receipt', lambda s: s['candidate_receipts'].__setitem__(
                'primary', '0' * 64))):
        candidate = copy.deepcopy(sidecar)
        mutate(candidate)
        try:
            verify(manifest, candidate)
        except ValueError:
            cases.append(label)
        else:
            raise AssertionError('Mutation accepted: ' + label)
    return cases


if __name__ == '__main__':
    document = json.loads(MANIFEST.read_text())
    bindings = verify(document)
    print(json.dumps({'status': 'passed', 'case_id': CASE,
                      'candidate_ids': sorted(item['candidate_id'] for item in bindings),
                      'rejected_mutations': rejects(document)}, sort_keys=True))
