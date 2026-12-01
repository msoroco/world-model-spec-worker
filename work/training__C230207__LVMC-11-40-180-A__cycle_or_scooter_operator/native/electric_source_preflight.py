"""Read-only source preflight for both electric classes before live CARLA binding.

Passing this preflight proves referenced bytes and review schema only. A local
Native blueprint readback and original pixel review are separate requirements.
"""
import argparse
import json
from pathlib import Path

from electric_asset import validate_review_sources
from electric_runner import mounted_operator_plan


def preflight(review_paths: dict, source_root: Path) -> dict:
    classes = ('electric_bicycle', 'electric_scooter')
    if set(review_paths) != set(classes):
        raise ValueError('Both exact electric class reviews required')
    bindings = {}
    for kind in classes:
        path = Path(review_paths[kind]).resolve()
        if not path.is_file():
            raise ValueError(f'Missing {kind} class review file')
        review = json.loads(path.read_text())
        bindings[kind] = validate_review_sources(kind, review, source_root)
        bindings[kind]['rider_mount_review'] = mounted_operator_plan(review, bindings[kind], source_root)
    if bindings[classes[0]]['blueprint_id'] == bindings[classes[1]]['blueprint_id']:
        raise ValueError('Distinct electric device class assets required')
    if (bindings[classes[0]]['loadable_asset_source_ref']['sha256'] ==
            bindings[classes[1]]['loadable_asset_source_ref']['sha256']):
        raise ValueError('Distinct electric classes require distinct loadable asset source bytes')
    return {'format': 'worker-c230207-electric-source-preflight-v1',
            'source_material_validated': True,
            'live_blueprints_verified': False,
            'review_authenticity_verified': False,
            'original_class_pixels_verified': False,
            'physical_acceptance_claimed': False,
            'bindings': bindings}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--electric-bicycle-review', required=True)
    parser.add_argument('--electric-scooter-review', required=True)
    parser.add_argument('--source-root', required=True)
    args = parser.parse_args()
    print(json.dumps(preflight({
        'electric_bicycle': args.electric_bicycle_review,
        'electric_scooter': args.electric_scooter_review,
    }, Path(args.source_root)), sort_keys=True))
