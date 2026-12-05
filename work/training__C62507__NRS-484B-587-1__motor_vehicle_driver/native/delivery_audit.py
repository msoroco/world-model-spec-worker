"""Independent saved-source audit of the selected exit measurement report."""
import hashlib
import json
from pathlib import Path

from exit_finalize import SOURCES, observation


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def audit(root, report):
    root = Path(root)
    if not isinstance(report, dict):
        report = json.loads(Path(report).read_text())
    config = json.loads((root / 'config.json').read_text())
    if report.get('format') != 'worker-analysis-report-v1' or report.get('case_id') != config['case_id']:
        raise ValueError('Exit audit report identity differs')
    facts = observation(root)
    measurements = report.get('measurements')
    if not isinstance(measurements, dict) or set(measurements) != {
            'exit_position', 'controlled_access_context',
            'official_device_context', 'vehicle_context'}:
        raise ValueError('Exit audit measurements incomplete')
    for key, item in measurements.items():
        if item.get('method') != key or item.get('sources') != {
                name: _sha(root / name) for name in SOURCES}:
            raise ValueError('Exit audit source hashes differ: ' + key)
    if measurements['exit_position']['value'].get('event') != facts['exit_events'][0]:
        raise ValueError('Exit audit measured event differs')
    if measurements['exit_position']['value'].get('four_camera_joins') != 2400:
        raise ValueError('Exit audit four-camera joins missing')
    if measurements['official_device_context']['value'].get('visual_review') != facts['device_visual_review']:
        raise ValueError('Exit audit device review differs')
    if measurements['vehicle_context']['value'].get('subject_actor_id') != facts['subject_actor_id']:
        raise ValueError('Exit audit actor identity differs')
    return {'format': 'c62507-exit-delivery-audit-v1',
            'case_id': config['case_id'], 'passed': True,
            'source_kind': facts['source_kind'],
            'measured_exit_event': facts['exit_events'][0],
            'four_camera_joins': facts['four_camera_joins'],
            'official_authority_accepted': False,
            'physical_or_legal_acceptance_claimed': False}
