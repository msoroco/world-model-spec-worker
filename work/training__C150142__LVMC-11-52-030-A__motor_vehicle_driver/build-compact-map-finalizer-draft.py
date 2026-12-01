"""Create an unselected fallback3 construction that accepts the exact compact frame map."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'current-runtime-runner-drafts/tour_bus_above/fallback3/construction.json'
DEST = ROOT / 'current-compact-map-tour-bus-above-fallback3-construction.json'
draft = json.loads(SOURCE.read_text())
seen = set()
for item in draft['files']:
    if item['path'] == 'measure_red_curb.py':
        before = "row.get('native_frame') == frame.get('native_frame') and\n                set(frame.get('views', [])) == VIEWS,"
        after = "row.get('native_frame') == frame.get('carla_frame') and\n                ('views' not in frame or set(frame['views']) == VIEWS),"
        if item['content'].count(before) != 1:
            raise RuntimeError('Red curb frame identity check changed')
        item['content'] = item['content'].replace(before, after)
        seen.add(item['path'])
    elif item['path'] == 'finalize_selected.py':
        before = "return all(set(row['views']) == VIEWS for row in frame_map)"
        after = "return all('views' not in row or set(row['views']) == VIEWS for row in frame_map)"
        if item['content'].count(before) != 1:
            raise RuntimeError('Footage join check changed')
        item['content'] = item['content'].replace(before, after)
        seen.add(item['path'])
if seen != {'measure_red_curb.py', 'finalize_selected.py'}:
    raise RuntimeError('Required finalizer files absent')
DEST.write_text(json.dumps(draft, indent=2, sort_keys=True) + '\n', encoding='utf-8')
if DEST.stat().st_size > 2 * 1024 * 1024:
    raise RuntimeError('Draft exceeds return cap')
print(json.dumps({'draft_sha256': hashlib.sha256(DEST.read_bytes()).hexdigest(), 'bytes': DEST.stat().st_size}, sort_keys=True))
