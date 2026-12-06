"""Source-gated electric cycle and scooter construction for C230207.

An ordinary cycle with a changed label is not evidence of an electric device.
This module checks the proposed asset before spawning it. Original device and
rider pixels still need independent review after a Native recording.
"""
from __future__ import annotations

import hashlib
import json
import re
import stat
import unicodedata
from datetime import date
from pathlib import Path


ELECTRIC_CLASSES = frozenset({'electric_bicycle', 'electric_scooter'})
ASSET_SOURCE_SUFFIXES = frozenset({
    '.uasset', '.umap', '.pak', '.fbx', '.glb', '.gltf', '.obj', '.usd', '.dae', '.py',
})
ORDINARY_BICYCLES = frozenset({
    'vehicle.bh.crossbike', 'vehicle.diamondback.century',
    'vehicle.gazelle.omafiets',
})
KNOWN_NON_DEVICE_BLUEPRINTS = ORDINARY_BICYCLES | frozenset({
    'vehicle.vespa.zx125',
    'vehicle.micro.microlino', 'vehicle.tesla.cybertruck',
    'vehicle.tesla.model3', 'vehicle.toyota.prius',
})


def review_digest(review: dict) -> str:
    return hashlib.sha256(json.dumps(review, sort_keys=True, separators=(',', ':'))
                          .encode('utf-8')).hexdigest()


def _unique_json_object(pairs):
    declaration = {}
    for key, value in pairs:
        if key in declaration:
            raise ValueError('Duplicate Native blueprint registration field: ' + key)
        declaration[key] = value
    return declaration


def _read_source_identity(path: Path):
    path = path.parent.resolve() / path.name
    before_link, before = path.lstat(), path.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('Reviewed electric source is not a regular file')
    data = path.read_bytes()
    after_link, after = path.lstat(), path.stat()
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    link_before = tuple(getattr(before_link, field) for field in fields)
    link_after = tuple(getattr(after_link, field) for field in fields)
    file_before = tuple(getattr(before, field) for field in fields)
    file_after = tuple(getattr(after, field) for field in fields)
    if link_before != link_after or file_before != file_after:
        raise ValueError('Reviewed electric source changed during read')
    return data, (str(path.resolve()), hashlib.sha256(data).hexdigest(),
                  link_after, file_after)


def _source_identities(bound: dict, source_root: Path) -> dict:
    root = Path(source_root).resolve()
    identities = {}
    for relative in bound['review_source_sha256']:
        source = root / relative
        resolved = source.resolve()
        if root not in resolved.parents or not resolved.is_file():
            raise ValueError('Reviewed electric source disappeared before spawn')
        _, identities[relative] = _read_source_identity(source)
    return identities


def _valid_review_date(value) -> bool:
    if not isinstance(value, str) or re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _normalized_reviewer_name(value: str) -> str:
    return unicodedata.normalize('NFKC', value).strip().casefold()


def _evidence_source(name: str, evidence, bound: dict, source_bytes: dict) -> str:
    if not isinstance(evidence, dict) or set(evidence) != {
            'source_path', 'source_sha256', 'locator', 'finding'}:
        raise ValueError('Structured source-backed ' + name + ' evidence required')
    path = evidence.get('source_path')
    if (not isinstance(path, str) or path not in bound or
            bound[path] != evidence.get('source_sha256') or
            not isinstance(evidence.get('locator'), str) or
            not evidence['locator'].strip() or
            not isinstance(evidence.get('finding'), str) or
            not evidence['finding'].strip()):
        raise ValueError('Unbound or empty ' + name + ' evidence source')
    if Path(path).suffix.lower() not in {'.txt', '.md', '.json', '.py'}:
        raise ValueError('Textual ' + name + ' review source required')
    try:
        content = source_bytes[path].decode('utf-8')
    except UnicodeError as error:
        raise ValueError('Unreadable textual ' + name + ' review source') from error
    if evidence['locator'] not in content or evidence['finding'] not in content:
        raise ValueError('Unlocated ' + name + ' review evidence or finding')
    return path


