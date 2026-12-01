"""Exercise the two conditional Native controllers and their materialized bundles."""

import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'native'))
from conditional_stop_tick import variant_motion
from live_capture import approach_control


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reject(call):
    try:
        call()
    except (ValueError, KeyError, TypeError):
        return
    raise AssertionError('Unsafe conditional Native control accepted')


def run():
    entries = json.loads((HERE / 'conditional-stop/conditional-execution-manifest.json').read_text())['cases']
    assert len(entries) == 2
    results = []
    for entry in entries:
        stem = entry['case_id'].split('__')[-1]
        construction = HERE / 'conditional-stop' / entry['construction']
        assert sha(construction) == entry['construction_sha256']
        files = {row['path']: row['content'] for row in json.loads(construction.read_text())['files']}
        live_entry = next(row for row in json.loads(construction.read_text())['files']
                          if row['path'] == 'live_capture.py')
        assert live_entry['derived_from'] == str((HERE / 'native/live_capture.py').relative_to(HERE.parents[1]))
        assert live_entry['derived_from_sha256'] == sha(HERE / 'native/live_capture.py')
        assert 'source' not in live_entry
        assert 'from conditional_stop_tick import variant_motion' in files['live_capture.py']
        assert files['live_capture.py'].count('motion = variant_motion(') == 1
        assert 'row["conditional_stop_source_gate"] = motion["source_gate"]' in files['live_capture.py']
        assert files['conditional_stop_tick.py'] == (HERE / 'native/conditional_stop_tick.py').read_text()
        for name in ('runner.py', 'live_capture.py', 'conditional_stop_tick.py',
                     'conditional_stop_controller.py', 'conditional_stop_reference.py',
                     'conditional_sign_reference.py'):
            compile(files[name], name, 'exec')
        reference_y = -7.0 if stem == 'stop_no_reference' else -14.0
        branch = 'no_reference' if stem == 'stop_no_reference' else 'sign_only'
        reference = {'stop_reference_branch': branch,
                     'map_sha256': hashlib.sha256(files['authored-road.xodr'].encode()).hexdigest(),
                     'stop_reference_y_m': reference_y, 'junction_entry_y_m': -7.0}
        approach = {'front_to_stop_reference_m': 10.0, 'video_frame': 0}
        drive = variant_motion(approach, 2.0, False, 0, False, reference,
                               approach_control)
        assert drive['source_gate']['source_branch'] == branch
        assert drive['source_gate']['map_sha256'] == reference['map_sha256']
        near = {'front_y_m': reference_y - 1.0, 'video_frame': 100}
        hold = variant_motion(near, 0.0, True, 1, False, reference,
                              approach_control)
        assert hold['brake'] == 1.0 and hold['source_gate']['request_brake']
        conflict = variant_motion(near, 0.0, True, 2, True, reference,
                                  approach_control)
        assert conflict['brake'] == 1.0 and conflict['source_gate']['request_brake']
        release = variant_motion(near, 0.0, True, 2, False, reference,
                                 approach_control)
        assert release['throttle'] > 0 and not release['source_gate']['request_brake']
        reject(lambda: variant_motion({'front_y_m': reference_y + 0.01, 'video_frame': 100},
                                      0.0, True, 1, False, reference, approach_control))
        reject(lambda: variant_motion({'front_y_m': reference_y - 1.0, 'video_frame': 600},
                                      0.0, True, 1, False, reference, approach_control))
        reject(lambda: variant_motion({'front_y_m': reference_y - 1.0, 'video_frame': 100},
                                      float('nan'), True, 1, False, reference, approach_control))
        reject(lambda: variant_motion({'video_frame': 100}, 0.0, True, 1, False,
                                      reference, approach_control))
        reject(lambda: variant_motion({**near, 'source_map_sha256': '0' * 64},
                                      0.0, True, 1, False, reference, approach_control))
        results.append({'case_id': entry['case_id'], 'construction_sha256': sha(construction),
                        'branch': branch, 'positive_requests': 4,
                        'negative_rejections': 5})
    proof = {'format': 'c111071-conditional-native-control-cpu-proof',
             'source_kind': 'synthetic_native_shaped_diagnostic',
             'original_native_observed': False,
             'selected_delivery_claimed': False,
             'results': results}
    target = HERE / 'conditional-stop/variant-native-control-proof.json'
    target.write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n')
    log = HERE / 'conditional-stop/variant-native-control-cpu.log'
    log.write_text('Two conditional stop-reference Native controls: 8 positive requests and 10 negative rejections passed.\n')
    print(json.dumps({'proof': str(target.relative_to(HERE)), 'sha256': sha(target),
                      'log_sha256': sha(log)}))


if __name__ == '__main__':
    run()
