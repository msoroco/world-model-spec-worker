"""Reprove every selected case against the present manifest in private scratch."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
SCRATCH = REPO / '.runtime-work'
MANIFEST = ROOT / 'execution-manifest.json'
RETURNED = ROOT / 'selected-current'
VALIDATOR = SCRATCH / 'c102372-active-decoder/.lake/build/bin/adapterCheck'


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy(source: Path, target: Path) -> dict:
    if source.stat().st_size > 2 * 1024 * 1024:
        raise ValueError('Returned proof exceeds 2 MiB: ' + str(source))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return {'path': str(target.relative_to(ROOT)), 'sha256': digest(target)}


def run(args: list[str], log: Path) -> None:
    env = dict(os.environ)
    env['SCENARIO_PIPELINE_OUTPUT_ROOT'] = str(SCRATCH / 'c104538-refresh-output')
    env['TMPDIR'] = str(SCRATCH)
    env['MPLCONFIGDIR'] = str(SCRATCH / 'c104538-refresh-mpl')
    with log.open('w') as stream:
        process = subprocess.run([str(REPO / '.venv-cpu/bin/python'),
                                  str(REPO / 'runtime.py'), *args], cwd=REPO,
                                 env=env, stdout=stream, stderr=subprocess.STDOUT)
    if process.returncode:
        raise ValueError('Current selected replay failed: ' + ' '.join(args) +
                         '\n' + log.read_text()[-3000:])


def main() -> None:
    if not VALIDATOR.is_file():
        raise ValueError('Pinned CPU validator is absent')
    manifest_hash = digest(MANIFEST)
    entries = json.loads(MANIFEST.read_text())['cases']
    index = {'format': 'worker-selected-current-manifest-replay',
             'assignment_id': ROOT.name, 'manifest_sha256': manifest_hash,
             'runtime_source_sha256': digest(REPO / 'runtime/SOURCE-MANIFEST.json'),
             'original_capture_executed': False,
             'physical_or_legal_acceptance_claimed': False, 'cases': []}
    for entry in entries:
        suffix = entry['case_id'].rsplit('__', 1)[-1]
        case = {'case_id': entry['case_id'], 'candidates': []}
        for candidate in ('primary', 'fallback1'):
            scratch = SCRATCH / ('c104538-refresh-' + suffix + '-' + candidate)
            saved = SCRATCH / ('c104538-refresh-saved-' + suffix + '-' + candidate)
            stale = False
            if scratch.exists():
                selection_path = scratch / 'candidate-selection.json'
                stale = (not selection_path.is_file() or
                         json.loads(selection_path.read_text()).get('manifest_sha256') != manifest_hash)
            if scratch.exists() and (stale or not (scratch / 'compatibility.json').is_file()):
                shutil.rmtree(scratch)
            if stale and saved.exists():
                shutil.rmtree(saved)
            if not scratch.exists():
                log = SCRATCH / ('c104538-refresh-' + suffix + '-' + candidate + '.log')
                run(['compatibility', '--manifest', str(MANIFEST), '--case', entry['case_id'],
                     '--candidate', candidate, '--output', str(scratch),
                     '--library', str(REPO / 'runtime/library'),
                     '--validator', str(VALIDATOR)], log)
            selection = json.loads((scratch / 'candidate-selection.json').read_text())
            compatibility = json.loads((scratch / 'compatibility.json').read_text())
            if (selection.get('manifest_sha256') != manifest_hash or
                    selection.get('candidate_id') != candidate or
                    compatibility.get('passed') is not True or
                    compatibility.get('negative_removed') != 'rider_native_samples.jsonl'):
                raise ValueError('Current manifest or missing-source proof differs: ' + suffix)
            if saved.exists() and not (saved / 'v0001/processing.json').is_file():
                shutil.rmtree(saved)
            if not saved.exists():
                log = SCRATCH / ('c104538-refresh-saved-' + suffix + '-' + candidate + '.log')
                run(['process-saved', '--manifest', str(MANIFEST),
                     '--case', entry['case_id'], '--attempt', str(scratch),
                     '--output', str(saved), '--library', str(REPO / 'runtime/library'),
                     '--validator', str(VALIDATOR)], log)
            processing = json.loads((saved / 'v0001/processing.json').read_text())
            if (processing.get('passed') is not True or
                    processing.get('recorded_only') is not True or
                    processing.get('originals_preserved') is not True or
                    processing.get('candidate_id') != candidate or
                    processing.get('timestamp_joins', {}).get('frames') != 600):
                raise ValueError('Selected saved processing differs: ' + suffix)
            target = RETURNED / suffix / candidate
            copied = {name: copy(scratch / name, target / returned) for name, returned in
                      (('compatibility.json', 'compatibility.json'),
                       ('candidate-selection.json', 'candidate-selection.json'),
                       ('compatibility-analysis.log', 'analysis.log'),
                       ('negative-analysis.log', 'negative-analysis.log'))}
            copied['processing.json'] = copy(saved / 'v0001/processing.json',
                                              target / 'processing.json')
            copied['saved-analysis.log'] = copy(saved / 'v0001/analysis.log',
                                                target / 'saved-analysis.log')
            copied['final-decode.json'] = copy(saved / 'v0001/final-decode.json',
                                               target / 'final-decode.json')
            case['candidates'].append({'candidate_id': candidate,
                                       'construction_sha256': selection['construction_sha256'],
                                       'compatibility_checks': compatibility['checks'],
                                       'negative_error_contains': compatibility['negative_error_contains'],
                                       'saved_recorded_only': True, 'saved_frames': 600,
                                       'files': copied})
            print(suffix, candidate, 'compatibility and saved processing passed', flush=True)
        index['cases'].append(case)
    index['case_count'] = len(index['cases'])
    index['candidate_count'] = sum(len(c['candidates']) for c in index['cases'])
    path = RETURNED / 'index.json'
    path.write_text(json.dumps(index, indent=2) + '\n')
    print('index_sha256', digest(path), flush=True)


if __name__ == '__main__':
    main()
