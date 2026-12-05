"""Saved-only C177626-to-NRS-484B.410 entry measurement for a future eligible cell.

The source bundle, citations and original review are inputs. This command does
not authorize a supplemental assignment or determine statutory safety.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from bridge_entry_source import derive, verify_review
from entry_boundary import _source, audit
from entry_media_audit import audit as audit_media


def digest(data):
    return hashlib.sha256(data).hexdigest()


def measure(actors_path, frame_map_path, source_review_path, manifest_path, output_path,
            original_attempt=None):
    actors_path = Path(actors_path).resolve()
    frame_map_path = Path(frame_map_path).resolve()
    source_review_path = Path(source_review_path).resolve()
    manifest_path = Path(manifest_path).resolve()
    output_path = Path(output_path).resolve()
    if output_path.exists():
        raise ValueError('Use a fresh saved entry measurement output')
    media = None
    if original_attempt is not None:
        attempt = Path(original_attempt).resolve()
        expected_files = {'private-entry-actors.jsonl': actors_path,
                          'entry-camera-frames.jsonl': frame_map_path,
                          'private-entry-review.json': source_review_path}
        if any((attempt / name).resolve() != path for name, path in expected_files.items()):
            raise ValueError('Entry measurement sources differ from original attempt')
        media = audit_media(attempt, native_required=True)
    manifest = json.loads(manifest_path.read_text())
    sources = manifest.get('sources')
    names = {'private_origin', 'public_highway', 'boundary', 'pre_movement_review'}
    if not isinstance(sources, dict) or set(sources) != names:
        raise ValueError('Entry boundary requires four independent sources')
    verified = {name: Path(_source(manifest_path.parent, sources[name], name))
                for name in sorted(names)}
    boundary = json.loads(verified['boundary'].read_text())
    if boundary.get('state') != 'Nevada' or boundary.get('boundary_kind') != 'private_to_public_highway':
        raise ValueError('Cited Nevada private-to-public highway boundary missing')
    bridged = derive(actors_path.read_bytes(), frame_map_path.read_bytes(),
                     boundary.get('point_xy_m'), boundary.get('toward_public_highway_unit_xy'))
    review = verify_review(source_review_path.read_bytes(), bridged)
    rows = bridged.pop('rows')
    trace_bytes = ''.join(json.dumps(row, sort_keys=True, allow_nan=False) + '\n'
                          for row in rows).encode()
    trace_sha = digest(trace_bytes)
    if manifest.get('trace_sha256') not in (None, trace_sha):
        raise ValueError('Cited entry manifest binds a different original trace')
    temp_root = Path(os.environ['TMPDIR']).resolve()
    with tempfile.TemporaryDirectory(prefix='c227853-saved-entry-', dir=temp_root) as name:
        root = Path(name)
        local = dict(manifest)
        local['trace_sha256'] = trace_sha
        local['sources'] = {}
        for source_name in sorted(names):
            source_path = root / (source_name + verified[source_name].suffix)
            shutil.copyfile(verified[source_name], source_path)
            local['sources'][source_name] = dict(sources[source_name], path=source_path.name)
        local_manifest = root / 'manifest.json'
        local_trace = root / 'trace.jsonl'
        local_manifest.write_text(json.dumps(local, sort_keys=True) + '\n')
        local_trace.write_bytes(trace_bytes)
        result = audit(local_manifest, local_trace)
    result.pop('bound_sources')
    result.update({'format': 'nrs-484b-410-entry-saved-measure-v1',
                   'source_case_id': review['source_case_id'],
                   'source_review_sha256': review['source_review_sha256'],
                   'actor_source_sha256': bridged['actor_source_sha256'],
                   'frame_map_source_sha256': bridged['frame_map_source_sha256'],
                   'trace_sha256': trace_sha, 'frame_count': bridged['frame_count'],
                   'cited_sources': {key: {'citation': sources[key]['citation'],
                                          'sha256': sources[key]['sha256']}
                                     for key in sorted(names)},
                   'synthetic_or_original_source_status': 'unclassified',
                   'supplemental_binding_authorized': False})
    if media is not None:
        result['original_media_audit'] = media
    output_path.write_text(json.dumps(result, sort_keys=True, allow_nan=False) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--actors', required=True, type=Path)
    parser.add_argument('--frame-map', required=True, type=Path)
    parser.add_argument('--source-review', required=True, type=Path)
    parser.add_argument('--boundary-manifest', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--original-attempt', type=Path)
    args = parser.parse_args()
    result = measure(args.actors, args.frame_map, args.source_review,
                     args.boundary_manifest, args.output, args.original_attempt)
    print(json.dumps({'passed': result['passed'], 'source_case_id': result['source_case_id'],
                      'frame_count': result['frame_count'],
                      'trace_sha256': result['trace_sha256'],
                      'supplemental_binding_authorized': False}, sort_keys=True))


if __name__ == '__main__':
    main()
