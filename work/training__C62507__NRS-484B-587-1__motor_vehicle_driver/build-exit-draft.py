"""Materialize the eight exact C62507 Native construction candidates."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CAMERAS = ('overview', 'approach', 'reference_corner', 'driver_reference')
SOURCE_FILES = ('exit_geometry.py', 'geometry.py', 'exit_candidate.py',
                'exit_finalize.py', 'exit_comparison.py', 'finalize.py')


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest = {'format': 'worker-execution-manifest',
                'assignment_id': HERE.name,
                'runtime_manifest_sha256': hashlib.sha256(
                    (REPO / 'runtime/SOURCE-MANIFEST.json').read_bytes()).hexdigest(),
                'status': 'draft_cpu_construction_unproved', 'cases': []}
    runner = (HERE / 'native/exit_runner.py').read_text()
    runner = runner.replace("parser.add_argument('--config', required=True,",
                            "parser.add_argument('--config', default='config.json',")
    if "default='config.json'" not in runner:
        raise ValueError('Bundled runner does not default to exact config')
    test = '''import json
from pathlib import Path
import unittest
import runner

class BundleTest(unittest.TestCase):
    def test_exact_exit_capture_contract(self):
        config = json.loads(Path('config.json').read_text())
        result = runner.check(config)
        self.assertEqual(result['frames'], 600)
        self.assertEqual(len(result['source_cameras']), 4)
        self.assertFalse(result['original_physical_or_legal_status_verified'])

if __name__ == '__main__':
    unittest.main()
'''
    description = {'channels': [
        {'name': name, 'unit': 'structured', 'sampling_rate_hz': 20,
         'method': 'Original Native highway-to-ramp footprint, device and four-camera source join',
         'time_window': '600 original frames',
         'reference_frame': 'authored highway edge and independently reviewed indicated exit extent',
         'uncertainty': '50 ms sampling; local Native connectivity and authority review pending',
         'source': 'channels/' + name + '.jsonl'}
        for name in ('st.controlled_access', 'dev.regulatory_sign', 'dev.governs',
                     'rel.occupies', 'kin.path_length', 'st.lane_connectivity', 'kin.position')],
        'context_inputs': [], 'limitations': [
            'Synthetic source context does not establish official authority, Native exit motion, physical acceptance or legal outcome.']}
    for mode in ('indicated_exit', 'outside_exit'):
        case = HERE.name + '__' + mode
        entry = {'case_id': case, 'kind': 'delivery',
                 'candidate_risk': {'status': 'physical',
                    'reason': 'Native lane connection, controller tracking and sign/exit pixels require local original survey.'},
                 'candidates': []}
        for candidate in ('primary', 'fallback1', 'fallback2', 'fallback3'):
            config = json.loads((HERE / 'exit-candidate' /
                                 f'{mode}-{candidate}.json').read_text())
            config.update(selected_case_id=case,
                          supported_case_ids=[HERE.name + '__indicated_exit',
                                              HERE.name + '__outside_exit'],
                          source_packets=[], case={'case_id': case},
                          recording_description=description,
                          physical_completion={
                              'criterion': 'travel_progress', 'minimum_progress_m': 20,
                              'completion_goal_method': 'Engineering route progress from original positions; no statutory cutoff.'})
            files = [{'path': 'runner.py', 'content': runner},
                     {'path': 'tests/test_bundle.py', 'content': test},
                     {'path': 'config.json', 'content': json.dumps(config, indent=2) + '\n'}]
            files.extend({'path': name, 'content': (HERE / 'native' / name).read_text()}
                         for name in SOURCE_FILES)
            construction = {'case_id': case, 'law_id': 'NRS-484B-587-1',
                            'cell_id': 'C62507', 'actor': 'motor_vehicle_driver',
                            'entrypoint': 'runner.py', 'files': files,
                            'recording_description': description,
                            'measurement_plan': {'entrypoint': 'finalize.py',
                                                 'required_sources': list(CAMERAS)},
                            'static_checks': ['authored connected highway/ramp/frontage road',
                                              '600 frames at 20 Hz', 'four source cameras'],
                            'termination_rules': ['600 frames', 'destroy actors and restore world'],
                            'status': 'draft_cpu_construction_unproved'}
            path = HERE / 'draft-exact' / mode / candidate / 'construction.json'
            digest = write(path, construction)
            binding = {'construction': str(path.relative_to(HERE)),
                       'construction_sha256': digest}
            if candidate == 'primary':
                entry.update(binding)
            else:
                trigger = {
                    'fallback1': ('lateral tracking error and path oscillation',
                                  'sustained source-measured overshoot or oscillation',
                                  'lower steering gain from 0.10 to 0.07'),
                    'fallback2': ('source trace speed and target acquisition',
                                  'missed exit target or unstable source-measured approach speed',
                                  'reduce controller speed request to 85 percent'),
                    'fallback3': ('original sign/extent pixel crop',
                                  'source camera review crops sign or exit extent',
                                  'move two static survey cameras 2 m forward')
                }[candidate]
                entry['candidates'].append({'id': candidate, **binding,
                    'trigger': {'source': 'original trace.jsonl, actor-poses.jsonl and four source videos',
                                'metric': trigger[0], 'failure_condition': trigger[1]},
                    'changed_knobs': [trigger[2]]})
        manifest['cases'].append(entry)
    write(HERE / 'draft-execution-manifest.json', manifest)


if __name__ == '__main__':
    main()
