"""Source identity checks for unselected electric construction bundles."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    'conditional_scaffold_builder', HERE / 'build-conditional-electric-scaffolds.py')
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


class ConditionalSourceIdentityTests(unittest.TestCase):
    def setUp(self):
        scratch = HERE.parents[1] / '.runtime-work/c230207-scaffold-source-tests'
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_same_byte_atomic_replacement_rejected(self):
        source = self.root / 'source.py'
        source.write_text('reviewed source\n')
        with patch.object(builder, 'construction_sources', return_value=[source]):
            snapshot = [builder.source_identity(source)]
            replacement = self.root / 'replacement.py'
            replacement.write_bytes(source.read_bytes())
            replacement.replace(source)
            with self.assertRaisesRegex(ValueError, 'changed during build'):
                builder.verify_sources(snapshot)

    def test_same_byte_link_swap_rejected(self):
        target1 = self.root / 'first.py'
        target2 = self.root / 'second.py'
        target1.write_text('reviewed source\n')
        target2.write_bytes(target1.read_bytes())
        source = self.root / 'source.py'
        source.symlink_to(target1)
        with patch.object(builder, 'construction_sources', return_value=[source]):
            snapshot = [builder.source_identity(source)]
            source.unlink()
            source.symlink_to(target2)
            with self.assertRaisesRegex(ValueError, 'changed during build'):
                builder.verify_sources(snapshot)

    def test_source_failure_publishes_no_construction_files(self):
        output = self.root / 'conditional-scaffolds'
        with patch.object(builder, 'OUT', output), patch.object(
                builder, 'verify_sources', side_effect=ValueError('source changed during build')):
            with self.assertRaisesRegex(ValueError, 'source changed during build'):
                builder.build()
        self.assertFalse(output.exists())

    def test_published_manifest_hashes_all_primary_and_fallback_files(self):
        output = self.root / 'conditional-scaffolds'
        with patch.object(builder, 'OUT', output):
            manifest = builder.build()
        self.assertEqual(len(manifest['cases']), 4)
        for case in manifest['cases']:
            variants = [case, *case['candidates']]
            self.assertEqual(len(variants), 4)
            for variant in variants:
                path = output / variant['construction']
                self.assertTrue(path.is_file())
                self.assertEqual(builder.digest(path), variant['construction_sha256'])

    def test_invalid_authored_fallback_publishes_no_scaffold(self):
        output = self.root / 'conditional-scaffolds'
        invalid = (('fallback1', 1.9, -65, 'invalid test fallback'),
                   *builder.FALLBACKS[1:])
        with patch.object(builder, 'OUT', output), patch.object(builder, 'FALLBACKS', invalid):
            with self.assertRaisesRegex(ValueError, 'candidate profile differs'):
                builder.build()
        self.assertFalse(output.exists())

    def test_duplicate_embedded_config_field_publishes_no_scaffold(self):
        output = self.root / 'conditional-scaffolds'
        template = json.loads(builder.TEMPLATE.read_text())
        for item in template['files']:
            if item['path'] == 'config.json':
                item['content'] = '{"candidate_id":"primary","candidate_id":"fallback1"}'
                break
        source = self.root / 'ambiguous-template.json'
        source.write_text(json.dumps(template) + '\n')
        with patch.object(builder, 'OUT', output), patch.object(builder, 'TEMPLATE', source):
            with self.assertRaisesRegex(ValueError,
                                        'Duplicate conditional construction source field'):
                builder.build()
        self.assertFalse(output.exists())

    def test_two_embedded_config_sources_publish_no_scaffold(self):
        output = self.root / 'conditional-scaffolds'
        template = json.loads(builder.TEMPLATE.read_text())
        original = next(item for item in template['files']
                        if item['path'] == 'config.json')
        template['files'].append(dict(original))
        source = self.root / 'two-config-template.json'
        source.write_text(json.dumps(template) + '\n')
        with patch.object(builder, 'OUT', output), patch.object(builder, 'TEMPLATE', source):
            with self.assertRaisesRegex(ValueError,
                                        'Exactly one conditional construction config source'):
                builder.build()
        self.assertFalse(output.exists())

    def test_nonfinite_embedded_config_publishes_no_scaffold(self):
        output = self.root / 'conditional-scaffolds'
        template = json.loads(builder.TEMPLATE.read_text())
        for item in template['files']:
            if item['path'] == 'config.json':
                item['content'] = '{"requested_speed_mps":NaN}'
                break
        source = self.root / 'nonfinite-template.json'
        source.write_text(json.dumps(template) + '\n')
        with patch.object(builder, 'OUT', output), patch.object(builder, 'TEMPLATE', source):
            with self.assertRaisesRegex(ValueError,
                                        'Nonfinite conditional construction source number'):
                builder.build()
        self.assertFalse(output.exists())

    def test_source_change_during_publication_restores_prior_output(self):
        output = self.root / 'conditional-scaffolds'
        source = self.root / 'source.py'
        source.write_text('reviewed source\n')
        original_write = Path.write_text
        changed = False
        def mutate_after_first_write(path, content, *args, **kwargs):
            nonlocal changed
            written = original_write(path, content, *args, **kwargs)
            if path.is_relative_to(output) and not changed:
                changed = True
                source.write_bytes(b'changed source\n')
            return written
        with patch.object(builder, 'OUT', output), \
                patch.object(builder, 'construction_sources', return_value=[source]), \
                patch.object(Path, 'write_text', autospec=True,
                             side_effect=mutate_after_first_write):
            with self.assertRaisesRegex(ValueError, 'changed during build'):
                builder.build()
        self.assertFalse(output.exists())

    def test_source_change_restores_existing_construction_file(self):
        output = self.root / 'conditional-scaffolds'
        existing = output / 'electric_bicycle/walk_cycle/measurement-contract.json'
        existing.parent.mkdir(parents=True)
        existing.write_text('prior construction\n')
        source = self.root / 'source.py'
        source.write_text('reviewed source\n')
        original_write = Path.write_text
        changed = False
        def mutate_after_first_write(path, content, *args, **kwargs):
            nonlocal changed
            written = original_write(path, content, *args, **kwargs)
            if path == existing and not changed:
                changed = True
                source.write_bytes(b'changed source\n')
            return written
        with patch.object(builder, 'OUT', output), \
                patch.object(builder, 'construction_sources', return_value=[source]), \
                patch.object(Path, 'write_text', autospec=True,
                             side_effect=mutate_after_first_write):
            with self.assertRaisesRegex(ValueError, 'changed during build'):
                builder.build()
        self.assertEqual(existing.read_text(), 'prior construction\n')
        self.assertEqual([path for path in output.rglob('*') if path.is_file()],
                         [existing])

    def test_corrupt_construction_write_removes_fresh_output(self):
        output = self.root / 'conditional-scaffolds'
        original_write = Path.write_text
        corrupted = False
        def corrupt_first_write(path, content, *args, **kwargs):
            nonlocal corrupted
            if path.is_relative_to(output) and not corrupted:
                corrupted = True
                content = 'corrupted construction\n'
            return original_write(path, content, *args, **kwargs)
        with patch.object(builder, 'OUT', output), \
                patch.object(Path, 'write_text', autospec=True,
                             side_effect=corrupt_first_write):
            with self.assertRaisesRegex(ValueError, 'output changed during publication'):
                builder.build()
        self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
