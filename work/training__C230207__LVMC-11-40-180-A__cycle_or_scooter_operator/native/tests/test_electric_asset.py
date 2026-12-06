"""CPU tests for source-gated electric device construction."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1] / 'electric_asset.py'
SPEC = importlib.util.spec_from_file_location('c230207_electric_asset', MODULE)
electric_asset = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(electric_asset)
from electric_source_preflight import preflight
import electric_source_preflight as source_preflight
from electric_runner import CAMERAS, execute

CAMERA_PLAN = [{'name': name, 'width': width, 'height': height}
               for name, width, height, *_ in CAMERAS]


class Blueprint:
    def __init__(self, blueprint_id):
        self.id = blueprint_id
        self.role_name = None

    def has_attribute(self, name):
        return name == 'role_name'

    def set_attribute(self, name, value):
        if not self.has_attribute(name):
            raise ValueError(name)
        self.role_name = value

    def get_attribute(self, name):
        if not self.has_attribute(name):
            raise ValueError(name)
        return self.role_name


class Library:
    def __init__(self, blueprint_id):
        self.blueprint_id = blueprint_id

    def filter(self, blueprint_id):
        return [Blueprint(self.blueprint_id)] if blueprint_id == self.blueprint_id else []

    def find(self, blueprint_id):
        return Blueprint(self.blueprint_id)


class Actor:
    def __init__(self, blueprint_id, role_name=None):
        self.id = 42
        self.type_id = blueprint_id
        self.attributes = {'role_name': role_name} if role_name is not None else {}
        self.destroyed = False

    def destroy(self):
        self.destroyed = True


class World:
    def __init__(self, blueprint_id):
        self.library = Library(blueprint_id)
        self.actor_id = blueprint_id
        self.spawned = None

    def get_blueprint_library(self):
        return self.library

    def spawn_actor(self, blueprint, transform):
        self.spawned_blueprint = blueprint
        self.spawned = Actor(self.actor_id, blueprint.role_name)
        return self.spawned


class ElectricAssetTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(__file__).resolve().parents[4] / '.runtime-work' / 'c230207-electric-tests'
        scratch.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        source = self.root / 'review.txt'
        source.write_text('motor review: motor and battery\nframe review: cycle frame and pedals\n'
                          'synthetic rider placement diagram\n'
                          'rider_mount_geometry: {"locator":"synthetic rider placement diagram",'
                          '"offset_xyz_m":[0,0,1],"yaw_deg":0}\n')
        asset = self.root / 'bicycle.uasset'
        asset.write_bytes(b'Synthetic electric bicycle asset fixture only.')
        asset_ref = {'path': asset.name,
                     'sha256': hashlib.sha256(asset.read_bytes()).hexdigest()}
        registration = self.root / 'bicycle-registration.json'
        registration.write_text(json.dumps({
            'format': 'worker-c230207-native-blueprint-registration-v1',
            'source_kind': 'original_native_registry_export',
            'fixture_only': False,
            'machine_class': 'electric_bicycle',
            'blueprint_id': 'vehicle.reviewed.ebike',
            'loadable_asset_sha256': asset_ref['sha256']}) + '\n')
        registration_ref = {'path': registration.name,
                            'sha256': hashlib.sha256(registration.read_bytes()).hexdigest()}
        self.review = {
            'machine_class': 'electric_bicycle',
            'blueprint_id': 'vehicle.reviewed.ebike',
            'source_kind': 'reviewed_native_asset',
            'reviewer': 'independent asset reviewer',
            'asset_author': 'synthetic asset author',
            'review_date': '2026-11-27',
            'classification_conclusion': 'electric_bicycle',
            'power_source_evidence': {'source_path': 'review.txt',
                                      'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                                      'locator': 'motor review', 'finding': 'motor and battery'},
            'device_geometry_evidence': {'source_path': 'review.txt',
                                         'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                                         'locator': 'frame review', 'finding': 'cycle frame and pedals'},
            'rider_mount': {'source_path': 'review.txt',
                            'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                            'locator': 'synthetic rider placement diagram',
                            'offset_xyz_m': [0, 0, 1], 'yaw_deg': 0},
            'source_refs': [{'path': 'review.txt',
                             'sha256': hashlib.sha256(source.read_bytes()).hexdigest()},
                            asset_ref, registration_ref],
            'loadable_asset_source_ref': asset_ref,
            'native_blueprint_registration': registration_ref,
        }

    def test_exact_reviewed_asset_binds_without_claiming_pixels(self):
        world = World(self.review['blueprint_id'])
        source_identities = {}
        actor, bound = electric_asset.spawn_asset(
            world, 'electric_bicycle', self.review, self.root, object(),
            role_name='c230207_reviewed_electric_subject',
            source_identity_out=source_identities)
        self.assertEqual(actor.id, 42)
        self.assertTrue(bound['classification_review_bound'])
        self.assertFalse(bound['original_class_pixels_verified'])
        self.assertEqual(world.spawned_blueprint.role_name,
                         'c230207_reviewed_electric_subject')
        self.assertEqual(set(source_identities),
                         {ref['path'] for ref in self.review['source_refs']})

    def test_same_byte_asset_swap_during_native_lookup_rejected(self):
        world = World(self.review['blueprint_id'])
        source = self.root / 'bicycle.uasset'
        original_filter = world.library.filter

        def replace_source(blueprint_id):
            replacement = self.root / 'same-byte-lookup-replacement.uasset'
            replacement.write_bytes(source.read_bytes())
            replacement.replace(source)
            return original_filter(blueprint_id)

        world.library.filter = replace_source
        with self.assertRaisesRegex(ValueError,
                                    'source identity changed during Native lookup'):
            electric_asset.spawn_asset(world, 'electric_bicycle', self.review,
                                       self.root, object())
        self.assertIsNone(world.spawned)

    def test_power_and_geometry_locators_must_occur_in_hashed_review_source(self):
        for field in ('power_source_evidence', 'device_geometry_evidence'):
            changed = dict(self.review)
            changed[field] = {**changed[field], 'locator': 'absent review section'}
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'Unlocated'):
                electric_asset.validate_review_sources('electric_bicycle', changed, self.root)

    def test_asset_author_cannot_self_review_or_hide_authorship(self):
        for author in ('independent asset reviewer', ' INDEPENDENT ASSET REVIEWER ',
                       'ｉｎｄｅｐｅｎｄｅｎｔ　ａｓｓｅｔ　ｒｅｖｉｅｗｅｒ', '  '):
            with self.subTest(author=author):
                changed = {**self.review, 'asset_author': author}
                with self.assertRaisesRegex(ValueError, 'Independent class-specific'):
                    electric_asset.validate_review_sources('electric_bicycle', changed, self.root)
        changed = dict(self.review)
        changed.pop('asset_author')
        with self.assertRaisesRegex(ValueError, 'Independent class-specific'):
            electric_asset.validate_review_sources('electric_bicycle', changed, self.root)

    def test_review_date_must_be_a_real_iso_calendar_day(self):
        for invalid in (0, 1, True, '2026-02-30', '2026-1-2', '2026-12-05T00:00:00', ''):
            with self.subTest(review_date=invalid):
                changed = {**self.review, 'review_date': invalid}
                with self.assertRaisesRegex(ValueError, 'Independent class-specific'):
                    electric_asset.validate_review_sources('electric_bicycle', changed, self.root)

    def test_registry_declaration_must_bind_blueprint_and_asset_bytes(self):
        registration_ref = self.review['native_blueprint_registration']
        source = self.root / registration_ref['path']
        original = json.loads(source.read_text())
        for replacement in ({'blueprint_id': 'vehicle.other'},
                            {'machine_class': 'electric_scooter'},
                            {'loadable_asset_sha256': '0' * 64},
                            {'fixture_only': True},
                            {'fixture_only': 'true'},
                            {'fixture_only': 1},
                            {'source_kind': 'self_declared_placeholder'}):
            with self.subTest(replacement=replacement):
                source.write_text(json.dumps({**original, **replacement}) + '\n')
                changed_ref = {**registration_ref,
                               'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}
                changed = {**self.review,
                           'source_refs': [*self.review['source_refs'][:-1], changed_ref],
                           'native_blueprint_registration': changed_ref}
                with self.assertRaisesRegex(ValueError, 'does not bind exact asset bytes'):
                    electric_asset.validate_review_sources('electric_bicycle', changed, self.root)
        source.write_text(json.dumps(original) + '\n')
        missing_flag = dict(original)
        missing_flag.pop('fixture_only')
        source.write_text(json.dumps(missing_flag) + '\n')
        missing_ref = {**registration_ref,
                       'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}
        changed = {**self.review,
                   'source_refs': [*self.review['source_refs'][:-1], missing_ref],
                   'native_blueprint_registration': missing_ref}
        with self.assertRaisesRegex(ValueError, 'does not bind exact asset bytes'):
            electric_asset.validate_review_sources('electric_bicycle', changed, self.root)
        source.write_text(json.dumps(original) + '\n')
        changed = dict(self.review)
        changed.pop('native_blueprint_registration')
        with self.assertRaisesRegex(ValueError, 'registration required'):
            electric_asset.validate_review_sources('electric_bicycle', changed, self.root)

    def test_duplicate_registry_fields_are_rejected_even_with_matching_hash(self):
        registration_ref = self.review['native_blueprint_registration']
        source = self.root / registration_ref['path']
        original = source.read_text().strip()
        for field, value in (('blueprint_id', '"vehicle.reviewed.ebike"'),
                             ('fixture_only', 'false'),
                             ('machine_class', '"electric_bicycle"')):
            with self.subTest(field=field):
                source.write_text(original[:-1] + ',"' + field + '":' + value + '}\n')
                changed_ref = {**registration_ref,
                               'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}
                changed = {**self.review,
                           'source_refs': [*self.review['source_refs'][:-1], changed_ref],
                           'native_blueprint_registration': changed_ref}
                with self.assertRaisesRegex(ValueError, 'Duplicate Native blueprint'):
                    electric_asset.validate_review_sources('electric_bicycle', changed, self.root)

    def test_power_and_geometry_findings_must_occur_in_hashed_review_source(self):
        for field in ('power_source_evidence', 'device_geometry_evidence'):
            changed = dict(self.review)
            changed[field] = {**changed[field], 'finding': 'unsupported device claim'}
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'Unlocated'):
                electric_asset.validate_review_sources('electric_bicycle', changed, self.root)

    def test_same_source_cannot_be_bound_under_two_relative_names(self):
        changed = dict(self.review)
        changed['source_refs'] = [*self.review['source_refs'],
                                  {'path': 'subdir/../review.txt',
                                   'sha256': self.review['source_refs'][0]['sha256']}]
        with self.assertRaisesRegex(ValueError, 'duplicated'):
            electric_asset.validate_review_sources('electric_bicycle', changed, self.root)

    def test_source_changed_during_review_validation_is_rejected(self):
        original_read_bytes = Path.read_bytes
        for name in ('review.txt', 'bicycle-registration.json'):
            with self.subTest(name=name):
                source = self.root / name
                original = source.read_bytes()
                changed = False

                def mutate_after_first_read(path):
                    nonlocal changed
                    data = original_read_bytes(path)
                    if path == source and not changed:
                        changed = True
                        path.write_bytes(original + b'changed after hash\n')
                    return data

                with patch.object(Path, 'read_bytes', mutate_after_first_read):
                    with self.assertRaisesRegex(ValueError, 'source changed during read'):
                        electric_asset.validate_review_sources(
                            'electric_bicycle', self.review, self.root)
                self.assertTrue(changed)
                source.write_bytes(original)

    def test_role_name_must_be_assignment_bound(self):
        with self.assertRaisesRegex(ValueError, 'role attribute'):
            electric_asset.spawn_asset(World(self.review['blueprint_id']),
                                       'electric_bicycle', self.review, self.root,
                                       object(), role_name='unrelated_actor')

    def test_ordinary_bicycle_and_changed_class_fail(self):
        wrong = dict(self.review, blueprint_id='vehicle.bh.crossbike')
        with self.assertRaisesRegex(ValueError, 'Ordinary bicycle'):
            electric_asset.bind_asset(Library(wrong['blueprint_id']),
                                      'electric_bicycle', wrong, self.root)
        gasoline = dict(self.review, blueprint_id='vehicle.vespa.zx125')
        with self.assertRaisesRegex(ValueError, 'gasoline scooter'):
            electric_asset.bind_asset(Library(gasoline['blueprint_id']),
                                      'electric_bicycle', gasoline, self.root)
        for car_id in ('vehicle.micro.microlino', 'vehicle.tesla.cybertruck',
                       'vehicle.tesla.model3', 'vehicle.toyota.prius'):
            with self.subTest(car_id=car_id):
                car = dict(self.review, blueprint_id=car_id)
                with self.assertRaisesRegex(ValueError, 'electric car'):
                    electric_asset.bind_asset(Library(car_id),
                                              'electric_bicycle', car, self.root)
        with self.assertRaisesRegex(ValueError, 'Exact electric device class'):
            electric_asset.bind_asset(Library(self.review['blueprint_id']),
                                      'electric_scooter', self.review, self.root)

    def test_missing_or_changed_source_and_live_asset_fail(self):
        changed = dict(self.review, source_refs=[{'path': 'review.txt', 'sha256': '0' * 64}])
        with self.assertRaisesRegex(ValueError, 'hash changed'):
            electric_asset.bind_asset(Library(self.review['blueprint_id']),
                                      'electric_bicycle', changed, self.root)
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            electric_asset.bind_asset(Library('vehicle.other'),
                                      'electric_bicycle', self.review, self.root)

    def test_unreviewed_or_unclassified_asset_fails_before_spawn(self):
        for missing in ('reviewer', 'asset_author', 'review_date', 'power_source_evidence',
                        'device_geometry_evidence', 'source_refs',
                        'loadable_asset_source_ref', 'native_blueprint_registration'):
            with self.subTest(missing=missing):
                review = dict(self.review)
                review.pop(missing)
                world = World(review['blueprint_id'])
                with self.assertRaisesRegex(ValueError, 'review|evidence|reference|registration'):
                    electric_asset.spawn_asset(world, 'electric_bicycle', review,
                                               self.root, object())
                self.assertIsNone(world.spawned)

    def test_spawn_readback_rejects_wrong_actor(self):
        world = World(self.review['blueprint_id'])
        world.actor_id = 'vehicle.other'
        with self.assertRaisesRegex(ValueError, 'Spawned device differs'):
            electric_asset.spawn_asset(world, 'electric_bicycle', self.review,
                                       self.root, object())
        self.assertTrue(world.spawned.destroyed)

    def test_spawn_readback_rejects_lost_assignment_role(self):
        world = World(self.review['blueprint_id'])
        original_spawn = world.spawn_actor

        def lose_role(blueprint, transform):
            actor = original_spawn(blueprint, transform)
            actor.attributes.pop('role_name')
            return actor

        world.spawn_actor = lose_role
        with self.assertRaisesRegex(ValueError, 'Spawned electric role differs'):
            electric_asset.spawn_asset(world, 'electric_bicycle', self.review,
                                       self.root, object(),
                                       role_name='c230207_reviewed_electric_subject')
        self.assertTrue(world.spawned.destroyed)

    def test_blueprint_role_readback_rejects_changed_assignment_role(self):
        world = World(self.review['blueprint_id'])
        original_find = world.library.find

        def changed_blueprint(blueprint_id):
            blueprint = original_find(blueprint_id)
            blueprint.get_attribute = lambda name: 'c230207_changed_role'
            return blueprint

        world.library.find = changed_blueprint
        with self.assertRaisesRegex(ValueError, 'blueprint role readback changed'):
            electric_asset.spawn_asset(world, 'electric_bicycle', self.review,
                                       self.root, object(),
                                       role_name='c230207_reviewed_electric_subject')
        self.assertIsNone(world.spawned)

    def test_reviewed_source_changed_during_blueprint_lookup_blocks_spawn(self):
        world = World(self.review['blueprint_id'])
        original_find = world.library.find

        def mutate_during_lookup(blueprint_id):
            (self.root / 'bicycle.uasset').write_bytes(b'Changed after review.')
            return original_find(blueprint_id)

        world.library.find = mutate_during_lookup
        with self.assertRaisesRegex(ValueError, 'source changed before spawn'):
            electric_asset.spawn_asset(world, 'electric_bicycle', self.review,
                                       self.root, object(),
                                       role_name='c230207_reviewed_electric_subject')
        self.assertIsNone(world.spawned)

    def test_reviewed_source_changed_during_spawn_destroys_actor(self):
        world = World(self.review['blueprint_id'])
        original_spawn = world.spawn_actor

        def mutate_during_spawn(blueprint, transform):
            actor = original_spawn(blueprint, transform)
            (self.root / 'bicycle-registration.json').write_text('changed\n')
            return actor

        world.spawn_actor = mutate_during_spawn
        with self.assertRaisesRegex(ValueError, 'source changed before spawn'):
            electric_asset.spawn_asset(world, 'electric_bicycle', self.review,
                                       self.root, object(),
                                       role_name='c230207_reviewed_electric_subject')
        self.assertTrue(world.spawned.destroyed)

    def test_same_byte_source_replacement_during_blueprint_lookup_blocks_spawn(self):
        world = World(self.review['blueprint_id'])
        original_find = world.library.find
        source = self.root / 'bicycle.uasset'

        def replace_during_lookup(blueprint_id):
            replacement = self.root / 'same-byte-replacement.uasset'
            replacement.write_bytes(source.read_bytes())
            replacement.replace(source)
            return original_find(blueprint_id)

        world.library.find = replace_during_lookup
        with self.assertRaisesRegex(ValueError, 'source identity changed before spawn'):
            electric_asset.spawn_asset(world, 'electric_bicycle', self.review,
                                       self.root, object())
        self.assertIsNone(world.spawned)

    def test_same_byte_source_link_swap_during_spawn_destroys_actor(self):
        world = World(self.review['blueprint_id'])
        source = self.root / 'bicycle.uasset'
        first = self.root / 'first.uasset'
        second = self.root / 'second.uasset'
        source.rename(first)
        second.write_bytes(first.read_bytes())
        source.symlink_to(first)
        original_spawn = world.spawn_actor

        def swap_during_spawn(blueprint, transform):
            actor = original_spawn(blueprint, transform)
            source.unlink()
            source.symlink_to(second)
            return actor

        world.spawn_actor = swap_during_spawn
        with self.assertRaisesRegex(ValueError, 'source identity changed before spawn'):
            electric_asset.spawn_asset(world, 'electric_bicycle', self.review,
                                       self.root, object())
        self.assertTrue(world.spawned.destroyed)

    def test_both_class_source_preflight_is_read_only_and_not_live_proof(self):
        scooter_source = self.root / 'scooter-review.txt'
        scooter_source.write_text('motor review: synthetic scooter motor\ndeck review: standing deck evidence\n'
                                  'synthetic standing placement diagram\n'
                                  'rider_mount_geometry: {"locator":"synthetic standing placement diagram",'
                                  '"offset_xyz_m":[0,0,1],"yaw_deg":0}\n')
        scooter_asset = self.root / 'scooter.uasset'
        scooter_asset.write_bytes(b'Synthetic electric scooter asset fixture only.')
        scooter_asset_ref = {'path': scooter_asset.name,
                             'sha256': hashlib.sha256(scooter_asset.read_bytes()).hexdigest()}
        scooter_registration = self.root / 'scooter-registration.json'
        scooter_registration.write_text(json.dumps({
            'format': 'worker-c230207-native-blueprint-registration-v1',
            'source_kind': 'original_native_registry_export',
            'fixture_only': False,
            'machine_class': 'electric_scooter',
            'blueprint_id': 'vehicle.reviewed.escooter',
            'loadable_asset_sha256': scooter_asset_ref['sha256']}) + '\n')
        scooter_registration_ref = {'path': scooter_registration.name,
                                    'sha256': hashlib.sha256(scooter_registration.read_bytes()).hexdigest()}
        scooter = dict(self.review,
                       machine_class='electric_scooter',
                       blueprint_id='vehicle.reviewed.escooter',
                       classification_conclusion='electric_scooter',
                       power_source_evidence={'source_path': scooter_source.name,
                                              'source_sha256': hashlib.sha256(scooter_source.read_bytes()).hexdigest(),
                                              'locator': 'motor review', 'finding': 'motor'},
                       device_geometry_evidence={'source_path': scooter_source.name,
                                                 'source_sha256': hashlib.sha256(scooter_source.read_bytes()).hexdigest(),
                                                 'locator': 'deck review', 'finding': 'standing deck'},
                       rider_mount={'source_path': scooter_source.name,
                                    'source_sha256': hashlib.sha256(scooter_source.read_bytes()).hexdigest(),
                                    'locator': 'synthetic standing placement diagram',
                                    'offset_xyz_m': [0, 0, 1], 'yaw_deg': 0},
                       source_refs=[{'path': scooter_source.name,
                                     'sha256': hashlib.sha256(scooter_source.read_bytes()).hexdigest()},
                                    scooter_asset_ref, scooter_registration_ref],
                       loadable_asset_source_ref=scooter_asset_ref,
                       native_blueprint_registration=scooter_registration_ref)
        bicycle_path = self.root / 'bicycle.json'
        scooter_path = self.root / 'scooter.json'
        bicycle_path.write_text(json.dumps(self.review) + '\n')
        scooter_path.write_text(json.dumps(scooter) + '\n')
        paths = {'electric_bicycle': bicycle_path, 'electric_scooter': scooter_path}
        report = preflight(paths, self.root)
        self.assertTrue(report['source_material_validated'])
        self.assertFalse(report['live_blueprints_verified'])
        self.assertFalse(report['review_authenticity_verified'])
        self.assertFalse(report['physical_acceptance_claimed'])
        bicycle_copy = self.root / 'bicycle-identical.json'
        bicycle_copy.write_bytes(bicycle_path.read_bytes())
        bicycle_link = self.root / 'bicycle-link.json'
        bicycle_link.symlink_to(bicycle_path)
        linked_paths = {**paths, 'electric_bicycle': bicycle_link}
        self.assertTrue(preflight(linked_paths, self.root)['source_material_validated'])
        original_validate = source_preflight.validate_review_sources

        def replace_review_link(kind, review, root):
            binding = original_validate(kind, review, root)
            if kind == 'electric_bicycle':
                bicycle_link.unlink()
                bicycle_link.symlink_to(bicycle_copy)
            return binding

        with patch.object(source_preflight, 'validate_review_sources', replace_review_link):
            with self.assertRaisesRegex(ValueError, 'review changed during both-class preflight'):
                preflight(linked_paths, self.root)
        source_link = self.root / 'review.txt'
        source_bytes = source_link.read_bytes()
        source_primary = self.root / 'review-primary.txt'
        source_copy = self.root / 'review-identical.txt'
        source_link.rename(source_primary)
        source_copy.write_bytes(source_bytes)
        source_link.symlink_to(source_primary)
        self.assertTrue(preflight(paths, self.root)['source_material_validated'])
        original_mount = source_preflight.mounted_operator_plan

        def replace_source_link(review, binding, root):
            mount = original_mount(review, binding, root)
            if review['machine_class'] == 'electric_bicycle':
                source_link.unlink()
                source_link.symlink_to(source_copy)
            return mount

        with patch.object(source_preflight, 'mounted_operator_plan', replace_source_link):
            with self.assertRaisesRegex(ValueError, 'source changed during both-class preflight'):
                preflight(paths, self.root)
        source_link.unlink()
        source_link.write_bytes(source_bytes)
        original_read_bytes = Path.read_bytes
        changed_review = {'done': False}

        def change_review_after_read(path):
            data = original_read_bytes(path)
            if path == bicycle_path and not changed_review['done']:
                changed_review['done'] = True
                path.write_bytes(data + b'changed after initial read\n')
            return data

        with patch.object(Path, 'read_bytes', change_review_after_read):
            with self.assertRaisesRegex(ValueError, 'review changed during both-class preflight'):
                preflight(paths, self.root)
        self.assertTrue(changed_review['done'])
        bicycle_path.write_text(json.dumps(self.review) + '\n')
        original_mounted_plan = source_preflight.mounted_operator_plan

        def change_first_class_after_validation(review, binding, root):
            mount = original_mounted_plan(review, binding, root)
            if review['machine_class'] == 'electric_bicycle':
                (self.root / 'review.txt').write_text('changed after first class validation\n')
            return mount

        with patch.object(source_preflight, 'mounted_operator_plan',
                          change_first_class_after_validation):
            with self.assertRaisesRegex(ValueError, 'source changed during both-class preflight'):
                preflight(paths, self.root)
        (self.root / 'review.txt').write_text(
            'motor review: motor and battery\nframe review: cycle frame and pedals\n'
            'synthetic rider placement diagram\n'
            'rider_mount_geometry: {"locator":"synthetic rider placement diagram",'
            '"offset_xyz_m":[0,0,1],"yaw_deg":0}\n')
        def replace_review_same_bytes(kind, review, root):
            binding = original_validate(kind, review, root)
            if kind == 'electric_bicycle':
                replacement = self.root / 'bicycle-review-replacement.json'
                replacement.write_bytes(bicycle_path.read_bytes())
                replacement.replace(bicycle_path)
            return binding

        with patch.object(source_preflight, 'validate_review_sources',
                          replace_review_same_bytes):
            with self.assertRaisesRegex(ValueError, 'review changed during both-class preflight'):
                preflight(paths, self.root)
        self.assertTrue(preflight(paths, self.root)['source_material_validated'])

        def replace_source_same_bytes(review, binding, root):
            mount = original_mounted_plan(review, binding, root)
            if review['machine_class'] == 'electric_bicycle':
                replacement = self.root / 'review-source-replacement.txt'
                replacement.write_bytes(source_link.read_bytes())
                replacement.replace(source_link)
            return mount

        with patch.object(source_preflight, 'mounted_operator_plan',
                          replace_source_same_bytes):
            with self.assertRaisesRegex(ValueError, 'source changed during both-class preflight'):
                preflight(paths, self.root)
        self.assertTrue(preflight(paths, self.root)['source_material_validated'])
        scooter_source.write_text('Changed synthetic fixture.\n')
        with self.assertRaisesRegex(ValueError, 'hash changed'):
            preflight(paths, self.root)
        scooter_source.write_text('motor review: synthetic scooter motor\ndeck review: standing deck evidence\n'
                                  'synthetic standing placement diagram\n'
                                  'rider_mount_geometry: {"locator":"synthetic standing placement diagram",'
                                  '"offset_xyz_m":[0,0,1],"yaw_deg":0}\n')
        scooter['blueprint_id'] = self.review['blueprint_id']
        scooter_registration.write_text(json.dumps({
            'format': 'worker-c230207-native-blueprint-registration-v1',
            'source_kind': 'original_native_registry_export',
            'fixture_only': False,
            'machine_class': 'electric_scooter',
            'blueprint_id': scooter['blueprint_id'],
            'loadable_asset_sha256': scooter_asset_ref['sha256']}) + '\n')
        scooter_registration_ref['sha256'] = hashlib.sha256(
            scooter_registration.read_bytes()).hexdigest()
        scooter_path.write_text(json.dumps(scooter) + '\n')
        with self.assertRaisesRegex(ValueError, 'Distinct electric device'):
            preflight(paths, self.root)
        with self.assertRaisesRegex(ValueError, 'Both exact electric class'):
            preflight({'electric_bicycle': bicycle_path}, self.root)

    def test_review_note_alone_and_unbound_asset_source_fail(self):
        note_only = dict(self.review, source_refs=self.review['source_refs'][:1],
                         loadable_asset_source_ref=self.review['source_refs'][0])
        with self.assertRaisesRegex(ValueError, 'Loadable asset or Native implementation'):
            electric_asset.validate_review_sources('electric_bicycle', note_only, self.root)
        unbound = dict(self.review, source_refs=self.review['source_refs'][:1])
        with self.assertRaisesRegex(ValueError, 'not bound'):
            electric_asset.validate_review_sources('electric_bicycle', unbound, self.root)

    def test_power_and_geometry_findings_must_bind_exact_hashed_source(self):
        for field in ('power_source_evidence', 'device_geometry_evidence'):
            with self.subTest(field=field):
                bad = dict(self.review, **{field: 'unstructured claim'})
                with self.assertRaisesRegex(ValueError, 'Structured source-backed'):
                    electric_asset.validate_review_sources('electric_bicycle', bad, self.root)
                for alteration in ({'source_sha256': '0' * 64},
                                   {'source_path': 'missing.txt'},
                                   {'locator': ''}, {'finding': ''}):
                    bad = dict(self.review, **{field: {**self.review[field], **alteration}})
                    with self.assertRaisesRegex(ValueError, 'Unbound or empty'):
                        electric_asset.validate_review_sources('electric_bicycle', bad, self.root)

    def test_capture_rejects_changed_source_before_native_world_access(self):
        attempt = self.root / 'changed-source-attempt'
        attempt.mkdir()
        config = {'case_id': 'training__C230207__LVMC-11-40-180-A__cycle_or_scooter_operator__electric_bicycle_walk_cycle',
                  'law_id': 'LVMC-11-40-180-A', 'cell_id': 'C230207',
                  'actor': 'cycle_or_scooter_operator',
                  'controlled_behavior': 'walk_cycle', 'candidate_id': 'primary',
                  'requested_speed_mps': 2.3, 'cycle_start_x_m': -65.0,
                  'cameras': CAMERA_PLAN,
                  'machine_class': 'electric_bicycle', 'electric_asset_review': self.review,
                  'electric_asset_source_root': str(self.root)}
        (attempt / 'config.json').write_text(json.dumps(config) + '\n')
        (self.root / 'review.txt').write_text('Changed source after review.\n')
        with self.assertRaisesRegex(ValueError, 'source hash changed'):
            execute(attempt, 'localhost', 2000, 'walk_cycle')
        self.assertFalse((attempt / 'road.xodr').exists())

    def test_capture_rejects_missing_mount_before_native_world_access(self):
        attempt = self.root / 'missing-mount-attempt'
        attempt.mkdir()
        review = dict(self.review)
        review.pop('rider_mount')
        config = {'case_id': 'training__C230207__LVMC-11-40-180-A__cycle_or_scooter_operator__electric_bicycle_mounted_sidewalk',
                  'law_id': 'LVMC-11-40-180-A', 'cell_id': 'C230207',
                  'actor': 'cycle_or_scooter_operator',
                  'controlled_behavior': 'mounted_sidewalk', 'candidate_id': 'primary',
                  'requested_speed_mps': 2.3, 'cycle_start_x_m': -65.0,
                  'cameras': CAMERA_PLAN,
                  'machine_class': 'electric_bicycle', 'electric_asset_review': review,
                  'electric_asset_source_root': str(self.root)}
        (attempt / 'config.json').write_text(json.dumps(config) + '\n')
        with self.assertRaisesRegex(ValueError, 'Source-backed electric rider mount plan required'):
            execute(attempt, 'localhost', 2000, 'mounted_sidewalk')
        self.assertFalse((attempt / 'road.xodr').exists())

    def test_capture_requires_live_reviewed_blueprint_before_world_replacement(self):
        attempt = self.root / 'live-blueprint-attempt'
        attempt.mkdir()
        config = {'case_id': 'training__C230207__LVMC-11-40-180-A__cycle_or_scooter_operator__electric_bicycle_walk_cycle',
                  'law_id': 'LVMC-11-40-180-A', 'cell_id': 'C230207',
                  'actor': 'cycle_or_scooter_operator',
                  'controlled_behavior': 'walk_cycle', 'candidate_id': 'primary',
                  'requested_speed_mps': 2.3, 'cycle_start_x_m': -65.0,
                  'cameras': CAMERA_PLAN,
                  'machine_class': 'electric_bicycle', 'electric_asset_review': self.review,
                  'electric_asset_source_root': str(self.root)}
        (attempt / 'config.json').write_text(json.dumps(config) + '\n')

        class Client:
            def __init__(self, blueprint_id):
                self.blueprint_id = blueprint_id
                self.generated = False

            def set_timeout(self, timeout):
                self.timeout = timeout

            def get_world(self):
                return SimpleNamespace(get_actors=lambda: [],
                                       get_blueprint_library=lambda: Library(self.blueprint_id))

            def generate_opendrive_world(self, *args, **kwargs):
                self.generated = True
                raise RuntimeError('World generation reached')

        carla = ModuleType('carla')
        carla.OpendriveGenerationParameters = lambda **kwargs: kwargs
        pipeline = ModuleType('pipeline_capture')
        native_output = ModuleType('worker_exchange.native_output')
        world_restore = ModuleType('worker_exchange.world_restore')
        pipeline.PipelineCapture = object
        native_output.FrameMap = object
        native_output.seal_capture = lambda *args, **kwargs: None
        world_restore.snapshot = lambda client: {
            'settings': SimpleNamespace(synchronous_mode=False)}
        world_restore.restore = lambda *args, **kwargs: None
        exchange = ModuleType('worker_exchange')
        exchange.__path__ = []
        modules = {'carla': carla, 'pipeline_capture': pipeline,
                   'worker_exchange': exchange,
                   'worker_exchange.native_output': native_output,
                   'worker_exchange.world_restore': world_restore}
        with patch.dict(sys.modules, modules):
            missing = Client('vehicle.other')
            carla.Client = lambda host, port: missing
            with self.assertRaisesRegex(ValueError, 'Exact reviewed electric blueprint unavailable'):
                execute(attempt, 'localhost', 2000, 'walk_cycle')
            self.assertFalse(missing.generated)
            present = Client(self.review['blueprint_id'])
            carla.Client = lambda host, port: present
            with self.assertRaisesRegex(RuntimeError, 'World generation reached'):
                execute(attempt, 'localhost', 2000, 'walk_cycle')
            self.assertTrue(present.generated)


if __name__ == '__main__':
    unittest.main()
