"""Keep explicitly preserved CPU completions valid while their code is unchanged."""
from pathlib import Path
from .common import read, sha, tree, digest, within


def preserved(repo, aid):
    repo = Path(repo)
    path = repo/'PREVIOUS_READINESS.json'
    if not path.is_file():
        return False
    record = read(path).get('completed_assignments', {}).get(aid)
    if not record or not record.get('package_sha256'):
        return False
    if digest(tree(repo/'work'/aid)) != record['package_sha256']:
        manifest = repo/'work'/aid/'execution-manifest.json'
        batch = repo/'batch.json'
        if manifest.is_file() and batch.is_file() and read(manifest).get('runtime_manifest_sha256') == read(batch)['runtime']['source_manifest_sha256']:
            return False
        raise ValueError('Previously completed package changed: '+aid+'; repair only this package under current checks')
    for name, checksum in record.get('dependencies', {}).items():
        if sha(within(repo, name)) != checksum:
            raise ValueError('Completed package dependency changed: '+name)
    return True


def commands(repo, aid):
    """Reuse completed command rows without changing authored scenarios or proofs."""
    repo = Path(repo)
    inventory = read(repo/'PREVIOUS_READINESS.json')
    if not preserved(repo, aid):
        raise ValueError('Package is not a preserved completion: '+aid)
    queue = read(repo/'work/_shared/gpu-queue.json')
    rows = []
    for source in queue['cases']:
        if source['assignment_id'] == aid:
            row = dict(source)
            row.pop('dispatchable', None)
            row.pop('status', None)
            row['order'] = len(rows)+1
            rows.append(row)
    comparisons = [row for row in queue.get('comparison_audit_commands', [])
                   if row['assignment_id'] == aid]
    result = dict(format='worker-ordered-gpu-queue', cases=rows,
                  comparison_audit_commands=comparisons)
    if digest(result) != inventory['completed_assignments'][aid]['commands_sha256']:
        raise ValueError('Completed command queue changed: '+aid)
    return result
