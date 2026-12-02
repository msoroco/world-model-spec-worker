"""Import checks use the same authorized assignment resolver as other gates."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from worker_exchange.portable import validate_imports

class SupplementalImportTests(unittest.TestCase):
    def test_original_supplemental_and_unauthorized(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def write(path, value):
                path = root / path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value))
            original = 'testing__C1__LAW__driver'
            extra = 'testing__C2__LAW__driver'
            assignment = dict(law_id='LAW', actor='driver', cell_id='C1', role='testing', external_imports=[])
            write('batch.json', dict(assignments={original: {}}, full_branch_coverage_required=True))
            write('inputs/'+original+'/assignment.json', assignment)
            write('work/'+extra+'/assignment.json', dict(assignment, cell_id='C2', external_imports=['allowed_external']))
            write('inputs/coverage/candidate-cells.json', dict(cells=[dict(cell_id='C2', candidate_ego_parties=['driver'], allocated_sets=['full-test'])]))
            write('work/_shared/branch-coverage.json', dict(additional_bindings=[dict(assignment_id=extra, original_assignment_id=original, original_cell_incompatibility='different geometry', binding_reason='reviewed same-law binding')]))
            source = root/'work'/extra/'runner.py'
            source.write_text('import allowed_external\n')
            validate_imports(root, original)
            validate_imports(root, extra)
            source.write_text('import undeclared_external\n')
            with self.assertRaisesRegex(ValueError, 'Undeclared import'):
                validate_imports(root, extra)
            with self.assertRaisesRegex(ValueError, 'Unknown assignment'):
                validate_imports(root, 'testing__C3__LAW__driver')
            write('work/'+extra+'/assignment.json', dict(assignment, cell_id='C2', actor='wrong_actor'))
            with self.assertRaisesRegex(ValueError, 'Ineligible supplemental binding'):
                validate_imports(root, extra)

    def test_exported_grounded_actor_is_not_lost(self):
        from worker_exchange.exchange import candidate_cell
        cell = {'cell_id':'C2', 'grounding_by_party':{'driver':['LAW']}}
        exported = candidate_cell(cell, ['full-test'])
        self.assertEqual(exported['candidate_ego_parties'], ['driver'])
        self.assertEqual(exported['allocated_sets'], ['full-test'])
        self.assertNotIn('candidate_ego_parties', cell)
