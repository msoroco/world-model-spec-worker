"""Materialize exact selected stop-reference Native primary and fallback bundles."""

import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SUFFIXES = {'stop_no_reference': 'conditional-stop/authored-no-reference.xodr',
            'stop_sign_only': 'conditional-sign/authored-sign-only.xodr'}


STOP_MEASUREMENT = '''\n\ndef measure_stop_reference(analysis: dict) -> dict:
    """Expose the imported-map stop reference as measured context, not law."""
    sources = analysis["sources"]
    return {"value": analysis["stop_reference_observation"],
            "method": "measure_stop_reference",
            "sources": {name: sources[name] for name in
                        ("native_samples.jsonl", "road_geometry.json")}}
'''


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    baseline = json.loads((HERE / 'selected-native/probe_1/construction.json').read_text())
    proposals = {case['case_id']: case for case in
                 json.loads((HERE / 'proposals/cases.json').read_text())['cases']}
    entries = []
    for suffix, road_path in SUFFIXES.items():
        case_id = HERE.name + '__' + suffix
        construction = {key: baseline[key] for key in (
            'law_id', 'cell_id', 'actor', 'recording_description', 'entrypoint')}
        construction['case_id'] = case_id
        construction['status'] = 'selected_delivery_cpu_in_progress'
        files = []
        for item in baseline['files']:
            name = item['path']
            if name == 'config.json':
                config = json.loads(item['content'])
                config.update(case_id=case_id, selected_case_id=case_id,
                              supported_case_ids=[case_id], case_variant='two_cycles',
                              status='selected_delivery_cpu_in_progress',
                              case=proposals[case_id])
                files.append({'path': name, 'content': json.dumps(config, indent=2) + '\n'})
            elif name == 'authored-road.xodr':
                path = HERE / road_path
                files.append({'path': name, 'source': str(path.relative_to(REPO)),
                              'content': path.read_text()})
            elif name in ('runner.py', 'live_capture.py', 'source_bridge.py',
                          'saved_measurement.py', 'finalize.py'):
                path = HERE / 'native' / name
                content = path.read_text()
                if name == 'live_capture.py':
                    old = '''                motion = approach_control(
                    prior_relation["front_to_stop_reference_m"],
                    prior_speed, stopped_near_line, not hold)'''
                    new = '''                motion = variant_motion(
                    {**prior_relation, "video_frame": index}, prior_speed,
                    stopped_near_line, observed_cycles, prior_conflict,
                    reference, approach_control)'''
                    if content.count(old) != 1:
                        raise ValueError('Selected Native control insertion point differs')
                    content = content.replace(old, new)
                    anchor = 'from cycle_controller import FRAMES, RATE_HZ\n'
                    if content.count(anchor) != 1:
                        raise ValueError('Selected Native import insertion point differs')
                    content = content.replace(anchor, anchor + 'from conditional_stop_tick import variant_motion\n')
                    anchor = '                row["controller_hold_request"] = hold\n'
                    if content.count(anchor) != 1:
                        raise ValueError('Selected Native control receipt insertion point differs')
                    content = content.replace(anchor, anchor +
                        '                row["conditional_stop_source_gate"] = motion["source_gate"]\n')
                if name == 'saved_measurement.py':
                    anchor = '        "case_observation": result,\n'
                    replacement = anchor + '''        "stop_reference_observation": {
            "kind": geometry["stop_reference_kind"],
            "coordinate_m": boundary,
            "map_source_sha256": geometry["original_source_sha256"]},
'''
                    if content.count(anchor) != 1:
                        raise ValueError('Saved measurement insertion point differs')
                    content = content.replace(anchor, replacement)
                if name == 'finalize.py':
                    anchor = '\ndef finalize(attempt: Path, output: Path) -> dict:\n'
                    if content.count(anchor) != 1:
                        raise ValueError('Finalizer measurement insertion point differs')
                    content = content.replace(anchor, STOP_MEASUREMENT + anchor)
                    anchor = '    if config["case_id"].endswith(("yield_wait_for_clearance",\n'
                    replacement = '''    if config["case_id"].endswith(("stop_no_reference", "stop_sign_only")):
        measurements["stop_reference"] = measure_stop_reference(analysis)
''' + anchor
                    if content.count(anchor) != 1:
                        raise ValueError('Finalizer output insertion point differs')
                    content = content.replace(anchor, replacement)
                if name in ('live_capture.py', 'saved_measurement.py', 'finalize.py'):
                    files.append({'path': name, 'content': content,
                                  'derived_from': str(path.relative_to(REPO)),
                                  'derived_from_sha256': sha(path)})
                else:
                    files.append({'path': name, 'source': str(path.relative_to(REPO)),
                                  'content': content})
            elif name == 'conditional_stop_tick.py':
                raise ValueError('Unexpected duplicate stop controller module')
            elif name == 'tests/test_draft.py':
                files.append({'path': name, 'content': item['content'].replace(
                    "2 if case.endswith('probe_1') else 1", '2')})
            else:
                files.append(item)
        for module in ('conditional_stop_tick.py', 'conditional_stop_controller.py',
                       'conditional_stop_reference.py', 'conditional_sign_reference.py'):
            source = HERE / 'native' / module
            files.append({'path': module, 'source': str(source.relative_to(REPO)),
                          'content': source.read_text()})
        construction['files'] = files
        target = HERE / 'conditional-stop' / suffix / 'construction.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(construction, indent=2) + '\n')
        fallback = json.loads(json.dumps(construction))
        live = next(item for item in fallback['files'] if item['path'] == 'live_capture.py')
        spawn = 'ego = world.spawn_actor(ego_bp, carla.Transform(\n            carla.Location(x=1.75, y=-30, z=1)'
        if live['content'].count(spawn) != 1:
            raise ValueError('Fallback spawn insertion point differs')
        live['content'] = live['content'].replace(spawn, spawn.replace('y=-30', 'y=-28'))
        fallback_path = HERE / 'conditional-stop' / suffix / 'fallback1-construction.json'
        fallback_path.write_text(json.dumps(fallback, indent=2) + '\n')
        entries.append({'case_id': case_id, 'kind': 'delivery', 'id': 'primary',
                        'construction': str(target.relative_to(HERE / 'conditional-stop')),
                        'construction_sha256': sha(target),
                        'candidates': [{'id': 'fallback1',
                                        'construction': str(fallback_path.relative_to(HERE / 'conditional-stop')),
                                        'construction_sha256': sha(fallback_path)}]})
    manifest = {'format': 'worker-execution-manifest', 'assignment_id': HERE.name,
                'runtime_manifest_sha256': sha(REPO / 'runtime/SOURCE-MANIFEST.json'),
                'status': 'selected_delivery_cpu_in_progress', 'cases': entries}
    target = HERE / 'conditional-stop/conditional-execution-manifest.json'
    target.write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({'cases': len(entries), 'manifest_sha256': sha(target)}))


if __name__ == '__main__':
    main()
