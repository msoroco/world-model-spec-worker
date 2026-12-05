"""Test exact selected delivery audit positives and altered-event negatives."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / '.runtime-work/c62507-dec04'
SCRIPT = HERE / 'native/delivery_audit.py'
MANIFEST = HERE / 'execution-manifest.json'
sys.path.insert(0, str(HERE / 'native'))
from finalize import report


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(command, log):
    result = subprocess.run(command, cwd=REPO, capture_output=True, text=True,
                            env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text((result.stdout + result.stderr).rstrip() + '\n')
    return result.returncode


def main():
    manifest = json.loads(MANIFEST.read_text())
    for entry in manifest['cases']:
        case = entry['case_id']
        mode = case.rsplit('__', 1)[-1]
        fixture = SCRATCH / ('fixture-indicated' if mode == 'indicated_exit'
                             else 'fixture-outside_exit')
        (fixture / 'config.json').write_text((HERE / 'exit-candidate' /
                                              (mode + '-primary.json')).read_text())
        report_path = SCRATCH / ('delivery-report-' + mode + '.json')
        observed = report(fixture)
        report_path.write_text(json.dumps(observed, indent=2) + '\n')
        command = [sys.executable, '-B', str(SCRIPT), '--case', case,
                   '--attempt', str(fixture), '--analysis-report', str(report_path)]
        positive = HERE / 'proofs' / mode / 'delivery-positive.log'
        if run(command, positive):
            raise RuntimeError('Positive exit delivery audit failed: ' + mode)
        changed = copy.deepcopy(observed)
        event = changed['measurements']['exit_position']['value']['event']
        event['within_indicated_exit'] = not event['within_indicated_exit']
        changed_path = SCRATCH / ('delivery-altered-' + mode + '.json')
        changed_path.write_text(json.dumps(changed, indent=2) + '\n')
        negative_command = [sys.executable, '-B', str(SCRIPT), '--case', case,
                            '--attempt', str(fixture), '--analysis-report', str(changed_path)]
        negative = HERE / 'proofs' / mode / 'delivery-negative.log'
        negative_exit = run(negative_command, negative)
        expected = 'Exit audit measured event differs'
        if negative_exit == 0 or expected not in negative.read_text():
            raise RuntimeError('Altered exit event was not rejected: ' + mode)
        entry['delivery_acceptance'] = {
            'case_id': case, 'sets': ['full-train'],
            'checks': ['native_source', 'all_participants', 'time_join',
                       'full_video_decode', 'actual_pixels', 'physical_completion'],
            'script': str(SCRIPT.relative_to(HERE)),
            'script_sha256': sha(SCRIPT),
            'command': ' '.join(command), 'test_exit_code': 0,
            'test_log': str(positive.relative_to(HERE)),
            'test_log_sha256': sha(positive),
            'negative_command': ' '.join(negative_command),
            'negative_exit_code': negative_exit,
            'negative_expected_error': expected,
            'negative_log': str(negative.relative_to(HERE)),
            'negative_log_sha256': sha(negative)}
        print(mode, 'delivery positive/negative passed', flush=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
