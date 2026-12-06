"""Read-only source preflight for both electric classes before live CARLA binding.

Passing this preflight proves referenced bytes and review schema only. A local
Native blueprint readback and original pixel review are separate requirements.
"""
import argparse
import hashlib
import json
from pathlib import Path

from electric_asset import validate_review_sources
from electric_runner import mounted_operator_plan


def preflight(review_paths: dict, source_root: Path) -> dict:
    classes = ('electric_bicycle', 'electric_scooter')
    if set(review_paths) != set(classes):
        raise ValueError('Both exact electric class reviews required')
    source_root = Path(source_root).resolve()
    bindings = {}
    review_snapshots = {}
    source_identities = {}
    for kind in classes:
        path = Path(review_paths[kind])
        resolved = path.resolve()
        if not path.is_file():
            raise ValueError(f'Missing {kind} class review file')
        review_bytes = path.read_bytes()
        review_snapshots[path] = (resolved, hashlib.sha256(review_bytes).hexdigest())
        review = json.loads(review_bytes)
        refs = review.get('source_refs') if isinstance(review, dict) else None
        for ref in refs if isinstance(refs, list) else ():
            relative = ref.get('path') if isinstance(ref, dict) else None
            if isinstance(relative, str):
                source = source_root / relative
                identity = source.resolve()
                if relative in source_identities and source_identities[relative] != identity:
                    raise ValueError('Electric class source changed during both-class preflight')
                source_identities[relative] = identity
        bindings[kind] = validate_review_sources(kind, review, source_root)
        bindings[kind]['rider_mount_review'] = mounted_operator_plan(review, bindings[kind], source_root)
    if bindings[classes[0]]['blueprint_id'] == bindings[classes[1]]['blueprint_id']:
        raise ValueError('Distinct electric device class assets required')
    if (bindings[classes[0]]['loadable_asset_source_ref']['sha256'] ==
            bindings[classes[1]]['loadable_asset_source_ref']['sha256']):
        raise ValueError('Distinct electric classes require distinct loadable asset source bytes')
    for path, (resolved, expected) in review_snapshots.items():
        if (path.resolve() != resolved or not path.is_file() or
                hashlib.sha256(path.read_bytes()).hexdigest() != expected):
            raise ValueError('Electric class review changed during both-class preflight')
    for binding in bindings.values():
        for relative, expected in binding['review_source_sha256'].items():
            source = source_root / relative
            path = source.resolve()
            if (path != source_identities.get(relative) or
                    source_root not in path.parents or not path.is_file() or
                    hashlib.sha256(path.read_bytes()).hexdigest() != expected):
                raise ValueError('Electric class source changed during both-class preflight')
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
