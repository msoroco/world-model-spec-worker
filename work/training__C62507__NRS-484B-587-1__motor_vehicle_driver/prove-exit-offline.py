"""Run exact public offline preflight for all eight C62507 constructions."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MANIFEST = HERE / 'draft-execution-manifest.json'
SCRATCH = REPO / '.runtime-work/c62507-dec04'


def main():
    manifest = json.loads(MANIFEST.read_text())
    for entry in manifest['cases']:
        mode = entry['case_id'].rsplit('__', 1)[-1]
        for candidate, row in [('primary', entry)] + [
                (item['id'], item) for item in entry['candidates']]:
            index = 1
            output = SCRATCH / ('offline-' + mode + '-' + candidate + '-' + str(index))
            while output.exists():
                index += 1
                output = SCRATCH / ('offline-' + mode + '-' + candidate + '-' + str(index))
            subprocess.run([sys.executable, '-B', str(REPO / 'runtime.py'),
                            'offline', '--manifest', str(MANIFEST), '--case',
                            entry['case_id'], '--candidate', candidate,
                            '--output', str(output)], cwd=REPO, check=True,
                           capture_output=True, text=True,
                           env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
            log = HERE / 'proofs' / mode / (candidate + '-offline.log')
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text((output / 'offline.log').read_text().rstrip() + '\n')
            row['offline'] = {
                'exit_code': 0, 'construction_sha256': row['construction_sha256'],
                'command': 'runtime.py offline --case ' + entry['case_id'] +
                           ' --candidate ' + candidate,
                'log': str(log.relative_to(HERE)),
                'log_sha256': hashlib.sha256(log.read_bytes()).hexdigest()}
            print(mode, candidate, 'offline passed', flush=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
