"""Exercise independent saved exit audit on bounded diagnostic inputs."""
import copy
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE / 'native'))
from delivery_audit import audit
from finalize import report


def prove(mode):
    folder = 'fixture-indicated' if mode == 'indicated_exit' else 'fixture-outside_exit'
    root = REPO / '.runtime-work/c62507-dec04' / folder
    if not root.is_dir():
        raise ValueError('Materialize diagnostic fixture under .runtime-work first: ' + mode)
    config = HERE / 'exit-candidate' / (mode + '-primary.json')
    (root / 'config.json').write_bytes(config.read_bytes())
    measured = report(root)
    positive = audit(root, measured)
    altered = copy.deepcopy(measured)
    altered['measurements']['exit_position']['value']['event']['within_indicated_exit'] = (
        not altered['measurements']['exit_position']['value']['event']['within_indicated_exit'])
    try:
        audit(root, altered)
    except ValueError as error:
        event_negative = str(error)
    else:
        raise AssertionError('Altered measured exit event accepted')
    path = root / 'device-authority.txt'
    source = path.read_bytes()
    try:
        path.unlink()
        try:
            audit(root, measured)
        except ValueError as error:
            source_negative = str(error)
        else:
            raise AssertionError('Missing original-shaped authority source accepted')
    finally:
        path.write_bytes(source)
    return {'positive': positive, 'changed_event_rejected': event_negative,
            'missing_authority_rejected': source_negative,
            'diagnostic_fixture_sha256': hashlib.sha256(
                (HERE / ('diagnostic-' + mode + '.json')).read_bytes()).hexdigest()}


def main():
    outcomes = {mode: prove(mode) for mode in ('indicated_exit', 'outside_exit')}
    receipt = {'format': 'c62507-exit-delivery-audit-proof-v1',
               'source_kind': 'synthetic_cpu', 'cases': outcomes,
               'original_native_observed': False,
               'official_authority_accepted': False,
               'physical_or_legal_acceptance_claimed': False}
    (HERE / 'exit-delivery-audit-proof.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print('two diagnostic exit audits passed; altered event and missing authority rejected')


if __name__ == '__main__':
    main()
