"""Fail closed before promoting conditional electric constructions to delivery.

This checks source provenance and review bindings. It cannot establish that a
CARLA server can spawn an asset or that the physical recording will succeed.
"""
import argparse
import hashlib
import json
import math
import re
import unicodedata
from datetime import date
from pathlib import Path

from device_asset_preflight import audit, source_identity

HERE = Path(__file__).resolve().parent
CLASSES = ('electric_bicycle', 'electric_scooter')
SOURCES = ('native_asset', 'legal_class', 'device_type', 'motor_power', 'rider_mount')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strict_json(source_bytes):
    """Reject ambiguous source fields and nonfinite numbers before review."""
    def unique_fields(pairs):
        fields = {}
        for key, value in pairs:
            require(key not in fields, 'Duplicate electric selection source field: ' + key)
            fields[key] = value
        return fields

    def reject_constant(value):
        raise ValueError('Nonfinite electric selection source number: ' + value)

    return json.loads(source_bytes, object_pairs_hook=unique_fields,
                      parse_constant=reject_constant)


def valid_review_date(value):
    if not isinstance(value, str) or re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def normalized_reviewer_name(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()


def registration_binding(path, expected_sha256, device_class, blueprint_id,
                         asset_sha256):
    """Parse the exact registration bytes whose hash the review supplied."""
    try:
        source_bytes = Path(path).read_bytes()
        require(hashlib.sha256(source_bytes).hexdigest() == expected_sha256,
                'Original Native blueprint registration source changed')
        declaration = strict_json(source_bytes)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('Original Native blueprint registration declaration unreadable') from exc
    require(isinstance(declaration, dict) and
            declaration.get('format') == 'c230266-native-blueprint-registration-v1' and
            declaration.get('device_class') == device_class and
            declaration.get('blueprint_id') == blueprint_id and
            declaration.get('native_asset_sha256') == asset_sha256 and
            declaration.get('source_kind') == 'original_native_registry_export' and
            declaration.get('fixture_only') is False,
            'Original Native blueprint registration does not bind asset bytes')
    return declaration


def validate(inventory_path, review_path):
    inventory_path, review_path = Path(inventory_path), Path(review_path)
    inventory_identity = source_identity(inventory_path)
    review_identity = source_identity(review_path)
    inventory_bytes = inventory_path.read_bytes()
    inventory_sha256 = hashlib.sha256(inventory_bytes).hexdigest()
    require(source_identity(inventory_path) == inventory_identity,
            'Original electric selection inventory changed during validation')
    inventory = strict_json(inventory_bytes)
    review_bytes = review_path.read_bytes()
    review_sha256 = hashlib.sha256(review_bytes).hexdigest()
    require(source_identity(review_path) == review_identity,
            'Original electric selection review changed during validation')
    review = strict_json(review_bytes)
    source_snapshot = {inventory_path: inventory_identity,
                       review_path: review_identity}
    for asset in inventory.get('assets', []) if isinstance(inventory, dict) else []:
        if not isinstance(asset, dict):
            continue
        for prefix in SOURCES:
            source = asset.get(prefix + '_source')
            expected = asset.get(prefix + '_sha256')
            if not isinstance(source, str) or not isinstance(expected, str):
                continue
            path = Path(source)
            identity = source_identity(path)
            require(identity[1] == expected and
                    (path not in source_snapshot or source_snapshot[path] == identity),
                    'Original electric selection source changed before asset audit')
            source_snapshot[path] = identity
    for row in review.get('classes', []) if isinstance(review, dict) else []:
        registration = row.get('native_blueprint_registration') if isinstance(row, dict) else None
        if not isinstance(registration, dict):
            continue
        source, expected = registration.get('source'), registration.get('sha256')
        if not isinstance(source, str) or not isinstance(expected, str):
            continue
        path = Path(source)
        identity = source_identity(path)
        require(identity[1] == expected and
                (path not in source_snapshot or source_snapshot[path] == identity),
                'Original electric selection source changed before asset audit')
        source_snapshot[path] = identity
    preflight = audit(inventory_path)
    require(all(path.is_file() and source_identity(path) == expected
                for path, expected in source_snapshot.items()),
            'Original electric selection source changed during asset audit')
    require(preflight['ready_for_exact_electric_cases'],
            'Two distinct source-bound electric asset entries required')

    def pin_source(path, expected):
        path = Path(path)
        identity = source_identity(path)
        require(identity[1] == expected,
                'Original electric selection source changed during validation')
        require(path not in source_snapshot or source_snapshot[path] == identity,
                'Original electric selection source identity differs')
        source_snapshot[path] = identity
    require(review.get('format') == 'c230266-original-electric-source-review-v1',
            'Original electric source review format missing')
    require(review.get('assignment_id') == HERE.name,
            'Original electric review binds another assignment')
    require(review.get('inventory_sha256') == inventory_sha256,
            'Original electric review binds stale inventory')
    reviewer, author, method = (review.get('reviewer'), review.get('asset_author'),
                                review.get('method'))
    require(isinstance(reviewer, str) and reviewer.strip() and
            isinstance(author, str) and author.strip() and
            isinstance(method, str) and method.strip() and
            valid_review_date(review.get('review_date')) and
            normalized_reviewer_name(reviewer) != normalized_reviewer_name(author),
            'Independent reviewer, method and real review date required')
    rows = review.get('classes')
    require(isinstance(rows, list) and len(rows) == 2 and
            all(isinstance(row, dict) for row in rows) and
            {row.get('device_class') for row in rows} == set(CLASSES),
            'Separate original source review required for both electric classes')
    assets = {row['device_class']: row for row in inventory['assets']}
    require(len({assets[k]['native_asset_sha256'] for k in CLASSES}) == 2,
            'Distinct original Native asset bytes required for electric classes')
    for row in rows:
        device_class = row['device_class']
        asset = assets[device_class]
        require(row.get('blueprint_id') == asset['blueprint_id'],
                'Original review blueprint differs: ' + device_class)
        require(row.get('original_source') is True and
                row.get('synthetic_or_placeholder') is False,
                'Original asset provenance review incomplete: ' + device_class)
        require(row.get('class_conclusion') == device_class and
                row.get('device_type_reviewed') is True and
                row.get('motor_power_reviewed') is True,
                'Independent electric type, power and class review incomplete: ' + device_class)
        findings = row.get('source_findings')
        require(isinstance(findings, dict) and
                isinstance(row.get('limitations'), str) and
                row['limitations'].strip(),
                'Original source findings and limitations required: ' + device_class)
        refs = row.get('source_sha256') or {}
        for prefix in SOURCES:
            source = asset.get(prefix + '_source')
            expected = asset.get(prefix + '_sha256')
            require(isinstance(source, str) and Path(source).is_file() and
                    isinstance(expected, str) and refs.get(prefix) == expected,
                    'Original electric review source changed: ' + prefix)
            pin_source(source, expected)
            require(sha(source) == expected,
                    'Original electric review source changed: ' + prefix)
        for prefix in ('legal_class', 'device_type', 'motor_power'):
            finding = findings.get(prefix)
            require(isinstance(finding, dict) and
                    isinstance(finding.get('excerpt'), str) and len(finding['excerpt']) >= 8 and
                    isinstance(finding.get('finding'), str) and finding['finding'].strip() and
                    finding['excerpt'].encode('utf-8') in Path(asset[prefix + '_source']).read_bytes(),
                    'Original electric review excerpt not in source: ' + prefix)
        mount = row.get('rider_mount')
        offset = mount.get('offset_xyz_m') if isinstance(mount, dict) else None
        yaw = mount.get('yaw_deg') if isinstance(mount, dict) else None
        require(isinstance(mount, dict) and
                set(mount) == {'source_path', 'source_sha256', 'locator',
                               'offset_xyz_m', 'yaw_deg'} and
                mount['source_path'] == asset['rider_mount_source'] and
                mount['source_sha256'] == refs['rider_mount'] and
                isinstance(mount['locator'], str) and mount['locator'].strip() and
                mount['locator'].encode('utf-8') in
                Path(mount['source_path']).read_bytes(),
                'Original electric rider mount source binding required: ' + device_class)
        require(isinstance(offset, list) and len(offset) == 3 and
                all(type(value) in (int, float) and math.isfinite(value) and
                    abs(value) <= 3 for value in offset) and
                type(yaw) in (int, float) and math.isfinite(yaw) and abs(yaw) <= 180,
                'Finite bounded electric rider mount geometry required: ' + device_class)
        registration = row.get('native_blueprint_registration') or {}
        source = registration.get('source')
        require(source and Path(source).is_file() and
                isinstance(registration.get('sha256'), str) and
                registration.get('blueprint_id') == asset['blueprint_id'],
                'Original Native blueprint registration source missing: ' + device_class)
        pin_source(source, registration['sha256'])
        registration_binding(source, registration['sha256'], device_class,
                             asset['blueprint_id'],
                             asset['native_asset_sha256'])
    require(all(path.is_file() and source_identity(path) == expected
                for path, expected in source_snapshot.items()),
            'Original electric selection source changed during validation')
    return {'format': 'c230266-electric-selection-gate-v1',
            'assignment_id': HERE.name,
            'inventory_sha256': inventory_sha256,
            'review_sha256': review_sha256,
            'reviewed_classes': list(CLASSES),
            'source_review_passed': True,
            'native_spawn_and_physical_capture_unverified': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--review', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(validate(args.inventory, args.review), sort_keys=True))
