"""Audit the exact unselected compact-map offline construction and its tests."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
CASE = 'training__C150142__LVMC-11-52-030-A__motor_vehicle_driver__tour_bus_above'
BASE = ROOT / 'current-runtime-runner-drafts/tour_bus_above/fallback3/construction.json'
DRAFT = ROOT / 'current-compact-map-tour-bus-above-fallback3-construction.json'
MANIFEST = ROOT / 'execution-manifest-compact-map-fallback3-offline-draft.json'
OFFLINE = REPO / '.runtime-work/c150142-compact-map-fallback3-offline'
DEST = ROOT / 'current-compact-map-fallback3-offline-proof.json'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

base = json.loads(BASE.read_text(encoding='utf-8'))
draft = json.loads(DRAFT.read_text(encoding='utf-8'))
manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
materialized = json.loads((OFFLINE / 'construction.json').read_text(encoding='utf-8'))
selection = json.loads((OFFLINE / 'candidate-selection.json').read_text(encoding='utf-8'))
log = (OFFLINE / 'offline.log').read_text(encoding='utf-8')
base_files = {item['path']: item['content'] for item in base['files']}
draft_files = {item['path']: item['content'] for item in draft['files']}
changed = sorted(path for path in base_files if base_files[path] != draft_files[path])
assert set(base_files) == set(draft_files)
assert changed == ['finalize_selected.py', 'measure_red_curb.py']
assert {key: value for key, value in base.items() if key != 'files'} == {key: value for key, value in draft.items() if key != 'files'}
assert materialized == draft
cases = [case for case in manifest['cases'] if case['case_id'] == CASE]
assert len(cases) == 1
candidates = [candidate for candidate in cases[0]['candidates'] if candidate['id'] == 'fallback3']
assert len(candidates) == 1
assert candidates[0]['construction'] == DRAFT.name
assert candidates[0]['construction_sha256'] == digest(DRAFT)
assert selection['case_id'] == CASE and selection['candidate_id'] == 'fallback3'
assert selection['construction_sha256'] == digest(DRAFT)
assert selection['manifest_sha256'] == digest(MANIFEST)
assert 'Ran 4 tests' in log and log.rstrip().endswith('OK')
proof = {
    'case_id': CASE,
    'candidate_id': 'fallback3',
    'scope': 'unselected compact-map construction; offline --check and four tests only',
    'selected_construction_sha256': digest(BASE),
    'draft_construction_sha256': digest(DRAFT),
    'draft_manifest_sha256': digest(MANIFEST),
    'offline_log_sha256': digest(OFFLINE / 'offline.log'),
    'changed_files': changed,
    'offline_tests_passed': 4,
    'readiness_claim': False,
}
DEST.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'proof': str(DEST.relative_to(REPO)), 'sha256': digest(DEST)}, sort_keys=True))
