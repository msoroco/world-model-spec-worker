"""Construct a bounded 20 Hz synthetic long frame map for source transport testing."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEST = ROOT / 'current-compact-long-video-frames.jsonl'
COUNT = 36122
LIMIT = 2 * 1024 * 1024
with DEST.open('w', encoding='utf-8', newline='\n') as stream:
    for frame in range(COUNT):
        row = {'video_frame': frame, 'carla_frame': frame, 'time_s': round(frame / 20, 2)}
        stream.write(json.dumps(row, separators=(',', ':')) + '\n')
size = DEST.stat().st_size
if size > LIMIT:
    raise RuntimeError(f'frame map exceeds returned-file limit: {size}')
with DEST.open(encoding='utf-8') as stream:
    for index, line in enumerate(stream):
        row = json.loads(line)
        assert row['video_frame'] == row['carla_frame'] == index
        assert abs(row['time_s'] - index / 20) < 1e-9
    assert index + 1 == COUNT
print(json.dumps({'path': str(DEST), 'bytes': size, 'frames': COUNT,
                  'sha256': hashlib.sha256(DEST.read_bytes()).hexdigest()}, sort_keys=True))
