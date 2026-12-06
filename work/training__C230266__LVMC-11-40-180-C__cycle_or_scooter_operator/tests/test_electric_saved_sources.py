"""Source binding checks for pending electric saved processing."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE / 'native'))
from finalize import (SOURCES, required, snapshot_finalization_sources,
                      validate_electric_sources, verify_finalization_sources)
import finalize as saved_finalizer


class ElectricSavedSourceChecks(unittest.TestCase):
    def test_failed_finalization_rolls_back_only_new_derived_files(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            attempt = Path(folder)
            recorded = attempt / 'recorded-observations'
            recorded.mkdir()
            (recorded / 'original.jsonl').write_text('original source\n')
            output = attempt / 'analysis.json'

            def fail_after_writing(_attempt, _output):
                saved = attempt / 'saved-observations'
                saved.mkdir()
                (saved / 'derived.jsonl').write_text('derived\n')
                (attempt / 'result.json').write_text('incomplete\n')
                output.write_text('incomplete\n')
                raise RuntimeError('injected saved-analysis failure')

            with patch.object(saved_finalizer, '_finalize_unprotected', fail_after_writing):
                with self.assertRaisesRegex(RuntimeError, 'injected saved-analysis failure'):
                    saved_finalizer.finalize(attempt, output)
            self.assertEqual((recorded / 'original.jsonl').read_text(), 'original source\n')
            self.assertFalse((attempt / 'saved-observations').exists())
            self.assertFalse((attempt / 'result.json').exists())
            self.assertFalse(output.exists())

    def test_saved_finalization_pins_both_reviewed_classes(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            attempt = Path(folder)
            for name in ('config.json', 'measurement-contract.json', *SOURCES,
                         'electric-device-evidence.json'):
                (attempt / name).write_bytes(b'fixture')
            (attempt / 'pedestrian-microphone.json').write_text(
                json.dumps({'pcm_path': 'pedestrian-microphone.s16le'}))
            (attempt / 'pedestrian-microphone.s16le').write_bytes(b'pcm')
            config = {'device_class': 'electric_bicycle'}
            assets = []
            classes = []
            for kind in ('electric_bicycle', 'electric_scooter'):
                asset = {}
                for prefix in ('native_asset', 'legal_class', 'device_type',
                               'motor_power', 'rider_mount'):
                    path = attempt / (kind + '-' + prefix + '.json')
                    path.write_text(kind + ' ' + prefix)
                    asset[prefix + '_source'] = str(path)
                    if kind == config['device_class'] and prefix != 'rider_mount':
                        config[prefix + '_source'] = str(path)
                assets.append(asset)
                registration = attempt / (kind + '-registration.json')
                registration.write_text(kind + ' registration')
                classes.append({'native_blueprint_registration': {'source': str(registration)},
                                'rider_mount': {'source_path': asset['rider_mount_source']}})
            inventory = attempt / 'inventory.json'
            review = attempt / 'review.json'
            inventory.write_text(json.dumps({'assets': assets}))
            review.write_text(json.dumps({'classes': classes}))
            config['electric_source_inventory_path'] = str(inventory)
            config['electric_source_review_path'] = str(review)
            snapshot = snapshot_finalization_sources(attempt, config)
            verify_finalization_sources(snapshot)
            other_registration = attempt / 'other-registration.json'
            other_registration.write_bytes((attempt / 'electric_scooter-registration.json').read_bytes())
            (attempt / 'electric_scooter-registration.json').unlink()
            (attempt / 'electric_scooter-registration.json').symlink_to(other_registration)
            with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
                verify_finalization_sources(snapshot)
            (attempt / 'acquisition-provenance.json').write_text(json.dumps({
                'provenance_kind': 'native', 'diagnostic_fixture': False}))
            without_review = dict(config)
            without_review.pop('electric_source_inventory_path')
            without_review.pop('electric_source_review_path')
            with self.assertRaisesRegex(ValueError, 'two-class inventory/review required'):
                snapshot_finalization_sources(attempt, without_review)

    def test_saved_finalization_pins_inputs_and_removes_derived_on_change(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            attempt = Path(folder)
            for name in ('config.json', 'measurement-contract.json', *SOURCES):
                (attempt / name).write_bytes(b'fixture')
            (attempt / 'pedestrian-microphone.json').write_text(
                json.dumps({'pcm_path': 'pedestrian-microphone.s16le'}))
            (attempt / 'pedestrian-microphone.s16le').write_bytes(b'pcm')
            snapshot = snapshot_finalization_sources(attempt, {'device_class': 'bicycle'})
            verify_finalization_sources(snapshot)
            observations = attempt / 'recorded-observations'
            observations.mkdir()
            (observations / 'derived.jsonl').write_text('derived')
            (attempt / 'result.json').write_text('derived')
            (attempt / 'road.xodr').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'source changed during finalization'):
                verify_finalization_sources(snapshot,
                                            (observations, attempt / 'result.json'))
            self.assertFalse(observations.exists())
            self.assertFalse((attempt / 'result.json').exists())

    def test_saved_finalization_rejects_cross_attempt_source_link(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            root = Path(folder)
            attempt = root / 'attempt'
            attempt.mkdir()
            external = root / 'other-poses.jsonl'
            external.write_bytes(b'other attempt')
            (attempt / 'sidewalk-actors.jsonl').symlink_to(external)
            with self.assertRaisesRegex(ValueError, 'attempt-local'):
                required(attempt, 'sidewalk-actors.jsonl')

    def test_exact_type_power_and_actor_binding(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as folder:
            attempt = Path(folder)
            for device_class in ('electric_bicycle', 'electric_scooter'):
                with self.subTest(device_class=device_class):
                    sources = {}
                    config = {'device_class': device_class,
                              'source_bound_blueprint_id': 'vehicle.custom.' + device_class}
                    for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
                        path = attempt / (prefix + '.txt')
                        path.write_text('synthetic ' + prefix + ' source')
                        digest = hashlib.sha256(path.read_bytes()).hexdigest()
                        config[prefix + '_source'] = str(path)
                        config[prefix + '_sha256'] = digest
                        sources[prefix] = digest
                    evidence = {'source_kind': 'original_native_electric_device_binding',
                                'device_class_requested': device_class,
                                'blueprint_id': config['source_bound_blueprint_id'],
                                'actor_id': 42, 'source_hashes': sources}
                    (attempt / 'electric-device-evidence.json').write_text(json.dumps(evidence))
                    (attempt / 'sidewalk-actors.jsonl').write_text(json.dumps({
                        'rider_id': 42,
                        'rider_device_blueprint': config['source_bound_blueprint_id'],
                        'rider_role_name': 'c230266_rider',
                        'rider_parent_actor_id': None,
                        'pedestrian_id': 43,
                        'pedestrian_blueprint_id': 'walker.pedestrian.0001',
                        'pedestrian_role_name': 'c230266_pedestrian_reference',
                        'pedestrian_parent_actor_id': None}) + '\n')
                    self.assertEqual(validate_electric_sources(attempt, config)[
                        'device_class_requested'], device_class)
                    source = attempt / 'sidewalk-actors.jsonl'
                    good_row = json.loads(source.read_text())
                    for field, wrong in (('rider_role_name', 'wrong'),
                                         ('rider_parent_actor_id', 17),
                                         ('pedestrian_blueprint_id', 'vehicle.other'),
                                         ('pedestrian_parent_actor_id', 42)):
                        with self.subTest(field=field):
                            source.write_text(json.dumps({**good_row, field: wrong}) + '\n')
                            with self.assertRaisesRegex(ValueError, 'actor/type readback differs'):
                                validate_electric_sources(attempt, config)
                    missing_parent = dict(good_row)
                    missing_parent.pop('rider_parent_actor_id')
                    source.write_text(json.dumps(missing_parent) + '\n')
                    with self.assertRaisesRegex(ValueError, 'actor/type readback differs'):
                        validate_electric_sources(attempt, config)
                    source.write_text(json.dumps(good_row) + '\n')
                    with self.assertRaisesRegex(ValueError, 'motor_power source/hash'):
                        validate_electric_sources(attempt, {
                            **config, 'motor_power_sha256': '0' * 64})
                    (attempt / 'electric-device-evidence.json').unlink()
                    with self.assertRaisesRegex(ValueError, 'Missing required source'):
                        validate_electric_sources(attempt, config)


if __name__ == '__main__':
    unittest.main()
