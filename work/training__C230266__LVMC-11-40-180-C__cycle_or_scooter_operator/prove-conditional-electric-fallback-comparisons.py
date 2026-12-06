"""Exercise exact unselected electric fallback comparisons with synthetic rows.

This CPU diagnostic cannot supply original electric assets, source review,
physical observations, or a delivery receipt.
"""
import copy
import hashlib
import json
from pathlib import Path
import shutil

from electric_case_factory import build, write_inline_bundles
from electric_original_comparison_audit import PAIRS, compare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FALLBACK_KNOBS = {
    'fallback1': ('rider_target_speed_mps', 1.7),
    'fallback2': ('pedestrian_target_speed_mps', 0.65),
    'fallback3': ('rider_start_x_m', -14),
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def synthetic_item(config, measured):
    pause_requested = config['target_request']['pause_requested']
    def rider_x(frame):
        return float(frame if not pause_requested or frame < 80 else
                     80 if frame < 85 else frame - 4)
    return {
        'config': config,
        'result': {'measured_values': measured},
        'review': {'rider_speaker_placement_reviewed': True,
                   'rider_speaker_device_sha256': '1' * 64},
        'microphone_contract': {'device': 'hw:cpu-test',
            'sample_rate_hz': 8000, 'channels': 1,
            'pcm_path': 'pedestrian-microphone.s16le'},
        'road_sha256': 'synthetic-road',
        'map': {'lane_id': -2},
        'actors': [
            {'video_frame': frame,
             'rider_xyz_m': [rider_x(frame), 0.0, 0.0],
             'rider_velocity_xyz_mps': [0.0, 0.0, 0.0] if
             pause_requested and 80 <= frame < 85 else [1.0, 0.0, 0.0],
             'pedestrian_velocity_xyz_mps': [0.0, 0.0, 0.0],
             'pedestrian_xyz_m': [100.0, 0.0, 0.0],
             'rider_yaw_deg': 0.0, 'pedestrian_yaw_deg': 0.0,
             'rider_bbox_extent_xyz_m': [1.0, 0.4, 0.8],
             'pedestrian_bbox_extent_xyz_m': [0.3, 0.3, 0.9]}
            for frame in range(600)
        ],
        'source_result_sha256': 'synthetic-result',
        'delivery_receipt_sha256': 'synthetic-receipt',
        'electric_evidence_sha256': 'synthetic-evidence',
    }


def expect_rejection(pair, a, b, message):
    try:
        compare(pair, a, b)
    except ValueError as exc:
        if message not in str(exc):
            raise ValueError('Wrong comparison rejection: ' + str(exc)) from exc
    else:
        raise ValueError('Changed fixed comparison condition passed')


def construction_config(manifest_path, case, candidate_id):
    candidate = next(row for row in case['candidates'] if row['id'] == candidate_id)
    path = manifest_path.parent / candidate['construction']
    if sha(path) != candidate['construction_sha256']:
        raise ValueError('Conditional construction hash changed')
    construction = json.loads(path.read_text())
    files = {row['path']: row['content'] for row in construction['files']}
    config = json.loads(files['config.json'])
    knob, value = FALLBACK_KNOBS[candidate_id]
    if (construction['status'] != 'conditional_unselected' or
            config['case_id'] != case['case_id'] or
            config['candidate_id'] != candidate_id or
            candidate['changed_knobs'] != {knob: value} or
            config[knob] != value or
            config.get('electric_source_review_sha256') is not None):
        raise ValueError('Authored conditional electric fallback differs')
    return config, candidate['construction_sha256']


def main():
    scratch = ROOT / '.runtime-work/c230266-electric-comparison-fallbacks'
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True)
    assets = []
    for device_class in ('electric_bicycle', 'electric_scooter'):
        asset = scratch / (device_class + '.uasset')
        law = scratch / (device_class + '.txt')
        asset.write_text('synthetic CPU asset receipt: ' + device_class)
        law.write_text('synthetic CPU class receipt')
        assets.append({
            'device_class': device_class,
            'blueprint_id': 'vehicle.custom.' + device_class,
            'native_asset_source': str(asset),
            'native_asset_sha256': sha(asset),
            'legal_class_source': str(law),
            'legal_class_sha256': sha(law),
            **{prefix + '_source': str(law) for prefix in ('device_type', 'motor_power')},
            **{prefix + '_sha256': sha(law) for prefix in ('device_type', 'motor_power')},
            'original_class_review_required': True,
        })
    inventory = scratch / 'inventory.json'
    inventory.write_text(json.dumps({'assets': assets}, indent=2) + '\n')
    manifest_path = write_inline_bundles(build(inventory), scratch / 'inline-bundles')
    manifest = json.loads(manifest_path.read_text())
    if manifest['delivery_ready'] is not False or len(manifest['cases']) != 6:
        raise ValueError('Six unselected electric alternatives required')
    cases = {row['case_id']: row for row in manifest['cases']}
    rows = []
    for pair, (first, second, changed) in PAIRS.items():
        first_case = cases[HERE.name + '__' + first]
        second_case = cases[HERE.name + '__' + second]
        for candidate_id, (knob, value) in FALLBACK_KNOBS.items():
            ac, ahash = construction_config(manifest_path, first_case, candidate_id)
            bc, bhash = construction_config(manifest_path, second_case, candidate_id)
            ma = {'first_footprint_overlap_frame': 350,
                  'first_full_ahead_frame': 400, 'first_rider_pause_frame': 80,
                  'first_microphone_pulse_video_frame_approx': 80}
            mb = dict(ma)
            if changed == 'signal_frame':
                mb['first_microphone_pulse_video_frame_approx'] = None
            else:
                mb['first_rider_pause_frame'] = None
            a, b = synthetic_item(ac, ma), synthetic_item(bc, mb)
            audit = compare(pair, a, b)
            if audit['passed'] is not True or audit['requested_difference'] != changed:
                raise ValueError('Planned fallback contrast did not pass')
            wrong_knob = copy.deepcopy(b)
            wrong_knob['config'][knob] = value + 0.1
            expect_rejection(pair, a, wrong_knob, 'fixed source context')
            wrong_request = copy.deepcopy(b)
            wrong_request['config']['target_request'] = ac['target_request']
            expect_rejection(pair, a, wrong_request, 'exact plan')
            wrong_speaker = copy.deepcopy(b)
            wrong_speaker['review']['rider_speaker_device_sha256'] = '2' * 64
            expect_rejection(pair, a, wrong_speaker, 'fixed reviewed rider speaker')
            wrong_path = copy.deepcopy(b)
            wrong_path['actors'][20]['rider_xyz_m'] = [200.0, 0.0, 0.0]
            expect_rejection(pair, a, wrong_path, 'shared rider approach')
            wrong_velocity = copy.deepcopy(b)
            wrong_velocity['actors'][40]['rider_velocity_xyz_mps'] = [2.0, 0.0, 0.0]
            expect_rejection(pair, a, wrong_velocity, 'shared rider approach velocity')
            wrong_pedestrian_velocity = copy.deepcopy(b)
            wrong_pedestrian_velocity['actors'][100]['pedestrian_velocity_xyz_mps'] = [2.0, 0.0, 0.0]
            expect_rejection(pair, a, wrong_pedestrian_velocity, 'pedestrian velocity')
            wrong_heading = copy.deepcopy(b)
            wrong_heading['actors'][100]['pedestrian_yaw_deg'] = 25.0
            expect_rejection(pair, a, wrong_heading, 'actor heading')
            wrong_footprint = copy.deepcopy(b)
            wrong_footprint['actors'][20]['rider_bbox_extent_xyz_m'][0] += 0.3
            expect_rejection(pair, a, wrong_footprint, 'actor footprint')
            wrong_pause = copy.deepcopy(a)
            wrong_pause['actors'][82]['rider_velocity_xyz_mps'] = [0.1, 0.0, 0.0]
            expect_rejection(pair, wrong_pause, b, 'lacks sustained source evidence')
            rows.append({
                'comparison_id': pair,
                'candidate_id': candidate_id,
                'case_ids': [ac['case_id'], bc['case_id']],
                'construction_sha256': [ahash, bhash],
                'fixed_fallback_knob': {knob: value},
                'requested_difference': changed,
                'synthetic_comparison_passed': True,
                'changed_knob_rejected': True,
                'changed_request_rejected': True,
                'changed_speaker_rejected': True,
                'changed_approach_rejected': True,
                'changed_rider_approach_velocity_rejected': True,
                'changed_pedestrian_velocity_rejected': True,
                'changed_heading_rejected': True,
                'changed_footprint_rejected': True,
                'changed_pause_source_rejected': True,
            })
    if len(rows) != 12:
        raise ValueError('Four comparisons across three fallbacks required')
    proof = {
        'format': 'c230266-conditional-electric-fallback-comparison-cpu-v1',
        'fixture_kind': 'synthetic_cpu_diagnostic',
        'manifest_sha256': sha(manifest_path),
        'comparison_count': len(rows),
        'selected_for_delivery': False,
        'source_review_claimed': False,
        'physical_acceptance_claimed': False,
        'proofs': rows,
    }
    output = HERE / 'conditional-electric-fallback-comparison-proof.json'
    output.write_text(json.dumps(proof, indent=2) + '\n')
    return {'passed': True, 'comparison_count': len(rows),
            'physical_acceptance_claimed': False}


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True))
