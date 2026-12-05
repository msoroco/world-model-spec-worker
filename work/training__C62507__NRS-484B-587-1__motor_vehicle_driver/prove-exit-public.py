"""Run source-bound public compatibility for every C62507 candidate."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MANIFEST = HERE / 'draft-execution-manifest.json'
SCRATCH = REPO / '.runtime-work/c62507-dec04'
DECODER = REPO / '.runtime-work/nrs-decoder/.lake/build/bin/adapterCheck'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    manifest = json.loads(MANIFEST.read_text())
    for entry in manifest['cases']:
        mode = entry['case_id'].rsplit('__', 1)[-1]
        for candidate, row in [('primary', entry)] + [
                (item['id'], item) for item in entry['candidates']]:
            if mode == 'indicated_exit' and candidate == 'primary':
                output = SCRATCH / 'compat-indicated-primary-v2'
            else:
                index = 1
                output = SCRATCH / ('compat-' + mode + '-' + candidate + '-' + str(index))
                while output.exists():
                    index += 1
                    output = SCRATCH / ('compat-' + mode + '-' + candidate + '-' + str(index))
                completed = subprocess.run([
                    sys.executable, '-B', str(REPO / 'runtime.py'),
                    'compatibility', '--manifest', str(MANIFEST),
                    '--case', entry['case_id'], '--candidate', candidate,
                    '--output', str(output), '--library', str(REPO / 'runtime/library'),
                    '--validator', str(DECODER)], cwd=REPO, capture_output=True,
                    text=True, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
                if completed.returncode:
                    print(completed.stderr[-2500:], flush=True)
                    raise RuntimeError(mode + ' ' + candidate + ' public compatibility failed')
            proof = HERE / 'proofs' / mode
            proof.mkdir(parents=True, exist_ok=True)
            receipt = proof / (candidate + '-compatibility.json')
            log = proof / (candidate + '-compatibility-analysis.log')
            negative = proof / (candidate + '-negative-analysis.log')
            for source, target in ((output / 'compatibility.json', receipt),
                                   (output / 'compatibility-analysis.log', log),
                                   (output / 'negative-analysis.log', negative)):
                shutil.copyfile(source, target)
            row['compatibility'] = {
                'receipt': str(receipt.relative_to(HERE)), 'sha256': sha(receipt),
                'log': str(log.relative_to(HERE)),
                'negative_log': str(negative.relative_to(HERE))}
            if candidate == 'primary':
                entry['negative'] = {'log': str(negative.relative_to(HERE)),
                                     'log_sha256': sha(negative)}
            MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')
            print(mode, candidate, 'public compatibility passed', flush=True)


if __name__ == '__main__':
    main()
