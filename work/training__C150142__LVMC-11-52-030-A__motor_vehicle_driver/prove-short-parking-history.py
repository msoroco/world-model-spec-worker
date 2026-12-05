"""Propose bounded captures for the selected long parking cases.

The proposal keeps the authored thirty-minute target separate from the 20 Hz
recording and does not replace the selected construction or its source hashes.
"""

import hashlib
import json
from pathlib import Path
import sys


WORK = Path(__file__).resolve().parent
REPO = WORK.parents[1]
sys.path.insert(0, str(REPO / 'runtime/scenario_pipeline'))
from worker_exchange.measurement_contract import parking_elapsed


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def build():
    manifest_path = WORK / 'execution-manifest.json'
    manifest = json.loads(manifest_path.read_text())
    rows = []
    for case in manifest['cases']:
        candidates = [('primary', case['construction'])]
        candidates += [(row['id'], row['construction'])
                       for row in case['candidates']]
        for candidate_id, relative in candidates:
            construction_path = WORK / relative
            construction = json.loads(construction_path.read_text())
            config = json.loads(next(f['content'] for f in construction['files']
                                     if f['path'] == 'config.json'))
            if config['frames'] <= 600:
                continue
            require(config['rate_hz'] == 20, 'Unexpected frame rate')
            require(config['requested_approach_frames'] == 120,
                    'Unexpected approach interval')
            target = config['requested_stationary_duration_s']
            recorded = 479 / 20
            prior = round(target - recorded, 2)
            assumption = {
                'prior_elapsed_s': prior,
                'statement': 'The same actor is assumed to have remained parked at the same red curb before the recorded interval; this interval is not observed footage.',
                'conditions': [
                    'The same vehicle and curb location persisted throughout the assumed interval.',
                    'No movement interrupted parking before the 600-frame recording.',
                    'The assumption must be independently reviewed before any physical or legal conclusion.',
                ],
            }
            proposed = dict(config, frames=600, capture_frames=600,
                            stationary_frames=480, duration_s=30,
                            recorded_stationary_duration_s=recorded,
                            parking_history_assumption=assumption)
            measured = parking_elapsed(proposed, recorded)
            require(abs(measured['total_elapsed_s'] - target) < 1e-9,
                    'Boundary target changed')
            require(measured['assumed_prior_s'] == prior and
                    measured['recorded_elapsed_s'] == recorded and
                    measured['basis'] == 'conditional_on_authored_prior_parking',
                    'Assumed and recorded duration conflated')
            require(config['frames'] > proposed['frames'] and
                    config['case_id'] == case['case_id'] and
                    config['candidate_id'] == candidate_id,
                    'Source construction mismatch')
            rows.append({
                'case_id': case['case_id'], 'candidate_id': candidate_id,
                'source_construction': relative,
                'source_construction_sha256': sha(construction_path),
                'source_config_frames': config['frames'],
                'proposed_config': proposed,
                'elapsed': measured,
            })
    require(len(rows) == 64, 'Expected 16 long cases with four candidates each')
    sample = rows[0]['proposed_config']
    failures = 0
    for change in (
            {'law_id': 'LVMC-other'},
            {'parking_history_assumption': {}},
            {'parking_history_assumption': dict(sample['parking_history_assumption'],
                                                prior_elapsed_s=-1)},
            {'parking_history_assumption': dict(sample['parking_history_assumption'],
                                                conditions=[])},
    ):
        try:
            parking_elapsed(dict(sample, **change), 479 / 20)
        except ValueError:
            failures += 1
    require(failures == 4, 'Short-history negative control escaped')
    return {
        'format': 'c150142-short-parking-history-proposal-v1',
        'scope': 'conditional CPU construction proposal; not selected or public compatibility',
        'execution_manifest_sha256': sha(manifest_path),
        'recording_frames': 600,
        'approach_frames': 120,
        'stationary_recorded_frames': 480,
        'stationary_recorded_elapsed_s': 479 / 20,
        'negative_controls_rejected': failures,
        'rows': rows,
    }


if __name__ == '__main__':
    print(json.dumps(build(), sort_keys=True, separators=(',', ':')))
