"""Static package checks only; does not execute any returned implementation."""
import argparse
import json
import os
import sys
from pathlib import Path
root=Path(__file__).resolve().parent
private=(root/'.runtime-work').resolve()
configured=os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT')
output=(Path(configured).expanduser().resolve() if configured else private/'adapter'/'checker')
if output != private and private not in output.parents:
    raise ValueError('Worker output root must be under '+str(private))
os.environ['SCENARIO_PIPELINE_OUTPUT_ROOT']=str(output)
sys.path.insert(0, str(root / 'runtime' / 'scenario_pipeline'))
from worker_exchange.preparation import check

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--complete', action='store_true')
    parser.add_argument('--require-delivery-ready', action='store_true')
    parser.add_argument('--assignment', help='Check one exact assignment; batch coverage remains a separate final check')
    parser.add_argument('--updates', action='store_true', help='Inspect numbered update and pause state only')
    parser.add_argument('--build-queue', action='store_true', help='Generate queue only from strict-ready packages; optionally select --assignment')
    args = parser.parse_args()
    if args.build_queue:
        if args.updates or args.complete or args.require_delivery_ready:
            parser.error('--build-queue only combines with --assignment')
        from worker_exchange.ready_queue import generate
        result = generate(root, args.assignment)
        print(json.dumps(result, indent=2))
        raise SystemExit(1 if args.assignment and args.assignment in result['not_ready'] else 0)
    if args.updates:
        if args.complete or args.require_delivery_ready or args.assignment:
            parser.error('--updates cannot substitute for ordinary or strict readiness checking')
        from worker_exchange.updates import state
        print(json.dumps(state(Path(__file__).resolve().parent), indent=2))
        raise SystemExit(0)
    result = check(Path(__file__).resolve().parent, complete=args.complete or args.require_delivery_ready, require_ready=args.require_delivery_ready, assignment=args.assignment)
    print(json.dumps({'batch_id': result['batch_id'], 'reported': list(result['results']),
                      'static_checks_passed': True}, indent=2))