def validate_review_sources(machine_class: str, review: dict, source_root: Path,
                            source_identity_out: dict | None = None) -> dict:
    """Check review and source bytes before a live Native blueprint is available."""
    if machine_class not in ELECTRIC_CLASSES:
        raise ValueError('Unknown electric device class')
    if not isinstance(review, dict) or review.get('machine_class') != machine_class:
        raise ValueError('Exact electric device class review required')
    blueprint_id = review.get('blueprint_id')
    if (not isinstance(blueprint_id, str) or not blueprint_id.startswith('vehicle.')
            or blueprint_id in KNOWN_NON_DEVICE_BLUEPRINTS):
        raise ValueError('Ordinary bicycle, gasoline scooter, electric car or unspecified electric blueprint rejected')
    reviewer, author = review.get('reviewer'), review.get('asset_author')
    if (review.get('source_kind') != 'reviewed_native_asset'
            or not isinstance(reviewer, str) or not reviewer.strip()
            or not isinstance(author, str) or not author.strip()
            or _normalized_reviewer_name(reviewer) == _normalized_reviewer_name(author)
            or not _valid_review_date(review.get('review_date'))
            or review.get('classification_conclusion') != machine_class):
        raise ValueError('Independent class-specific asset review required')
    if not review.get('power_source_evidence') or not review.get('device_geometry_evidence'):
        raise ValueError('Electric power and device geometry source review required')
    refs = review.get('source_refs')
    if not isinstance(refs, list) or not refs:
        raise ValueError('Source-hashed asset references required')
    asset_ref = review.get('loadable_asset_source_ref')
    if not isinstance(asset_ref, dict) or set(asset_ref) != {'path', 'sha256'}:
        raise ValueError('Exact loadable asset source reference required')
    asset_path = asset_ref.get('path')
    if (not isinstance(asset_path, str) or
            Path(asset_path).suffix.lower() not in ASSET_SOURCE_SUFFIXES):
        raise ValueError('Loadable asset or Native implementation source required')
    source_root = Path(source_root).resolve()
    bound = {}
    source_bytes = {}
    source_identities = {}
    resolved_sources = set()
    for ref in refs:
        relative = ref.get('path') if isinstance(ref, dict) else None
        if not isinstance(relative, str) or not relative:
            raise ValueError('Asset source path required')
        source = (source_root / relative).resolve()
        if source_root not in source.parents or not source.is_file():
            raise ValueError('Asset source outside source root or missing')
        data, identity = _read_source_identity(source_root / relative)
        digest = hashlib.sha256(data).hexdigest()
        if digest != ref.get('sha256') or relative in bound or source in resolved_sources:
            raise ValueError('Asset source hash changed or duplicated')
        bound[relative] = digest
        source_bytes[relative] = data
        source_identities[relative] = identity
        resolved_sources.add(source)
    if bound.get(asset_path) != asset_ref.get('sha256'):
        raise ValueError('Loadable asset source is not bound to reviewed sources')
    registry_ref = review.get('native_blueprint_registration')
    if (not isinstance(registry_ref, dict) or
            set(registry_ref) != {'path', 'sha256'} or
            not isinstance(registry_ref.get('path'), str) or
            Path(registry_ref['path']).suffix.lower() != '.json' or
            registry_ref['path'] == asset_path or
            bound.get(registry_ref['path']) != registry_ref.get('sha256')):
        raise ValueError('Source-bound Native blueprint registration required')
    try:
        registry = json.loads(source_bytes[registry_ref['path']].decode('utf-8'),
                              object_pairs_hook=_unique_json_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError('Native blueprint registration declaration unreadable') from error
    if (not isinstance(registry, dict) or
            registry.get('format') != 'worker-c230207-native-blueprint-registration-v1' or
            registry.get('source_kind') != 'original_native_registry_export' or
            registry.get('fixture_only') is not False or
            registry.get('machine_class') != machine_class or
            registry.get('blueprint_id') != blueprint_id or
            registry.get('loadable_asset_sha256') != asset_ref['sha256']):
        raise ValueError('Native blueprint registration does not bind exact asset bytes')
    power_path = _evidence_source('power', review['power_source_evidence'], bound, source_bytes)
    geometry_path = _evidence_source('geometry', review['device_geometry_evidence'], bound, source_bytes)
    _require_current_sources({'review_source_sha256': bound}, source_root)
    if _source_identities({'review_source_sha256': bound}, source_root) != source_identities:
        raise ValueError('Reviewed electric source changed during validation')
    if source_identity_out is not None:
        source_identity_out.update(source_identities)
    return {'machine_class': machine_class, 'blueprint_id': blueprint_id,
            'review_source_sha256': bound, 'review_sha256': review_digest(review),
            'loadable_asset_source_ref': dict(asset_ref),
            'native_blueprint_registration': dict(registry_ref),
            'power_evidence_source': power_path,
            'geometry_evidence_source': geometry_path,
            'classification_review_bound': True,
            'live_blueprint_verified': False,
            'original_class_pixels_verified': False,
            'original_rider_posture_verified': False,
            'legal_verdict_claimed': False}


def bind_asset(library, machine_class: str, review: dict, source_root: Path,
               source_identity_out: dict | None = None) -> dict:
    """Bind source-reviewed class to the exact live Native blueprint identity."""
    source_identities = {}
    bound = validate_review_sources(machine_class, review, source_root,
                                    source_identities)
    matches = [item for item in library.filter(bound['blueprint_id'])
               if item.id == bound['blueprint_id']]
    if len(matches) != 1:
        raise ValueError('Exact reviewed electric blueprint unavailable in Native library')
    if _source_identities(bound, source_root) != source_identities:
        raise ValueError('Reviewed electric source identity changed during Native lookup')
    if source_identity_out is not None:
        source_identity_out.update(source_identities)
    return {**bound, 'live_blueprint_verified': True}


def _require_current_sources(bound: dict, source_root: Path,
                             identities: dict | None = None) -> None:
    """Keep the live spawn bound to the exact bytes that passed source review."""
    root = Path(source_root).resolve()
    for relative, expected in bound['review_source_sha256'].items():
        source = (root / relative).resolve()
        if root not in source.parents or not source.is_file():
            raise ValueError('Reviewed electric source disappeared before spawn')
        if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise ValueError('Reviewed electric source changed before spawn')
    if identities is not None and _source_identities(bound, source_root) != identities:
        raise ValueError('Reviewed electric source identity changed before spawn')


def spawn_asset(world, machine_class: str, review: dict, source_root: Path, transform,
                role_name: str | None = None,
                source_identity_out: dict | None = None):
    source_identities = {}
    bound = bind_asset(world.get_blueprint_library(), machine_class, review,
                       source_root, source_identities)
    blueprint = world.get_blueprint_library().find(bound['blueprint_id'])
    if blueprint.id != bound['blueprint_id']:
        raise ValueError('Live blueprint identity changed')
    if role_name is not None:
        if not role_name.startswith('c230207_') or not blueprint.has_attribute('role_name'):
            raise ValueError('Electric Native role attribute unavailable')
        blueprint.set_attribute('role_name', role_name)
        if str(blueprint.get_attribute('role_name')) != role_name:
            raise ValueError('Electric Native blueprint role readback changed')
    _require_current_sources(bound, source_root, source_identities)
    actor = world.spawn_actor(blueprint, transform)
    if actor is None or actor.type_id != bound['blueprint_id']:
        if actor is not None:
            actor.destroy()
        raise ValueError('Spawned device differs from reviewed electric blueprint')
    if role_name is not None and actor.attributes.get('role_name') != role_name:
        actor.destroy()
        raise ValueError('Spawned electric role differs from reviewed assignment')
    try:
        _require_current_sources(bound, source_root, source_identities)
    except ValueError:
        actor.destroy()
        raise
    if source_identity_out is not None:
        source_identity_out.update(source_identities)
    return actor, {**bound, 'native_actor_id': actor.id}
