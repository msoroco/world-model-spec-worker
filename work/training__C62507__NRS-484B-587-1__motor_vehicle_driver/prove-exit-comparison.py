"""Exercise selected exit pair audit on source-shaped diagnostic fixtures."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE / 'native'))
from comparison_audit import audit


def main():
    first = REPO / '.runtime-work/c62507-dec04/fixture-indicated'
    second = REPO / '.runtime-work/c62507-dec04/fixture-outside_exit'
    positive = audit(first, second)
    try:
        audit(second, first)
    except ValueError as error:
        reversed_rejection = str(error)
    else:
        raise AssertionError('Swapped exit pair accepted')
    path = second / 'device-content.txt'
    original = path.read_bytes()
    try:
        path.write_bytes(b'altered diagnostic content\n')
        try:
            audit(first, second)
        except ValueError as error:
            changed_content_rejection = str(error)
        else:
            raise AssertionError('Changed fixed device source accepted')
    finally:
        path.write_bytes(original)
    receipt = {'format': 'c62507-exit-comparison-proof-v1',
               'positive': positive,
               'swapped_pair_rejected': reversed_rejection,
               'changed_fixed_device_content_rejected': changed_content_rejection,
               'diagnostic_sha256': {mode: hashlib.sha256(
                   (HERE / ('diagnostic-' + mode + '.json')).read_bytes()).hexdigest()
                   for mode in ('indicated_exit', 'outside_exit')},
               'original_native_observed': False,
               'physical_or_legal_acceptance_claimed': False}
    (HERE / 'exit-comparison-audit-proof.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print('selected diagnostic exit comparison passed; swapped pair and changed fixed device rejected')


if __name__ == '__main__':
    main()
