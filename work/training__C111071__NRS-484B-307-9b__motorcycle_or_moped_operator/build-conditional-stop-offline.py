"""Materialize exact, unselected stop-reference Native offline bundles."""

import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SUFFIXES = {'stop_no_reference': 'conditional-stop/authored-no-reference.xodr',
            'stop_sign_only': 'conditional-sign/authored-sign-only.xodr'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    baseline = json.loads((HERE / 'selected-native/probe_1/construction.json').read_text())
    entries = []
    for suffix, road_path in SUFFIXES.items():
        case_id = HERE.name + '__' + suffix
        construction = {key: baseline[key] for key in (
            'law_id', 'cell_id', 'actor', 'recording_description', 'entrypoint')}
        construction['case_id'] = case_id
        construction['status'] = 'conditional_cpu_offline_unselected'
        files = []
        for item in baseline['files']:
            name = item['path']
            if name == 'config.json':
                config = json.loads(item['content'])
                config.update(case_id=case_id, selected_case_id=case_id,
                              supported_case_ids=[case_id], case_variant='two_cycles',
                              status='conditional_cpu_offline_unselected')
                files.append({'path': name, 'content': json.dumps(config, indent=2) + '\n'})
            elif name == 'authored-road.xodr':
                path = HERE / road_path
                files.append({'path': name, 'source': str(path.relative_to(REPO)),
                              'content': path.read_text()})
            elif name in ('runner.py', 'live_capture.py', 'source_bridge.py'):
                path = HERE / 'native' / name
                files.append({'path': name, 'source': str(path.relative_to(REPO)),
                              'content': path.read_text()})
            elif name == 'tests/test_draft.py':
                files.append({'path': name, 'content': item['content'].replace(
                    "2 if case.endswith('probe_1') else 1", '2')})
            else:
                files.append(item)
        construction['files'] = files
        target = HERE / 'conditional-stop' / suffix / 'construction.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(construction, indent=2) + '\n')
        entries.append({'case_id': case_id, 'kind': 'delivery', 'id': 'primary',
                        'construction': str(target.relative_to(HERE / 'conditional-stop')),
                        'construction_sha256': sha(target)})
    manifest = {'format': 'worker-execution-manifest', 'assignment_id': HERE.name,
                'runtime_manifest_sha256': sha(REPO / 'runtime/SOURCE-MANIFEST.json'),
                'status': 'conditional_cpu_offline_unselected', 'cases': entries}
    target = HERE / 'conditional-stop/conditional-execution-manifest.json'
    target.write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'cases': len(entries), 'manifest_sha256': sha(target)}))


if __name__ == '__main__':
    main()
