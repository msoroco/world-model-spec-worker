import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from delivery_audit import ELECTRIC_CLASS_SOURCES, check_electric_class_review


ROOT = Path(__file__).resolve().parents[3] / '.runtime-work'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ElectricDeliveryReviewTest(unittest.TestCase):
    def test_selected_class_review_and_original_source_binding(self):
        for machine_class, legal_sources in ELECTRIC_CLASS_SOURCES.items():
            with self.subTest(machine_class=machine_class):
                with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
                    attempt = Path(temporary)
                    source = attempt / 'electric-asset-sources' / 'asset.json'
                    source.parent.mkdir()
                    source.write_text('{"source":"unit fixture only"}\n')
                    blueprint = 'vehicle.unit_test.' + machine_class
                    asset = {
                        'machine_class': machine_class,
                        'blueprint_id': blueprint,
                        'source_kind': 'reviewed_native_asset',
                        'reviewer': 'fixture reviewer',
                        'class_review': {'legal_sources': legal_sources,
                                         'reviewer': 'fixture reviewer',
                                         'conclusion': machine_class},
                        'source_refs': [{'path': 'asset.json', 'sha256': digest(source)}],
                    }
                    binding = {
                        'machine_class': machine_class,
                        'blueprint_id': blueprint,
                        'classification_review_record_bound': True,
                        'legal_verdict_claimed': False,
                        'review_source_sha256': {'asset.json': digest(source)},
                    }
                    asset_path = attempt / 'electric-asset-review.json'
                    binding_path = attempt / 'electric-asset-binding.json'
                    seal_path = attempt / 'capture-seal.json'

                    def write_sources():
                        asset_path.write_text(json.dumps(asset) + '\n')
                        binding_path.write_text(json.dumps(binding) + '\n')
                        seal_path.write_text(json.dumps({'sources': {
                            'electric-asset-review.json': digest(asset_path),
                            'electric-asset-binding.json': digest(binding_path),
                            'electric-asset-sources/asset.json': digest(source),
                        }}) + '\n')

                    write_sources()
                    review = check_electric_class_review(attempt, machine_class)
                    self.assertEqual(review['source_count'], 1)
                    asset['class_review']['legal_sources'] = ['unrelated citation']
                    write_sources()
                    with self.assertRaisesRegex(ValueError, 'class record differs'):
                        check_electric_class_review(attempt, machine_class)
                    asset['class_review']['legal_sources'] = legal_sources
                    asset['source_refs'][0]['sha256'] = '0' * 64
                    write_sources()
                    with self.assertRaisesRegex(ValueError, 'source reference differs'):
                        check_electric_class_review(attempt, machine_class)
                    asset['source_refs'][0]['sha256'] = digest(source)
                    source.write_text('changed source\n')
                    write_sources()
                    with self.assertRaisesRegex(ValueError, 'asset source differs'):
                        check_electric_class_review(attempt, machine_class)
