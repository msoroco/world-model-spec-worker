"""Bind the compact-map candidate to an unselected offline manifest."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CASE = 'training__C150142__LVMC-11-52-030-A__motor_vehicle_driver__tour_bus_above'
SOURCE = ROOT / 'execution-manifest.json'
CONSTRUCTION = ROOT / 'current-compact-map-tour-bus-above-fallback3-construction.json'
DEST = ROOT / 'execution-manifest-compact-map-fallback3-offline-draft.json'

manifest = json.loads(SOURCE.read_text(encoding='utf-8'))
matches = [case for case in manifest['cases'] if case['case_id'] == CASE]
if len(matches) != 1:
    raise RuntimeError('Exact selected case changed')
candidates = [item for item in matches[0]['candidates'] if item['id'] == 'fallback3']
if len(candidates) != 1:
    raise RuntimeError('Exact fallback changed')
candidate = candidates[0]
candidate['construction'] = CONSTRUCTION.name
candidate['construction_sha256'] = hashlib.sha256(CONSTRUCTION.read_bytes()).hexdigest()
candidate.pop('compatibility', None)
candidate.pop('negative', None)
candidate.pop('offline', None)
DEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n', encoding='utf-8')
if DEST.stat().st_size > 2 * 1024 * 1024:
    raise RuntimeError('Draft manifest exceeds return cap')
print(json.dumps({'manifest': str(DEST), 'sha256': hashlib.sha256(DEST.read_bytes()).hexdigest(), 'construction_sha256': candidate['construction_sha256']}, sort_keys=True))
