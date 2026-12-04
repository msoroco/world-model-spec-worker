import json
import tempfile
import unittest
from pathlib import Path
from worker_exchange.common import write, sha, tree, digest
from worker_exchange.completion import preserved, commands


class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.folder = self.repo/'work/example'
        write(self.folder/'result.json', {'status': 'ready'})
        (self.folder/'runner.py').write_text('print(1)\n')
        self.shared = self.repo/'work/_shared/helper.py'
        self.shared.parent.mkdir()
        self.shared.write_text('value = 1\n')
        queue = {'cases': [{'assignment_id': 'example', 'case_id': 'exact',
                            'dispatchable': False, 'capture_command': 'capture exact'}],
                 'comparison_audit_commands': []}
        queue['format'] = 'worker-ordered-gpu-queue'
        write(self.repo/'work/_shared/gpu-queue.json', queue)
        clean = dict(queue)
        clean['cases'] = [dict(queue['cases'][0])]
        clean['cases'][0].pop('dispatchable')
        clean['cases'][0]['order'] = 1
        write(self.repo/'PREVIOUS_READINESS.json', {
            'completed_assignments': {'example': {
                'package_sha256': digest(tree(self.folder)),
                'commands_sha256': digest(clean),
                'dependencies': {'work/_shared/helper.py': sha(self.shared)}}}})

    def test_runtime_update_does_not_reset_completion(self):
        write(self.repo/'runtime/SOURCE-MANIFEST.json', {'files': {}})
        self.assertTrue(preserved(self.repo, 'example'))
        write(self.repo/'runtime/SOURCE-MANIFEST.json', {'files': {'new': 'hash'}})
        write(self.repo/'batch.json', {'candidate_count': 4})
        self.assertTrue(preserved(self.repo, 'example'))

    def test_real_scenario_change_is_detected(self):
        (self.folder/'runner.py').write_text('print(2)\n')
        with self.assertRaisesRegex(ValueError, 'package changed'):
            preserved(self.repo, 'example')

    def test_actual_shared_dependency_change_is_detected(self):
        self.shared.write_text('value = 2\n')
        with self.assertRaisesRegex(ValueError, 'dependency changed'):
            preserved(self.repo, 'example')

    def test_new_assignment_gets_no_exemption(self):
        self.assertFalse(preserved(self.repo, 'unfinished'))

    def test_existing_commands_and_alternatives_preserved(self):
        row = commands(self.repo, 'example')['cases'][0]
        self.assertEqual(row['capture_command'], 'capture exact')
        self.assertNotIn('dispatchable', row)
        self.assertEqual(len(commands(self.repo, 'example')['cases']), 1)

    def test_other_queue_entries_do_not_reset_completion(self):
        path = self.repo/'work/_shared/gpu-queue.json'
        queue = json.loads(path.read_text())
        queue['cases'].append({'assignment_id': 'other', 'case_id': 'other_case'})
        write(path, queue)
        self.assertEqual(len(commands(self.repo, 'example')['cases']), 1)

    def test_queue_tampering_is_detected(self):
        write(self.repo/'work/_shared/gpu-queue.json', {'cases': []})
        with self.assertRaisesRegex(ValueError, 'queue changed'):
            commands(self.repo, 'example')


if __name__ == '__main__':
    unittest.main()
