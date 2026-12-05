"""Report original saved exit facts and declared diagnostic measurements."""
import argparse
import hashlib
import json
from pathlib import Path

from exit_candidate import CAMERAS
from exit_finalize import SOURCES, observation

CHANNELS = ('st.controlled_access', 'dev.regulatory_sign', 'dev.governs',
            'rel.occupies', 'kin.path_length', 'st.lane_connectivity', 'kin.position')


def required(root, name):
    path = Path(root) / name
    if not path.is_file():
        raise ValueError('Missing required source: ' + name)
    return path


def _fact(root):
    for name in SOURCES:
        required(root, name)
    return observation(root)


def exit_position(root):
    fact = _fact(root)
    return {'event': fact['exit_events'][0],
            'fixed_geometry': fact['fixed_exit_geometry'],
            'four_camera_joins': fact['four_camera_joins']}


def controlled_access_context(root):
    fact = _fact(root)
    return {'review_status': fact['access_review_status'],
            'road_sha256': fact['source_sha256']['road.xodr'],
            'controlled_access_designation_sha256': fact['source_sha256']['access-authority.txt']}


def official_device_context(root):
    fact = _fact(root)
    return {'review_status': fact['device_review_status'],
            'visual_review': fact['device_visual_review'],
            'authority_sha256': fact['source_sha256']['device-authority.txt'],
            'content_sha256': fact['source_sha256']['device-content.txt'],
            'erection_sha256': fact['source_sha256']['device-erection.txt'],
            'extent_sha256': fact['source_sha256']['exit-extent.txt']}


def vehicle_context(root):
    fact = _fact(root)
    return {'subject_actor_id': fact['subject_actor_id'],
            'source_kind': fact['source_kind'],
            'pose_sha256': fact['pose_sha256'],
            'frame_map_sha256': fact['frame_map_sha256']}


def report(root):
    root = Path(root)
    config = json.loads(required(root, 'config.json').read_text())
    fact = _fact(root)
    sources = fact['source_sha256']
    items = {'exit_position': ('exit_position', exit_position(root)),
             'controlled_access_context': ('controlled_access_context', controlled_access_context(root)),
             'official_device_context': ('official_device_context', official_device_context(root)),
             'vehicle_context': ('vehicle_context', vehicle_context(root))}
    measurements = {key: {'method': method, 'value': value,
                          'sources': {name: sources[name] for name in SOURCES}}
                    for key, (method, value) in items.items()}
    return {'format': 'worker-analysis-report-v1', 'case_id': config['case_id'],
            'measurements': measurements,
            'scope': 'Saved highway-to-ramp footprint and separately reviewed access and exit device context'}


def finalize(root, output):
    from worker_exchange.native_output import physical_result, provenance_record, write_result
    root, output = Path(root), Path(output)
    if output.exists() or (root / 'result.json').exists():
        raise ValueError('Use a fresh finalization stage')
    config = json.loads(required(root, 'config.json').read_text())
    facts = _fact(root)
    if {row['name'] for row in config['recording_description']['channels']} != set(CHANNELS):
        raise ValueError('Declared exit channels differ')
    report_data = report(root)
    channel_dir = root / 'channels'
    channel_dir.mkdir(exist_ok=True)
    for name in CHANNELS:
        value = {'source_sha256': facts['source_sha256'],
                 'measured_exit': facts['exit_events'],
                 'source_review_status': [facts['access_review_status'],
                                          facts['device_review_status']],
                 'legal_outcome': 'unassessed'}
        (channel_dir / (name + '.jsonl')).write_text(''.join(
            json.dumps({'time_s': index / 20, 'value': value}) + '\n'
            for index in range(600)))
    requested = config['exit_mode'] == 'indicated_exit'
    measured = facts['exit_events'][0]['within_indicated_exit']
    target = {'target': 'measured from-highway exit relative to sourced indicated extent',
              'requested': requested, 'measured': measured,
              'method': 'original footprint/frame/access/device review join',
              'tolerance': 0, 'matched': requested == measured,
              'physical_cause_confirmed': False, 'cause_evidence': list(SOURCES)}
    evidence = [{'name': name, 'unit': 'source', 'reference': name} for name in SOURCES]
    evidence += [{'name': row['name'], 'unit': row['unit'], 'reference': row['source']}
                 for row in config['recording_description']['channels']]
    result = {'case_id': config['case_id'], 'measured_values': facts,
              'target_checks': [target], 'setup_confirmed': False,
              'behavior_attempted': False, 'maneuver_completed': False,
              'termination_reason': 'Awaiting original physical and official-authority review',
              'physical_failure_flags': [], 'trace_reference': 'trace.jsonl',
              'video_references': [name + '.mkv' for name in CAMERAS],
              'video_frame_map_reference': 'video_frames.jsonl',
              'recording_description': config['recording_description'],
              'recording_evidence': evidence, 'realized_observables': {},
              **provenance_record(root), 'accepted': False,
              'legal_verdict_claimed': False}
    physical_result(root, result)
    output.write_text(json.dumps(report_data, indent=2, allow_nan=False) + '\n')
    write_result(root, result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--attempt', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    finalize(args.attempt, args.output)
