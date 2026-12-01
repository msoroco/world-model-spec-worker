"""Check the preseal source prototype and its fail-closed archive bindings."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRIPT = HERE / 'preseal-fixture-adapter.py'
FIXTURE = REPO / '.runtime-work/c150142-dec01-preseal-fixture'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    assert str(Path(os.environ.get('SCENARIO_PIPELINE_OUTPUT_ROOT', '')).resolve()).startswith(
        str(REPO / '.runtime-work') + os.sep)
    spec = importlib.util.spec_from_file_location('preseal_adapter', SCRIPT)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    paths = {name: HERE / filename for name, (filename, _) in adapter.ARCHIVES.items()}
    changed = REPO / '.runtime-work/c150142-dec01-preseal-env/tmp/current-long-actor-rle.json'
    changed.parent.mkdir(parents=True, exist_ok=True)
    changed.write_bytes(paths['actors'].read_bytes() + b'\n')
    paths['actors'] = changed
    try:
        adapter.inspect_archives(paths)
    except ValueError as exc:
        assert str(exc) == 'Changed compact source: actors'
    else:
        raise AssertionError('Changed archive accepted')
    try:
        adapter.materialize_presealed(REPO, adapter.RECIPE, FIXTURE)
    except ValueError as exc:
        assert str(exc) == 'Use a fresh .runtime-work fixture'
    else:
        raise AssertionError('Nonfresh output accepted')
    proof_path = HERE / 'current-preseal-fixture-adapter-proof.json'
    proof = json.loads(proof_path.read_text())
    assert proof['status'] == 'passed' and proof['frames'] == 36122
    assert proof['preseal_file_count'] == 36145
    assert proof['capture_evidence_sha256'] == sha(FIXTURE / 'capture/evidence.jsonl')
    assert proof['native_index_sha256'] == sha(FIXTURE / 'capture/native/frames.jsonl')
    assert proof['full_frame_map_sha256'] == sha(FIXTURE / 'video_frames.jsonl')
    assert proof['full_trace_sha256'] == sha(FIXTURE / 'trace.jsonl')
    assert proof['projection']['projected_frame_index_sha256'] == sha(
        FIXTURE / 'capture/native/frames.jsonl')
    for name, expected in proof['static_sources'].items():
        assert sha(FIXTURE / name) == expected
    boundary = {'format': 'c150142-preseal-fixture-adapter-boundary-v1',
                'status': 'passed', 'adapter_sha256': sha(SCRIPT),
                'test_sha256': sha(Path(__file__)),
                'preseal_proof_sha256': sha(proof_path),
                'negative_changed_archive': 'Changed compact source: actors',
                'negative_nonfresh_output': 'Use a fresh .runtime-work fixture',
                'capture_evidence_hash_verified': True,
                'native_index_hash_verified': True,
                'official_public_compatibility_passed': False}
    (HERE / 'current-preseal-fixture-adapter-boundary.json').write_text(
        json.dumps(boundary, sort_keys=True, indent=2) + '\n')
    print(json.dumps({'status': 'passed', 'negatives': 2,
                      'files': proof['preseal_file_count']}, sort_keys=True))


if __name__ == '__main__':
    main()
