"""Generate dispatch instructions solely from packages passing strict readiness."""
from pathlib import Path
from .common import read, sha, tree, digest, within
from .branch_coverage import assignments
from .delivery_handoff import validate_queue


def command_rows(repo, aid):
    folder = Path(repo)/'work'/aid
    manifest = read(folder/'execution-manifest.json')
    plan = read(folder/'case-plan.json')
    rows = []
    for entry in manifest['cases']:
        commands = entry.get('gpu_commands')
        if not isinstance(commands, dict):
            raise ValueError('Missing gpu_commands in exact manifest case: '+entry['case_id'])
        row = dict(commands, assignment_id=aid, case_id=entry['case_id'], order=len(rows)+1)
        if row.get('dispatchable') is False:
            raise ValueError('GPU-ready commands cannot be marked nondispatchable')
        row.pop('status', None)
        row.pop('dispatchable', None)
        rows.append(row)
    comparisons = []
    for comparison in plan['comparisons']:
        command = comparison.get('gpu_audit_command')
        if not isinstance(command, str) or not command.strip():
            raise ValueError('Missing original-attempt comparison command: '+comparison['comparison_id'])
        comparisons.append(dict(assignment_id=aid, comparison_id=comparison['comparison_id'], command=command))
    queue = dict(format='worker-ordered-gpu-queue', cases=rows, comparison_audit_commands=comparisons)
    validate_queue(repo, {aid: {}}, queue=queue, require_integration=False)
    return queue


def fingerprint(repo, aid):
    repo = Path(repo)
    import shlex
    folder = repo/'work'/aid
    references = {}
    def reference(name):
        if isinstance(name, str):
            references[name] = sha(within(repo, name))
    plan = read(folder/'case-plan.json')
    for source in plan.get('sources', []):
        reference(source.get('path'))
    manifest_path = folder/'execution-manifest.json'
    if manifest_path.exists():
        for entry in read(manifest_path).get('cases', []):
            for selected in [entry, *entry.get('candidates', [])]:
                for file in read(within(folder, selected['construction'])).get('files', []):
                    if file.get('source'):
                        reference(file['source'])
            commands = entry.get('gpu_commands', {})
            if not isinstance(commands, dict) or not isinstance(commands.get('candidate_commands', {}), dict):
                raise ValueError('Malformed exact GPU commands')
            for command in [*commands.values(), *commands.get('candidate_commands', {}).values()]:
                if not isinstance(command, str):
                    continue
                for token in shlex.split(command):
                    name = token.split('=', 1)[-1]
                    if not name.startswith('/') and name.endswith(('.py', '.sh')) and '$' not in name:
                        candidate = within(repo, name)
                        if candidate.is_file():
                            reference(name)
    return digest({'batch': sha(repo/'batch.json'), 'files': tree(folder), 'referenced_sources': references})


def generate(repo, assignment=None):
    """Do not rewrite result statuses. Only strict gate passes enter the queue."""
    from .preparation import check
    repo = Path(repo)
    batch = read(repo/'batch.json')
    items = assignments(repo, batch)
    if assignment is not None and assignment not in items:
        raise ValueError('Unknown assignment: '+assignment)
    path = repo/'work/_shared/gpu-queue.json'
    previous = read(path) if path.exists() else {}
    checked = {}
    queues = {}
    failures = {}
    prior = previous.get('checked_assignments', {}) if previous.get('generated_by') == 'strict-package-readiness' else {}
    for aid in sorted(items):
        result_path = repo/'work'/aid/'result.json'
        result = read(result_path) if result_path.exists() else {}
        if result.get('status') != 'ready':
            failures[aid] = result.get('reason', 'Package not claimed ready')
            continue
        try:
            signature = fingerprint(repo, aid)
            if not (assignment is not None and aid != assignment and prior.get(aid) == signature):
                if assignment is not None and aid != assignment:
                    failures[aid] = 'Not yet checked or package changed; run --assignment '+aid
                    continue
                check(repo, complete=True, require_ready=True, assignment=aid)
            if result.get('readiness_kind') == 'existing_evidence':
                checked[aid] = signature
                continue
            queues[aid] = command_rows(repo, aid)
            if fingerprint(repo, aid) != signature:
                queues.pop(aid)
                raise ValueError('Package changed during readiness check; finish checkpoint and retry')
            checked[aid] = signature
        except (ValueError, OSError, KeyError, TypeError) as error:
            failures[aid] = str(error)
    rows = []
    comparisons = []
    for aid in sorted(queues):
        rows.extend(queues[aid]['cases'])
        comparisons.extend(queues[aid]['comparison_audit_commands'])
    for order, row in enumerate(rows, 1):
        row['order'] = order
    queue = dict(format='worker-ordered-gpu-queue', generated_by='strict-package-readiness',
                 checked_assignments=checked, not_ready=failures, cases=rows,
                 comparison_audit_commands=comparisons)
    # All rows and their authored commands passed the same shared validator.
    path.parent.mkdir(parents=True, exist_ok=True)
    import os, tempfile
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.gpu-queue-')
    os.close(fd)
    temporary = Path(name)
    try:
        import json
        temporary.write_text(json.dumps(queue, separators=(',', ':'))+'\n')
        if temporary.stat().st_size > 5 * 1024 * 1024:
            raise ValueError('Generated GPU queue exceeds the 5 MiB contract; shorten repeated command text')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return {'checked_assignments': len(checked), 'runnable_cases': len(rows),
            'not_ready': failures, 'queue_sha256': sha(path)}


def validate_generated(repo):
    queue = read(Path(repo)/'work/_shared/gpu-queue.json')
    if queue.get('generated_by') != 'strict-package-readiness':
        raise ValueError('Generate the GPU queue with worker_check.py --build-queue')
    items = assignments(repo, read(Path(repo)/'batch.json'))
    expected_rows = []
    expected_comparisons = []
    expected = set()
    for aid, signature in sorted(queue.get('checked_assignments', {}).items()):
        from .preparation import check
        check(repo, complete=True, require_ready=True, assignment=aid)
        if aid not in items or fingerprint(repo, aid) != signature:
            raise ValueError('Changed checked GPU package: '+aid)
        result = read(Path(repo)/'work'/aid/'result.json')
        if result.get('status') != 'ready':
            raise ValueError('Queued package is no longer ready: '+aid)
        if result.get('readiness_kind') != 'existing_evidence':
            authored = command_rows(repo, aid)
            expected_rows.extend(authored['cases'])
            expected_comparisons.extend(authored['comparison_audit_commands'])
            expected.update((aid, row['case_id']) for row in authored['cases'])
    for order, row in enumerate(expected_rows, 1):
        row['order'] = order
    if queue.get('cases') != expected_rows or queue.get('comparison_audit_commands') != expected_comparisons:
        raise ValueError('Generated queue commands differ from checked manifests')
    actual = [(row.get('assignment_id'), row.get('case_id')) for row in queue.get('cases', [])]
    if len(actual) != len(set(actual)) or set(actual) != expected:
        raise ValueError('Generated queue membership differs from checked packages')
    for row in queue.get('cases', []):
        if row.get('dispatchable') is False:
            raise ValueError('Generated GPU queue contains a nondispatchable row')
    return True
