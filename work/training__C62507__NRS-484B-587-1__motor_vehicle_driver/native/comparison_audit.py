"""Independent selected pair audit of two saved from-highway exit modes."""
import argparse
import json
from pathlib import Path

from exit_comparison import compare_facts
from exit_finalize import observation


def audit(indicated_root, outside_root):
    indicated_root, outside_root = Path(indicated_root), Path(outside_root)
    configs = [json.loads((root / 'config.json').read_text())
               for root in (indicated_root, outside_root)]
    expected = ('training__C62507__NRS-484B-587-1__motor_vehicle_driver__indicated_exit',
                'training__C62507__NRS-484B-587-1__motor_vehicle_driver__outside_exit')
    if tuple(item.get('case_id') for item in configs) != expected:
        raise ValueError('Selected exit comparison case identities differ')
    first = observation(indicated_root)
    second = observation(outside_root)
    contrast = compare_facts(first, second)
    return {'format': 'c62507-selected-exit-comparison-audit-v1',
            'case_ids': list(expected), 'passed': True,
            'source_kind': contrast['source_kind'],
            'fixed_source_paths': contrast['fixed_source_paths'],
            'indicated_exit_event': contrast['indicated_exit_event'],
            'outside_exit_event': contrast['outside_exit_event'],
            'original_physical_completion_verified': False,
            'legal_verdict_claimed': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--comparison', required=True)
    parser.add_argument('--indicated-attempt', required=True)
    parser.add_argument('--outside-attempt', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    if args.comparison != ('training__C62507__NRS-484B-587-1__motor_vehicle_driver'
                           '__exit_designation'):
        raise ValueError('Selected exit comparison identity differs')
    output = Path(args.output)
    if output.exists():
        raise ValueError('Use a fresh exit comparison audit output')
    output.write_text(json.dumps(audit(args.indicated_attempt,
                                       args.outside_attempt), indent=2) + '\n')
