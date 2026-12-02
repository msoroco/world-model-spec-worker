"""Queue membership follows strict acceptance; stale or changed commands fail closed."""
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from worker_exchange.common import read, write
from worker_exchange.ready_queue import generate, validate_generated
from worker_exchange.measurement_contract import parking_elapsed

class ReadyQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.aid = 'testing__C1__LAW__driver'
        self.case = self.aid+'__stop'
        folder = self.root/'work'/self.aid
        write(self.root/'batch.json', {'assignments': {self.aid: {}}, 'batch_id': 'test'})
        write(folder/'result.json', {'status': 'ready', 'readiness_kind': 'delivery_prepared'})
        commands = {k: 'python runner.py --case '+self.case for k in
                    ('capture_command','postprocessing_command','owner_release_command','additional_source_audit_command')}
        commands.update({k:'python cli.py '+v+' --case '+self.case for k,v in
                         [('prepare_command','prepare-delivery'),('execute_command','execute-delivery'),('accept_command','accept-delivery')]})
        commands['candidate_commands'] = {}
        write(folder/'execution-manifest.json', {'cases': [{'case_id': self.case, 'construction': 'construction.json', 'candidates': [], 'gpu_commands': commands}]})
        write(folder/'case-plan.json', {'comparisons': []})
        write(folder/'construction.json', {'files': []})

    def test_failed_strict_gate_never_queues_claimed_ready(self):
        with patch('worker_exchange.preparation.check', side_effect=ValueError('missing source proof')):
            result = generate(self.root)
        self.assertEqual(result['runnable_cases'], 0)
        self.assertIn('missing source proof', result['not_ready'][self.aid])
        self.assertEqual(read(self.root/'work'/self.aid/'result.json')['status'], 'ready')

    def test_generated_queue_rejects_command_tamper_and_changed_package(self):
        with patch('worker_exchange.preparation.check'):
            self.assertEqual(generate(self.root)['runnable_cases'], 1)
            self.assertTrue(validate_generated(self.root))
            path = self.root/'work/_shared/gpu-queue.json'
            value = read(path)
            value['cases'][0]['capture_command'] = 'echo fake'
            write(path, value)
            with self.assertRaisesRegex(ValueError, 'commands differ'):
                validate_generated(self.root)
            generate(self.root)
            (self.root/'work'/self.aid/'runner.py').write_text('changed implementation')
            with self.assertRaisesRegex(ValueError, 'Changed checked'):
                validate_generated(self.root)

    def test_nondispatchable_or_incomplete_command_not_published(self):
        path = self.root/'work'/self.aid/'execution-manifest.json'
        value = read(path)
        value['cases'][0]['gpu_commands']['dispatchable'] = False
        write(path, value)
        with patch('worker_exchange.preparation.check'):
            self.assertEqual(generate(self.root)['runnable_cases'], 0)
        value['cases'][0]['gpu_commands'].pop('dispatchable')
        value['cases'][0]['gpu_commands'].pop('execute_command')
        write(path, value)
        with patch('worker_exchange.preparation.check'):
            self.assertEqual(generate(self.root)['runnable_cases'], 0)

    def test_incremental_queue_drops_stale_other_package(self):
        with patch('worker_exchange.preparation.check'):
            generate(self.root)
            batch = read(self.root/'batch.json')
            batch['assignments']['testing__C2__LAW__driver'] = {}
            write(self.root/'batch.json', batch)
            result = generate(self.root, 'testing__C2__LAW__driver')
        self.assertEqual(result['runnable_cases'], 0)
        self.assertIn(self.aid, result['not_ready'])

    def test_parking_assumption_crosses_boundary_without_relabeling_time(self):
        config = {'law_id':'LVMC-11-52-030-A','cell_id':'C150142',
                  'parking_history_assumption':{'prior_elapsed_s':1790,
                      'statement':'Prior parking is assumed, not observed',
                      'conditions':['continuous parking and qualifying signage/loading']}}
        before = parking_elapsed(config, 9)
        at = parking_elapsed(config, 10)
        after = parking_elapsed(config, 11)
        self.assertEqual([before['total_elapsed_s'], at['total_elapsed_s'], after['total_elapsed_s']], [1799,1800,1801])
        self.assertEqual(at['recorded_elapsed_s'], 10)
        with self.assertRaises(ValueError):
            parking_elapsed(dict(config, cell_id='another_cell'), 10)
        with self.assertRaises(ValueError):
            parking_elapsed(config, float('nan'))
        with self.assertRaises(ValueError):
            parking_elapsed(dict(config, parking_history_assumption={}), 10)

    def test_shared_source_change_invalidates_queue(self):
        path = self.root/'work'/self.aid/'construction.json'
        shared = self.root/'work/_shared/helper.py'
        shared.parent.mkdir(parents=True, exist_ok=True)
        shared.write_text('original helper')
        write(path, {'files':[{'source':'work/_shared/helper.py'}]})
        with patch('worker_exchange.preparation.check'):
            generate(self.root)
            shared.write_text('changed shared implementation')
            with self.assertRaisesRegex(ValueError, 'Changed checked'):
                validate_generated(self.root)

    def test_concurrent_edit_cannot_publish_unstable_package(self):
        def edit(*args, **kwargs):
            (self.root/'work'/self.aid/'runner.py').write_text('edited during check')
        with patch('worker_exchange.preparation.check', side_effect=edit):
            result = generate(self.root)
        self.assertEqual(result['runnable_cases'], 0)
        self.assertIn('changed during readiness', result['not_ready'][self.aid])
