"""Synthetic CPU tests for the original-source promotion gate."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(PACKAGE))
from electric_selection_gate import validate
import electric_selection_gate as selection_gate
import electric_case_factory as factory
from electric_case_factory import build, write_inline_bundles


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ElectricSelectionGateChecks(unittest.TestCase):
    def test_source_review_and_negative_provenance(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.runtime-work') as name:
            folder = Path(name)
            assets, rows = [], []
            for device_class in ('electric_bicycle', 'electric_scooter'):
                asset = folder / (device_class + '.uasset')
                asset.write_text('synthetic fixture for ' + device_class + ', never select')
                documents = {}
                for prefix in ('legal_class', 'device_type', 'motor_power'):
                    document = folder / (device_class + '-' + prefix + '.txt')
                    document.write_text('Synthetic ' + device_class + ' ' + prefix +
                                        ' review excerpt; never legal evidence.\n')
                    documents[prefix] = document
                registration = folder / (device_class + '-registration.txt')
                mount_source = folder / (device_class + '-mount.json')
                mount_source.write_text('{"seat_anchor": [0, 0, 1]}\n')
                blueprint_id = 'vehicle.custom.' + device_class
                entry = {'device_class': device_class,
                         'blueprint_id': blueprint_id,
                         'original_class_review_required': True}
                for prefix, path in (('native_asset', asset),
                                     *(documents.items()), ('rider_mount', mount_source)):
                    entry[prefix + '_source'] = str(path)
                    entry[prefix + '_sha256'] = sha(path)
                registration.write_text(json.dumps({
                    'format': 'c230266-native-blueprint-registration-v1',
                    'device_class': device_class,
                    'blueprint_id': blueprint_id,
                    'native_asset_sha256': entry['native_asset_sha256'],
                    'source_kind': 'original_native_registry_export',
                    'fixture_only': False}))
                assets.append(entry)
                rows.append({'device_class': device_class, 'blueprint_id': blueprint_id,
                             'original_source': True, 'synthetic_or_placeholder': False,
                             'class_conclusion': device_class,
                             'device_type_reviewed': True,
                             'motor_power_reviewed': True,
                             'source_findings': {prefix: {
                                 'excerpt': documents[prefix].read_text().strip(),
                                 'finding': 'Synthetic CPU shape check only'}
                                 for prefix in documents},
                             'limitations': 'Synthetic fixture; never use as an actual review',
                             'source_sha256': {prefix: entry[prefix + '_sha256'] for prefix in
                                               ('native_asset', 'legal_class', 'device_type',
                                                'motor_power', 'rider_mount')},
                             'rider_mount': {'source_path': str(mount_source),
                                             'source_sha256': sha(mount_source),
                                             'locator': 'seat_anchor',
                                             'offset_xyz_m': [0, 0, 1],
                                             'yaw_deg': 0},
                             'native_blueprint_registration': {
                                 'source': str(registration), 'sha256': sha(registration),
                                 'blueprint_id': blueprint_id}})
            inventory = folder / 'inventory.json'
            inventory.write_text(json.dumps({'assets': assets}))
            review = {'format': 'c230266-original-electric-source-review-v1',
                      'assignment_id': PACKAGE.name, 'inventory_sha256': sha(inventory),
                      'reviewer': 'fixture reviewer', 'asset_author': 'fixture author',
                      'method': 'synthetic shape test only',
                      'review_date': '2026-12-05', 'classes': rows}
            review_path = folder / 'review.json'

            def check(value=review):
                review_path.write_text(json.dumps(value))
                return validate(inventory, review_path)

            self.assertTrue(check()['source_review_passed'])
            review_path.write_text(json.dumps(review)[:-1] + ', "reviewer": "forged"}')
            with self.assertRaisesRegex(ValueError,
                                        'Duplicate electric selection source field: reviewer'):
                validate(inventory, review_path)
            review_path.write_text(json.dumps(review)[:-1] + ', "probe": NaN}')
            with self.assertRaisesRegex(ValueError,
                                        'Nonfinite electric selection source number: NaN'):
                validate(inventory, review_path)
            review_path.write_text(json.dumps(review))
            original_inventory = inventory.read_bytes()
            inventory.write_bytes(original_inventory[:-1] + b', "assets": []}')
            try:
                with self.assertRaisesRegex(ValueError,
                                            'Duplicate electric selection source field: assets'):
                    validate(inventory, review_path)
            finally:
                inventory.write_bytes(original_inventory)
            registration_path = Path(rows[0]['native_blueprint_registration']['source'])
            original_registration = registration_path.read_bytes()
            registration_path.write_bytes(original_registration[:-1] + b', "fixture_only": false}')
            try:
                with self.assertRaisesRegex(
                        ValueError, 'Duplicate electric selection source field: fixture_only'):
                    selection_gate.registration_binding(
                        registration_path, sha(registration_path), rows[0]['device_class'],
                        rows[0]['blueprint_id'], assets[0]['native_asset_sha256'])
            finally:
                registration_path.write_bytes(original_registration)
            self.assertTrue(check()['source_review_passed'])
            original_audit = selection_gate.audit
            def replace_inventory_after_audit(path):
                audited = original_audit(path)
                replacement = folder / 'same-byte-inventory.json'
                replacement.write_bytes(inventory.read_bytes())
                replacement.replace(inventory)
                return audited
            with patch.object(selection_gate, 'audit',
                              side_effect=replace_inventory_after_audit):
                with self.assertRaisesRegex(ValueError, 'source changed during asset audit'):
                    check()
            first_asset = Path(assets[0]['native_asset_source'])
            def replace_asset_after_audit(path):
                audited = original_audit(path)
                replacement = folder / 'same-byte-asset-during-audit.uasset'
                replacement.write_bytes(first_asset.read_bytes())
                replacement.replace(first_asset)
                return audited
            with patch.object(selection_gate, 'audit',
                              side_effect=replace_asset_after_audit):
                with self.assertRaisesRegex(ValueError, 'source changed during asset audit'):
                    check()
            def replace_review_after_audit(path):
                audited = original_audit(path)
                replacement = folder / 'same-byte-review-during-audit.json'
                replacement.write_bytes(review_path.read_bytes())
                replacement.replace(review_path)
                return audited
            with patch.object(selection_gate, 'audit',
                              side_effect=replace_review_after_audit):
                with self.assertRaisesRegex(ValueError, 'source changed during asset audit'):
                    check()
            first_registration = Path(rows[0]['native_blueprint_registration']['source'])
            def replace_registration_after_audit(path):
                audited = original_audit(path)
                replacement = folder / 'same-byte-registration-during-audit.txt'
                replacement.write_bytes(first_registration.read_bytes())
                replacement.replace(first_registration)
                return audited
            with patch.object(selection_gate, 'audit',
                              side_effect=replace_registration_after_audit):
                with self.assertRaisesRegex(ValueError, 'source changed during asset audit'):
                    check()
            original_registration_binding = selection_gate.registration_binding
            replaced_asset = False
            def replace_asset_after_registration(*args, **kwargs):
                nonlocal replaced_asset
                declaration = original_registration_binding(*args, **kwargs)
                if not replaced_asset:
                    replacement = folder / 'same-byte-asset.uasset'
                    replacement.write_bytes(first_asset.read_bytes())
                    replacement.replace(first_asset)
                    replaced_asset = True
                return declaration
            with patch.object(selection_gate, 'registration_binding',
                              side_effect=replace_asset_after_registration):
                with self.assertRaisesRegex(ValueError, 'source changed during validation'):
                    check()
            self.assertTrue(replaced_asset)
            missing_mount = {**review, 'classes': [
                {key: value for key, value in rows[0].items() if key != 'rider_mount'},
                rows[1]]}
            with self.assertRaisesRegex(ValueError, 'rider mount source binding'):
                check(missing_mount)
            check()
            bundled = build(inventory, review_path)
            for source in (Path(assets[0]['rider_mount_source']),
                           Path(rows[1]['native_blueprint_registration']['source'])):
                with self.subTest(bundle_source=source.name):
                    original = source.read_bytes()
                    source.write_bytes(original + b'changed after reviewed build\n')
                    destination = folder / ('changed-' + source.stem + '-bundles')
                    try:
                        with self.assertRaisesRegex(ValueError, 'during bundle write'):
                            write_inline_bundles(bundled, destination)
                        self.assertFalse(destination.exists())
                    finally:
                        source.write_bytes(original)
            bundled = build(inventory, review_path)
            mount_source = Path(assets[0]['rider_mount_source'])
            original_mount = mount_source.read_bytes()
            original_inline_bundle = factory.inline_bundle
            changed_during_write = False

            def change_mount_during_bundle(entry):
                nonlocal changed_during_write
                construction = original_inline_bundle(entry)
                if not changed_during_write:
                    changed_during_write = True
                    mount_source.write_bytes(original_mount + b'changed during bundle write\n')
                return construction

            destination = folder / 'changed-mount-during-bundles'
            try:
                with patch.object(factory, 'inline_bundle',
                                  side_effect=change_mount_during_bundle):
                    with self.assertRaisesRegex(ValueError, 'during bundle write'):
                        write_inline_bundles(bundled, destination)
                self.assertFalse(destination.exists())
            finally:
                mount_source.write_bytes(original_mount)
            self.assertTrue(changed_during_write)
            from electric_runner import check as check_electric_runner
            from electric_runner import (capture_review_required,
                                         pre_spawn_source_bound_blueprint,
                                         post_spawn_source_bound_actor)
            self.assertTrue(bundled['source_review_passed'])
            self.assertEqual(len(bundled['cases']), 6)
            self.assertTrue(all(case['config']['electric_source_review_sha256'] ==
                                sha(review_path) for case in bundled['cases']))
            reviewed_config = bundled['cases'][0]['config']
            self.assertEqual(reviewed_config['electric_source_review_path'],
                             str(review_path.resolve()))
            self.assertEqual(reviewed_config['electric_source_inventory_path'],
                             str(inventory.resolve()))
            check_electric_runner(reviewed_config)
            capture_review_required(reviewed_config)
            registry_path = Path(rows[0]['native_blueprint_registration']['source'])
            original_registry = registry_path.read_bytes()
            for fixture_flag in (True, 'true', 1, None):
                with self.subTest(fixture_flag=fixture_flag):
                    declaration = json.loads(original_registry)
                    if fixture_flag is None:
                        declaration.pop('fixture_only')
                    else:
                        declaration['fixture_only'] = fixture_flag
                    registry_path.write_text(json.dumps(declaration))
                    fixture_row = {**rows[0], 'native_blueprint_registration': {
                        **rows[0]['native_blueprint_registration'], 'sha256': sha(registry_path)}}
                    fixture_review = {**review, 'classes': [fixture_row, rows[1]]}
                    with self.assertRaisesRegex(ValueError, 'registration does not bind asset bytes'):
                        check(fixture_review)
                    fixture_config = {**reviewed_config,
                                      'electric_source_review_sha256': sha(review_path)}
                    with self.assertRaisesRegex(ValueError, 'registration binding differs'):
                        check_electric_runner(fixture_config)
                    with self.assertRaisesRegex(ValueError, 'registration declaration differs'):
                        capture_review_required(fixture_config)
            registry_path.write_bytes(original_registry)
            check()
            original_read_bytes = Path.read_bytes
            changed_during_selection = {'done': False}

            def mutate_registry_after_read(path):
                data = original_read_bytes(path)
                if path == registry_path and not changed_during_selection['done']:
                    changed_during_selection['done'] = True
                    path.write_bytes(data + b'changed after review read\n')
                return data

            with patch.object(Path, 'read_bytes', mutate_registry_after_read):
                with self.assertRaisesRegex(ValueError, 'selection source changed|preflight source changed'):
                    validate(inventory, review_path)
            self.assertTrue(changed_during_selection['done'])
            registry_path.write_bytes(original_registry)
            check()
            same_bytes_a = folder / 'registry-identical-a.txt'
            same_bytes_b = folder / 'registry-identical-b.txt'
            same_bytes_a.write_bytes(original_registry)
            same_bytes_b.write_bytes(original_registry)
            registry_path.unlink()
            registry_path.symlink_to(same_bytes_a)
            retargeted = {'done': False}

            def retarget_registry_after_read(path):
                data = original_read_bytes(path)
                if path == registry_path and not retargeted['done']:
                    retargeted['done'] = True
                    path.unlink()
                    path.symlink_to(same_bytes_b)
                return data

            try:
                with patch.object(Path, 'read_bytes', retarget_registry_after_read):
                    with self.assertRaisesRegex(ValueError, 'selection source changed|preflight source changed'):
                        validate(inventory, review_path)
                self.assertTrue(retargeted['done'])
            finally:
                registry_path.unlink()
                registry_path.write_bytes(original_registry)
            check()
            registry_path.unlink()
            registry_path.symlink_to(same_bytes_a)
            retargeted['done'] = False
            try:
                with patch.object(Path, 'read_bytes', retarget_registry_after_read):
                    with self.assertRaisesRegex(ValueError, 'changed during capture preflight'):
                        capture_review_required(reviewed_config)
                self.assertTrue(retargeted['done'])
            finally:
                registry_path.unlink()
                registry_path.write_bytes(original_registry)
            capture_review_required(reviewed_config)
            registry_path.write_text(json.dumps({
                **json.loads(original_registry), 'device_class': 'electric_scooter'}))
            wrong_class_row = {**rows[0], 'native_blueprint_registration': {
                **rows[0]['native_blueprint_registration'], 'sha256': sha(registry_path)}}
            wrong_class_review = {**review, 'classes': [wrong_class_row, rows[1]]}
            with self.assertRaisesRegex(ValueError, 'registration does not bind asset bytes'):
                check(wrong_class_review)
            wrong_class_config = {**reviewed_config,
                                  'electric_source_review_sha256': sha(review_path)}
            with self.assertRaisesRegex(ValueError, 'registration binding differs'):
                check_electric_runner(wrong_class_config)
            with self.assertRaisesRegex(ValueError, 'registration declaration differs'):
                capture_review_required(wrong_class_config)
            registry_path.write_bytes(original_registry)
            check()
            class BlueprintLibrary:
                def filter(self, pattern):
                    return [type('Blueprint', (), {'id': pattern})()]

            library = BlueprintLibrary()
            self.assertEqual(pre_spawn_source_bound_blueprint(library, reviewed_config).id,
                             reviewed_config['source_bound_blueprint_id'])
            actor = type('Actor', (), {
                'type_id': reviewed_config['source_bound_blueprint_id'],
                'attributes': {'role_name': 'c230266_rider'}})()
            post_spawn_source_bound_actor(actor, reviewed_config)
            with self.assertRaisesRegex(RuntimeError, 'actor type or role readback differs'):
                post_spawn_source_bound_actor(type('Actor', (), {
                    'type_id': actor.type_id, 'attributes': {'role_name': 'wrong'}})(),
                    reviewed_config)
            with self.assertRaisesRegex(RuntimeError, 'actor type or role readback differs'):
                post_spawn_source_bound_actor(type('Actor', (), {
                    'type_id': 'vehicle.other', 'attributes': actor.attributes})(),
                    reviewed_config)
            second_class_source = Path(assets[1]['motor_power_source'])
            second_class_bytes = second_class_source.read_bytes()
            second_class_source.write_bytes(second_class_bytes + b'changed after world creation\n')
            with self.assertRaisesRegex(ValueError, 'source changed'):
                pre_spawn_source_bound_blueprint(library, reviewed_config)
            with self.assertRaisesRegex(ValueError, 'source changed'):
                post_spawn_source_bound_actor(actor, reviewed_config)
            second_class_source.write_bytes(second_class_bytes)
            review_path.write_bytes(review_path.read_bytes() + b'changed after world creation')
            with self.assertRaisesRegex(ValueError, 'source inventory/review changed'):
                pre_spawn_source_bound_blueprint(library, reviewed_config)
            review_path.write_text(json.dumps(review))
            original_read_bytes = Path.read_bytes
            for source in (Path(assets[1]['motor_power_source']),
                           Path(rows[1]['native_blueprint_registration']['source'])):
                with self.subTest(source=source.name):
                    original_source = source.read_bytes()
                    mutated = {'done': False}

                    def change_after_first_read(path):
                        data = original_read_bytes(path)
                        if path == source and not mutated['done']:
                            mutated['done'] = True
                            path.write_bytes(original_source + b'changed after hash\n')
                        return data

                    with patch.object(Path, 'read_bytes', change_after_first_read):
                        with self.assertRaisesRegex(ValueError, 'changed during capture preflight'):
                            capture_review_required(reviewed_config)
                    self.assertTrue(mutated['done'])
                    source.write_bytes(original_source)
            original_review = review_path.read_bytes()
            original_inventory = inventory.read_bytes()
            review_path.write_text(json.dumps({**review, 'method': 'changed after config check'}))
            with self.assertRaisesRegex(ValueError, 'source inventory/review changed'):
                capture_review_required(reviewed_config)
            review_path.write_bytes(original_review)
            inventory.write_bytes(original_inventory + b' ')
            with self.assertRaisesRegex(ValueError, 'source inventory/review changed'):
                capture_review_required(reviewed_config)
            inventory.write_bytes(original_inventory)
            review_path.write_text(json.dumps({**review, 'inventory_sha256': '0' * 64}))
            with self.assertRaisesRegex(ValueError, 'review/inventory binding differs'):
                capture_review_required({**reviewed_config,
                                         'electric_source_review_sha256': sha(review_path)})
            review_path.write_bytes(original_review)
            for changed, expected in (
                    ({**review, 'reviewer': review['asset_author']}, 'Independent two-class'),
                    ({**review, 'classes': [rows[0],
                                            {**rows[1], 'synthetic_or_placeholder': True}]},
                     'class, type and power review incomplete')):
                with self.subTest(expected=expected):
                    review_path.write_text(json.dumps(changed))
                    with self.assertRaisesRegex(ValueError, expected):
                        capture_review_required({**reviewed_config,
                                                 'electric_source_review_sha256': sha(review_path)})
            review_path.write_bytes(original_review)
            other_source = Path(assets[1]['motor_power_source'])
            original_other_source = other_source.read_bytes()
            other_source.write_text('Changed second class source after review.\n')
            with self.assertRaisesRegex(ValueError, 'review source changed: motor_power'):
                capture_review_required(reviewed_config)
            other_source.write_bytes(original_other_source)
            capture_review_required(reviewed_config)
            alternate_asset = folder / 'same-bytes-different-path.uasset'
            alternate_asset.write_bytes(Path(reviewed_config['native_asset_source']).read_bytes())
            with self.assertRaisesRegex(ValueError, 'Reviewed electric case source differs: native_asset'):
                check_electric_runner({**reviewed_config,
                                       'native_asset_source': str(alternate_asset)})
            registration = Path(rows[0]['native_blueprint_registration']['source'])
            original_registration = registration.read_bytes()
            registration.write_text(json.dumps({
                'format': 'c230266-native-blueprint-registration-v1',
                'device_class': rows[0]['device_class'],
                'blueprint_id': rows[0]['blueprint_id'],
                'native_asset_sha256': '0' * 64,
                'source_kind': 'original_native_registry_export'}))
            with self.assertRaisesRegex(ValueError, 'Reviewed electric Native registration changed'):
                check_electric_runner(reviewed_config)
            registration.write_bytes(original_registration)
            check_electric_runner(reviewed_config)
            with self.assertRaisesRegex(ValueError, 'stale inventory'):
                check({**review, 'inventory_sha256': '0' * 64})
            with self.assertRaisesRegex(ValueError, 'Reviewed electric source inventory/review changed'):
                check_electric_runner(reviewed_config)
            with self.assertRaisesRegex(ValueError, 'stale inventory'):
                build(inventory, review_path)
            with self.assertRaisesRegex(ValueError, 'Independent reviewer'):
                check({**review, 'reviewer': review['asset_author']})
            width_variant = {**review, 'reviewer': 'ＦＩＸＴＵＲＥ　ＡＵＴＨＯＲ'}
            with self.assertRaisesRegex(ValueError, 'Independent reviewer'):
                check(width_variant)
            review_path.write_text(json.dumps(width_variant))
            with self.assertRaisesRegex(ValueError, 'Independent two-class'):
                capture_review_required({**reviewed_config,
                                         'electric_source_review_sha256': sha(review_path)})
            review_path.write_bytes(original_review)
            for changed in (
                    {**review, 'asset_author': None},
                    {**review, 'asset_author': '  '},
                    {**review, 'reviewer': ' FIXTURE AUTHOR '},
                    {**review, 'reviewer': ['fixture reviewer']},
                    {**review, 'method': ['synthetic shape test only']},
                    {**review, 'method': '  '}):
                with self.subTest(changed=changed):
                    with self.assertRaisesRegex(ValueError, 'Independent reviewer'):
                        check(changed)
            for invalid_date in (None, 0, True, '2026-02-30', '2026-1-2',
                                 '2026-12-05T00:00:00'):
                with self.subTest(review_date=invalid_date):
                    changed = {**review, 'review_date': invalid_date}
                    with self.assertRaisesRegex(ValueError, 'real review date'):
                        check(changed)
                    review_path.write_text(json.dumps(changed))
                    with self.assertRaisesRegex(ValueError, 'Independent two-class'):
                        capture_review_required({**reviewed_config,
                                                 'electric_source_review_sha256': sha(review_path)})
            review_path.write_bytes(original_review)
            with self.assertRaisesRegex(ValueError, 'both electric classes'):
                check({**review, 'classes': rows[:1]})
            with self.assertRaisesRegex(ValueError, 'both electric classes'):
                check({**review, 'classes': [rows[0], 'electric_scooter']})
            for limitations in (['synthetic'], '  ', None):
                with self.subTest(limitations=limitations):
                    with self.assertRaisesRegex(ValueError, 'findings and limitations'):
                        check({**review, 'classes': [
                            {**rows[0], 'limitations': limitations}, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'provenance review incomplete'):
                check({**review, 'classes': [{**rows[0], 'synthetic_or_placeholder': True}, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'review source changed'):
                check({**review, 'classes': [{**rows[0], 'source_sha256': {
                    **rows[0]['source_sha256'], 'motor_power': '0' * 64}}, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'review excerpt not in source: motor_power'):
                changed = {**rows[0], 'source_findings': {
                    **rows[0]['source_findings'], 'motor_power': {
                        'excerpt': 'Invented motor power value', 'finding': 'Unsupported value'}}}
                check({**review, 'classes': [changed, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'review excerpt not in source: legal_class'):
                changed = {**rows[0], 'source_findings': {
                    **rows[0]['source_findings'], 'legal_class': {
                        'excerpt': rows[1]['source_findings']['legal_class']['excerpt'],
                        'finding': 'Wrong device class'}}}
                check({**review, 'classes': [changed, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'registration source missing'):
                check({**review, 'classes': [{**rows[0], 'native_blueprint_registration': {
                    **rows[0]['native_blueprint_registration'], 'blueprint_id': 'vehicle.wrong'}}, rows[1]]})
            with self.assertRaisesRegex(ValueError, 'class review incomplete'):
                check({**review, 'classes': [{**rows[0], 'motor_power_reviewed': False}, rows[1]]})
            registration = Path(rows[0]['native_blueprint_registration']['source'])
            registration.write_text(json.dumps({
                'format': 'c230266-native-blueprint-registration-v1',
                'device_class': rows[0]['device_class'],
                'blueprint_id': rows[0]['blueprint_id'],
                'native_asset_sha256': '0' * 64,
                'source_kind': 'original_native_registry_export'}))
            changed = {**rows[0], 'native_blueprint_registration': {
                **rows[0]['native_blueprint_registration'], 'sha256': sha(registration)}}
            with self.assertRaisesRegex(ValueError, 'does not bind asset bytes'):
                check({**review, 'classes': [changed, rows[1]]})
            assets[1]['native_asset_source'] = assets[0]['native_asset_source']
            assets[1]['native_asset_sha256'] = assets[0]['native_asset_sha256']
            inventory.write_text(json.dumps({'assets': assets}))
            with self.assertRaisesRegex(ValueError, 'Reviewed electric source inventory/review changed'):
                check_electric_runner(reviewed_config)
            with self.assertRaisesRegex(ValueError, 'Distinct original Native asset bytes'):
                check({**review, 'inventory_sha256': sha(inventory),
                       'classes': [changed, rows[1]]})


if __name__ == '__main__':
    unittest.main()
