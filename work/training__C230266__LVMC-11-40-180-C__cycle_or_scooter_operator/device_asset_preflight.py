"""Check source-backed Native device assets before selecting electric alternatives."""
import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
import stat

ROOT = Path(__file__).resolve().parents[2]
TAXONOMY = ROOT / 'runtime/python/carla_sgg/actors.py'
REQUIRED = ('electric_bicycle', 'electric_scooter')
PINNED_NON_DEVICE_BLUEPRINTS = frozenset({
    'vehicle.bh.crossbike', 'vehicle.diamondback.century',
    'vehicle.gazelle.omafiets', 'vehicle.vespa.zx125',
    'vehicle.micro.microlino', 'vehicle.tesla.cybertruck',
    'vehicle.tesla.model3', 'vehicle.toyota.prius',
})


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def strict_inventory_json(source_bytes):
    def unique_fields(pairs):
        fields = {}
        for key, value in pairs:
            if key in fields:
                raise ValueError('Duplicate electric inventory field: ' + key)
            fields[key] = value
        return fields

    def reject_constant(value):
        raise ValueError('Nonfinite electric inventory number: ' + value)

    return json.loads(source_bytes, object_pairs_hook=unique_fields,
                      parse_constant=reject_constant)


def source_identity(path):
    path = Path(path)
    before_entry, before_file = path.lstat(), path.stat()
    if not stat.S_ISREG(before_file.st_mode):
        raise ValueError('Electric preflight source is not a regular file')
    data = path.read_bytes()
    after_entry, after_file = path.lstat(), path.stat()
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    entry_before = tuple(getattr(before_entry, field) for field in fields)
    entry_after = tuple(getattr(after_entry, field) for field in fields)
    file_before = tuple(getattr(before_file, field) for field in fields)
    file_after = tuple(getattr(after_file, field) for field in fields)
    if entry_before != entry_after or file_before != file_after:
        raise ValueError('Electric preflight source changed during read')
    return (str(path.resolve()), hashlib.sha256(data).hexdigest(),
            entry_after, file_after)


def pinned_taxonomy():
    module = ast.parse(TAXONOMY.read_text())
    maps = {}
    for node in module.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ('base_type_map', 'special_type_map'):
                    maps[target.id] = ast.literal_eval(node.value)
    if set(maps) != {'base_type_map', 'special_type_map'}:
        raise ValueError('Pinned CARLA actor taxonomy unavailable')
    return maps


def validate_supplied_asset(entry):
    if (entry.get('device_class') not in REQUIRED or
            not entry.get('blueprint_id') or
            not entry.get('native_asset_source') or
            not entry.get('native_asset_sha256') or
            not entry.get('legal_class_source') or
            not entry.get('legal_class_sha256') or
            entry.get('original_class_review_required') is not True):
        raise ValueError('Exact electric device asset source/class contract missing')
    if entry['blueprint_id'] in PINNED_NON_DEVICE_BLUEPRINTS:
        raise ValueError('Pinned bicycle, gasoline scooter or electric car cannot be relabeled as an electric cycle')
    if not re.fullmatch(r'vehicle\.[a-zA-Z0-9_.-]+', entry['blueprint_id']):
        raise ValueError('Exact Native vehicle blueprint ID required')
    for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
        path = Path(entry[prefix + '_source'])
        digest = entry[prefix + '_sha256']
        if not path.is_file() or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ValueError('Readable source and SHA-256 required for ' + prefix)
        if sha(path) != digest:
            raise ValueError('Source SHA-256 mismatch for ' + prefix)
    return entry['device_class']


def audit(inventory=None):
    taxonomy_identity = source_identity(TAXONOMY)
    maps = pinned_taxonomy()
    known = {name: kind for name, kind in maps['base_type_map'].items()
             if name.startswith('vehicle.')}
    electric = {name for name, kind in maps['special_type_map'].items()
                if kind == 'electric'}
    inventory_identity = source_identity(inventory) if inventory is not None else None
    supplied = [] if inventory is None else strict_inventory_json(Path(inventory).read_bytes())['assets']
    source_paths = {Path(entry[prefix + '_source']) for entry in supplied
                    for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power')}
    source_snapshot = {path: source_identity(path) for path in source_paths}
    classes = [validate_supplied_asset(entry) for entry in supplied]
    if len(classes) != len(set(classes)):
        raise ValueError('Ambiguous duplicate electric device class')
    blueprints = [entry['blueprint_id'] for entry in supplied]
    if len(blueprints) != len(set(blueprints)):
        raise ValueError('One Native blueprint cannot establish both electric device classes')
    asset_digests = [entry['native_asset_sha256'] for entry in supplied]
    if len(asset_digests) != len(set(asset_digests)):
        raise ValueError('Distinct original Native asset bytes required for electric classes')
    if (source_identity(TAXONOMY) != taxonomy_identity or
            (inventory is not None and source_identity(inventory) != inventory_identity) or
            any(source_identity(path) != expected
                for path, expected in source_snapshot.items())):
        raise ValueError('Electric preflight source changed during audit')
    return {'format': 'c230266-electric-device-asset-preflight-v1',
            'runtime_taxonomy_sha256': taxonomy_identity[1],
            'pinned_bicycle_blueprints': sorted(name for name, kind in known.items()
                                                if kind == 'bicycle'),
            'pinned_electric_blueprints': sorted(electric),
            'source_bound_electric_device_classes': sorted(classes),
            'missing_device_classes': sorted(set(REQUIRED) - set(classes)),
            'ready_for_exact_electric_cases': set(REQUIRED) <= set(classes),
            'physical_and_legal_class_verified': False}


def selftest():
    import tempfile
    with tempfile.TemporaryDirectory(dir=ROOT/'.runtime-work') as folder:
        source = Path(folder)/'native-asset.uasset'
        law = Path(folder)/'class-source.txt'
        source.write_bytes(b'diagnostic only')
        law.write_text('diagnostic only')
        candidate = {'device_class': 'electric_bicycle',
                     'blueprint_id': 'vehicle.custom.verified_ebike',
                     'native_asset_source': str(source),
                     'native_asset_sha256': sha(source),
                     'legal_class_source': str(law),
                     'legal_class_sha256': sha(law),
                     'device_type_source': str(law),
                     'device_type_sha256': sha(law),
                     'motor_power_source': str(law),
                     'motor_power_sha256': sha(law),
                     'original_class_review_required': True}
        if validate_supplied_asset(candidate) != 'electric_bicycle':
            raise AssertionError('Exact electric bicycle asset contract rejected')
        for modified in ({**candidate, 'blueprint_id': 'vehicle.diamondback.century'},
                         {**candidate, 'blueprint_id': 'vehicle.vespa.zx125'},
                         {**candidate, 'blueprint_id': 'vehicle.tesla.model3'},
                         {**candidate, 'native_asset_sha256': '0' * 64},
                         {**candidate, 'legal_class_source': 'not-a-real-source'},
                         {**candidate, 'original_class_review_required': False},
                         {**candidate, 'original_class_review_required': 'false'},
                         {**candidate, 'original_class_review_required': 1}):
            try:
                validate_supplied_asset(modified)
            except ValueError:
                pass
            else:
                raise AssertionError('Invalid electric device evidence accepted')
    print(json.dumps({'selftest': 'passed', 'invalid_evidence_rejections': 8}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--inventory', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--selftest', action='store_true')
    args = parser.parse_args()
    if args.selftest:
        selftest()
        raise SystemExit(0)
    result = audit(args.inventory)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))
