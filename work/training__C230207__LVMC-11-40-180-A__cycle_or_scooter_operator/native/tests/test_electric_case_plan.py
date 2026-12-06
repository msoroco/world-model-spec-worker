"""Source-gated four-case construction input tests, with fake Native library."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from test_electric_asset import Library
from electric_case_plan import build


class BothLibrary:
    def __init__(self, ids):
        self.ids = set(ids)

    def filter(self, blueprint_id):
        return Library(blueprint_id).filter(blueprint_id) if blueprint_id in self.ids else []


class ElectricCasePlanTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(__file__).resolve().parents[4] / '.runtime-work' / 'c230207-electric-tests'
        scratch.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.reviews = {}
        for kind, blueprint_id in (('electric_bicycle', 'vehicle.reviewed.ebike'),
                                   ('electric_scooter', 'vehicle.reviewed.escooter')):
            source = self.root / (kind + '.txt')
            source.write_text('Synthetic test review only; no real asset.\n'
                              'power fixture: synthetic motor\ngeometry fixture: synthetic frame\n'
                              'synthetic placement fixture\n'
                              'rider_mount_geometry: {"locator":"synthetic placement fixture",'
                              '"offset_xyz_m":[0,0,1],"yaw_deg":0}\n')
            asset = self.root / (kind + '.uasset')
            asset.write_bytes(('Synthetic ' + kind + ' asset only.').encode())
            asset_ref = {'path': asset.name,
                         'sha256': hashlib.sha256(asset.read_bytes()).hexdigest()}
            registration = self.root / (kind + '-registration.json')
            registration.write_text(json.dumps({
                'format': 'worker-c230207-native-blueprint-registration-v1',
                'source_kind': 'original_native_registry_export',
                'fixture_only': False,
                'machine_class': kind,
                'blueprint_id': blueprint_id,
                'loadable_asset_sha256': asset_ref['sha256']}) + '\n')
            registration_ref = {'path': registration.name,
                                'sha256': hashlib.sha256(registration.read_bytes()).hexdigest()}
            self.reviews[kind] = {
                'machine_class': kind, 'blueprint_id': blueprint_id,
                'source_kind': 'reviewed_native_asset', 'reviewer': 'test fixture',
                'asset_author': 'synthetic asset author',
                'review_date': '2026-11-27', 'classification_conclusion': kind,
                'power_source_evidence': {'source_path': source.name,
                                          'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                                          'locator': 'power fixture', 'finding': 'synthetic motor'},
                'device_geometry_evidence': {'source_path': source.name,
                                             'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                                             'locator': 'geometry fixture', 'finding': 'synthetic frame'},
                'rider_mount': {'source_path': source.name,
                                'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                                'locator': 'synthetic placement fixture',
                                'offset_xyz_m': [0, 0, 1], 'yaw_deg': 0},
                'source_refs': [{'path': source.name,
                                 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()},
                                asset_ref, registration_ref],
                'loadable_asset_source_ref': asset_ref,
                'native_blueprint_registration': registration_ref,
            }
        self.library = BothLibrary([row['blueprint_id'] for row in self.reviews.values()])

    def test_all_four_exact_inputs_and_controlled_pairs(self):
        plan = build(self.library, self.reviews, self.root)
        self.assertEqual(len(plan['cases']), 4)
        self.assertEqual(len(plan['comparisons']), 2)
        self.assertFalse(plan['selected_for_delivery'])
        self.assertTrue(all(not case['physical_acceptance_claimed'] for case in plan['cases']))
        self.assertTrue(all(case['recorded_frames'] == 600 and
                            case['rate_hz'] == 20 and len(case['cameras']) == 4
                            for case in plan['cases']))
        self.assertTrue(all(case['asset_source_root_env_var'] ==
                            'CARLA_ELECTRIC_ASSET_SOURCE_ROOT' for case in plan['cases']))
        self.assertEqual({c['machine_class'] for c in plan['cases']},
                         {'electric_bicycle', 'electric_scooter'})
        self.assertTrue(all(len(row['case_ids']) == 2 for row in plan['comparisons']))

    def test_conditional_electric_semantic_proposals_cover_exact_cases(self):
        plan = build(self.library, self.reviews, self.root)
        package = Path(__file__).resolve().parents[2]
        proposals = json.loads((package / 'proposals/cases.json').read_text())['cases']
        rows = {row['case_id']: row for row in proposals}
        self.assertEqual(len(rows), len(proposals))
        for case in plan['cases']:
            with self.subTest(case=case['case_id']):
                proposal = rows[case['case_id']]
                behavior = case['controlled_behavior']
                self.assertIs(proposal['selected_for_delivery'], False)
                self.assertEqual(proposal['target_law_id'], case['law_id'])
                self.assertEqual(proposal['variable_assignments']['device_class']['value'],
                                 case['machine_class'])
                self.assertEqual(proposal['variable_assignments']
                                 ['requested_sidewalk_behavior']['value'], behavior)
                self.assertEqual(proposal['target_type'],
                                 'compliant_attempt' if behavior == 'walk_cycle'
                                 else 'violating_attempt')
        self.assertEqual({row['paired_probe_id'] for row in proposals
                          if row.get('selected_for_delivery') is False},
                         {row['comparison_id'] for row in plan['comparisons']})

    def test_missing_class_and_relabeled_ordinary_bicycle_fail(self):
        with self.assertRaisesRegex(ValueError, 'Both exact'):
            build(self.library, {'electric_bicycle': self.reviews['electric_bicycle']}, self.root)
        bad = dict(self.reviews['electric_scooter'], blueprint_id='vehicle.bh.crossbike')
        with self.assertRaisesRegex(ValueError, 'Ordinary bicycle'):
            build(self.library, {**self.reviews, 'electric_scooter': bad}, self.root)
        gasoline = dict(self.reviews['electric_scooter'], blueprint_id='vehicle.vespa.zx125')
        with self.assertRaisesRegex(ValueError, 'gasoline scooter'):
            build(self.library, {**self.reviews, 'electric_scooter': gasoline}, self.root)
        electric_car = dict(self.reviews['electric_scooter'],
                            blueprint_id='vehicle.tesla.model3')
        with self.assertRaisesRegex(ValueError, 'electric car'):
            build(self.library, {**self.reviews, 'electric_scooter': electric_car}, self.root)

    def test_missing_live_asset_or_stale_source_fail(self):
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            build(BothLibrary(['vehicle.reviewed.ebike']), self.reviews, self.root)
        bad = dict(self.reviews['electric_scooter'])
        bad['source_refs'] = [dict(bad['source_refs'][0], sha256='0' * 64)]
        with self.assertRaisesRegex(ValueError, 'hash changed'):
            build(self.library, {**self.reviews, 'electric_scooter': bad}, self.root)

    def test_one_asset_cannot_claim_both_classes(self):
        bad = dict(self.reviews['electric_scooter'],
                   blueprint_id=self.reviews['electric_bicycle']['blueprint_id'])
        path = self.root / bad['native_blueprint_registration']['path']
        declaration = json.loads(path.read_text())
        declaration['blueprint_id'] = bad['blueprint_id']
        path.write_text(json.dumps(declaration) + '\n')
        registry_ref = {'path': path.name,
                        'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        bad['native_blueprint_registration'] = registry_ref
        bad['source_refs'] = [*bad['source_refs'][:-1], registry_ref]
        with self.assertRaisesRegex(ValueError, 'Distinct electric device'):
            build(self.library, {**self.reviews, 'electric_scooter': bad}, self.root)

    def test_distinct_blueprints_cannot_claim_same_asset_bytes(self):
        bad = dict(self.reviews['electric_scooter'],
                   loadable_asset_source_ref=self.reviews['electric_bicycle']['loadable_asset_source_ref'],
                   source_refs=[self.reviews['electric_scooter']['source_refs'][0],
                                self.reviews['electric_bicycle']['source_refs'][1]])
        path = self.root / bad['native_blueprint_registration']['path']
        declaration = json.loads(path.read_text())
        declaration['loadable_asset_sha256'] = bad['loadable_asset_source_ref']['sha256']
        path.write_text(json.dumps(declaration) + '\n')
        registry_ref = {'path': path.name,
                        'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        bad['native_blueprint_registration'] = registry_ref
        bad['source_refs'].append(registry_ref)
        with self.assertRaisesRegex(ValueError, 'distinct loadable asset source bytes'):
            build(self.library, {**self.reviews, 'electric_scooter': bad}, self.root)
