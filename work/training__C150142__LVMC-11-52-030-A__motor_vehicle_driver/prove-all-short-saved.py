"""Rebuild synthetic saved-finalizer diagnostics for all short parking drafts."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


WORK = Path(__file__).resolve().parent
REPO = WORK.parents[1]
CANDIDATES = ('primary', 'fallback1', 'fallback2', 'fallback3')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_command(command, log, env):
    result = subprocess.run(command, cwd=REPO, env=env, text=True,
                            capture_output=True, timeout=300)
    log.write_text(result.stdout + result.stderr)
    return result


def run(output):
    output = Path(output).resolve()
    if REPO / '.runtime-work' not in output.parents:
        raise ValueError('Saved diagnostic output belongs under .runtime-work')
    if output.exists():
        raise ValueError('Use a fresh diagnostic output root')
    output.mkdir(parents=True)
    env = os.environ.copy()
    if REPO / '.runtime-work' not in Path(env.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '/')).resolve().parents:
        raise ValueError('Export SCENARIO_PIPELINE_OUTPUT_ROOT under .runtime-work')
    env['PYTHONPATH'] = os.pathsep.join((str(REPO / 'runtime/scenario_pipeline'),
                                        str(REPO / 'runtime/python'),
                                        env.get('PYTHONPATH', '')))
    source_code = (
        "import pathlib,runpy,sys; "
        "runpy.run_path('work/training__C150142__LVMC-11-52-030-A__motor_vehicle_driver/"
        "prove-tour-bus-saved-source.py')['source_rows'](pathlib.Path(sys.argv[1]).resolve())"
    )
    proposal = json.loads((WORK / 'short-parking-history-proposal.json').read_text())
    names = sorted({row['case_id'].removeprefix(WORK.name + '__')
                    for row in proposal['rows']})
    if len(names) != 16:
        raise ValueError('Expected 16 long parking cases')
    rows = []
    for name in names:
        case_id = WORK.name + '__' + name
        base = output / name
        base.mkdir(exist_ok=True, parents=True)
        source_manifest = base / 'draft/draft-manifest.json'
        built = run_command([sys.executable, '-B', str(WORK / 'build-short-parking-cases-v2.py'),
                             '--case', name, '--output', str(base / 'draft')],
                            base / 'build.log', env)
        if built.returncode:
            raise ValueError('Short construction build failed: ' + name)
        for candidate in CANDIDATES:
            generated = base / 'draft' / name / candidate / 'construction.json'
            returned = WORK / 'short-parking-history-drafts-v2' / name / candidate / 'construction.json'
            if sha(generated) != sha(returned):
                raise ValueError('Returned short construction changed: ' + name + '/' + candidate)
        case_rows = []
        for candidate in CANDIDATES:
            attempt = base / candidate
            selected_manifest = source_manifest
            commands = (
                ('materialize', [sys.executable, '-B', str(REPO / 'runtime.py'),
                                 'materialize', '--manifest', str(selected_manifest),
                                 '--case', case_id, '--candidate', candidate,
                                 '--output', str(attempt)]),
                ('source', [sys.executable, '-B', '-c', source_code, str(attempt)]),
                ('finalizer', [sys.executable, '-B', str(attempt / 'finalize_selected.py'),
                               '--attempt', str(attempt),
                               '--output', str(attempt / 'analysis-report.json')]),
            )
            for stage, command in commands:
                result = run_command(command, base / (candidate + '-' + stage + '.log'), env)
                if result.returncode:
                    raise ValueError(name + '/' + candidate + ' ' + stage +
                                     ' failed: ' + result.stderr[-500:])
            config = json.loads((attempt / 'config.json').read_text())
            result = json.loads((attempt / 'result.json').read_text())
            report = json.loads((attempt / 'analysis-report.json').read_text())
            elapsed = result['measured_values']['conditional_parking_elapsed']
            boundary = result['target_checks'][1]
            if (config['capture_frames'] != 600 or result['case_id'] != case_id
                    or elapsed['recorded_elapsed_s'] != 23.95
                    or abs(elapsed['total_elapsed_s'] - config['requested_stationary_duration_s']) > 1e-9
                    or boundary['measured'] != boundary['requested'] or not boundary['matched']
                    or boundary['physical_cause_confirmed'] is not False
                    or result['accepted'] is not False
                    or report['physical_acceptance_claimed'] is not False
                    or report['legal_verdict_claimed'] is not False):
                raise ValueError('Conditional saved result differs: ' + name + '/' + candidate)
            case_rows.append({
                'candidate_id': candidate,
                'construction_sha256': sha(source_manifest.parent / name / candidate / 'construction.json'),
                'result_sha256': sha(attempt / 'result.json'),
                'analysis_report_sha256': sha(attempt / 'analysis-report.json'),
                'actor_source_sha256': sha(attempt / 'native-raw-actors.jsonl'),
                'frame_map_sha256': sha(attempt / 'video_frames.jsonl'),
                'assumed_prior_s': elapsed['assumed_prior_s'],
                'recorded_elapsed_s': elapsed['recorded_elapsed_s'],
                'total_elapsed_s': elapsed['total_elapsed_s'],
                'conditional_boundary': boundary['measured'],
            })
        # A new attempt is essential: an already finalized attempt is rejected
        # before source validation, so it cannot serve as a missing-source test.
        attempt = output / name / 'missing-source'
        for stage, command in (
            ('negative-materialize', [sys.executable, '-B', str(REPO / 'runtime.py'),
                                      'materialize', '--manifest', str(source_manifest),
                                      '--case', case_id, '--candidate', 'primary',
                                      '--output', str(attempt)]),
            ('negative-source', [sys.executable, '-B', '-c', source_code, str(attempt)]),
        ):
            result = run_command(command, output / name / (stage + '.log'), env)
            if result.returncode:
                raise ValueError(name + ' ' + stage + ' failed')
        missing = ('native-passenger-inventory.jsonl' if name.endswith('no_loading')
                   else 'native-passenger-actors.jsonl')
        (attempt / missing).unlink()
        negative_log = output / name / 'missing-source-finalizer.log'
        negative = run_command([sys.executable, '-B', str(attempt / 'finalize_selected.py'),
                                '--attempt', str(attempt),
                                '--output', str(attempt / 'analysis-report.json')],
                               negative_log, env)
        if negative.returncode == 0 or 'Missing required source: ' + missing not in negative.stderr:
            raise ValueError('Missing saved source was accepted: ' + name)
        rows.append({'case_id': case_id, 'candidates': case_rows,
                     'missing_source': missing,
                     'negative_log_sha256': sha(negative_log)})
    return {'format': 'c150142-all-short-saved-diagnostic-v1',
            'scope': 'synthetic saved finalizer only; no public compatibility, decoded media or original Native claim',
            'case_count': len(rows), 'candidate_count': sum(len(row['candidates']) for row in rows),
            'missing_source_negatives': len(rows), 'rows': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    print(json.dumps(run(parser.parse_args().output), sort_keys=True))
