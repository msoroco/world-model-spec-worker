"""Analyze saved sidewalk sources, preserving uncertainty and original bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import math
import struct
import shutil

from measure_sidewalk import measure
from audio_source import load_pcm

SOURCES=('sidewalk-actors.jsonl','video_frames.jsonl','camera-frames.jsonl',
         'pedestrian-microphone.json','pedestrian-microphone-frames.jsonl',
         'sidewalk-map-readback.json','road.xodr')


def required(root,name):
    root=Path(root).resolve()
    path=root/name
    if not path.is_file() or root not in path.resolve().parents:
        raise ValueError('Missing required source: '+name+' (attempt-local)')
    return path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def snapshot_finalization_sources(attempt, config):
    """Pin saved inputs and the full reviewed electric source set."""
    attempt=Path(attempt).resolve()
    names=('config.json','measurement-contract.json',*SOURCES)
    metadata=json.loads(required(attempt,'pedestrian-microphone.json').read_bytes())
    names+=('electric-device-evidence.json',) if config.get('device_class') in (
        'electric_bicycle','electric_scooter') else ()
    paths=[required(attempt,name) for name in (*names,metadata['pcm_path'])]
    for name in ('acquisition-provenance.json','capture-seal.json','trace.jsonl'):
        if (attempt/name).exists():paths.append(required(attempt,name))
    if config.get('device_class') in ('electric_bicycle','electric_scooter'):
        for prefix in ('native_asset','legal_class','device_type','motor_power'):
            path=Path(config[prefix+'_source'])
            if not path.is_file():raise ValueError('Electric reviewed source missing: '+prefix)
            paths.append(path)
        inventory_name=config.get('electric_source_inventory_path')
        review_name=config.get('electric_source_review_path')
        provenance_path=attempt/'acquisition-provenance.json'
        provenance=json.loads(provenance_path.read_bytes()) if provenance_path.is_file() else {}
        seal_path=attempt/'capture-seal.json'
        seal=json.loads(seal_path.read_bytes()) if seal_path.is_file() else {}
        original=(provenance.get('provenance_kind')=='native' and
                  provenance.get('diagnostic_fixture') is False) or (
                      seal.get('provenance_kind')=='native' and
                      seal.get('diagnostic_fixture') is False)
        if original and (not inventory_name or not review_name):
            raise ValueError('Original electric two-class inventory/review required')
        if bool(inventory_name)!=bool(review_name):
            raise ValueError('Electric reviewed source inventory/review pair missing')
        if inventory_name:
            inventory_path=Path(inventory_name)
            review_path=Path(review_name)
            if not inventory_path.is_file() or not review_path.is_file():
                raise ValueError('Electric reviewed source inventory/review missing')
            inventory=json.loads(inventory_path.read_bytes())
            review=json.loads(review_path.read_bytes())
            paths.extend((inventory_path,review_path))
            for asset in inventory['assets']:
                for prefix in ('native_asset','legal_class','device_type',
                               'motor_power','rider_mount'):
                    paths.append(Path(asset[prefix+'_source']))
            for row in review['classes']:
                paths.append(Path(row['native_blueprint_registration']['source']))
                paths.append(Path(row['rider_mount']['source_path']))
            if not all(path.is_file() for path in paths):
                raise ValueError('Electric reviewed finalization source missing')
    return {str(path):{'resolved':str(path.resolve()),'sha256':sha(path)}
            for path in paths}


def verify_finalization_sources(snapshot, cleanup=()):
    for name,expected in snapshot.items():
        path=Path(name)
        if (not path.is_file() or str(path.resolve())!=expected['resolved'] or
                sha(path)!=expected['sha256']):
            for derived in cleanup:
                derived=Path(derived)
                if derived.is_dir() and not derived.is_symlink():shutil.rmtree(derived)
                else:derived.unlink(missing_ok=True)
            raise ValueError('Saved sidewalk source changed during finalization: '+name)


def validate_electric_sources(attempt, config):
    """Fail closed on missing original device and source-backed type/power identity."""
    if config.get('device_class') not in ('electric_bicycle', 'electric_scooter'):
        raise ValueError('Exact electric device class required')
    evidence = json.loads(required(attempt, 'electric-device-evidence.json').read_text())
    if (evidence.get('source_kind') != 'original_native_electric_device_binding' or
            evidence.get('device_class_requested') != config['device_class'] or
            evidence.get('blueprint_id') != config.get('source_bound_blueprint_id')):
        raise ValueError('Original electric class/type binding differs')
    rows = [json.loads(line) for line in required(attempt, 'sidewalk-actors.jsonl').read_text().splitlines()]
    if not rows or any(row.get('rider_device_blueprint') != evidence['blueprint_id'] or
                       row.get('rider_id') != evidence.get('actor_id') or
                       row.get('rider_role_name') != 'c230266_rider' or
                       'rider_parent_actor_id' not in row or
                       row.get('rider_parent_actor_id') is not None or
                       row.get('pedestrian_id') == row.get('rider_id') or
                       not isinstance(row.get('pedestrian_blueprint_id'), str) or
                       not row['pedestrian_blueprint_id'].startswith('walker.pedestrian.') or
                       row.get('pedestrian_role_name') != 'c230266_pedestrian_reference' or
                       row.get('pedestrian_parent_actor_id') is not None for row in rows):
        raise ValueError('Original electric actor/type readback differs')
    for prefix in ('native_asset', 'legal_class', 'device_type', 'motor_power'):
        path = Path(config.get(prefix + '_source', ''))
        digest = config.get(prefix + '_sha256')
        if not path.is_file() or sha(path) != digest or evidence.get('source_hashes', {}).get(prefix) != digest:
            raise ValueError('Electric ' + prefix + ' source/hash binding missing or stale')
    return {'device_class_requested': config['device_class'],
            'blueprint_id': evidence['blueprint_id'],
            'source_hashes': evidence['source_hashes'],
            'independent_class_review_complete': False,
            'original_motor_power_measured': False}


def device_and_sidewalk(observed,context):
    return {'rider_id':observed['rider_id'],
            'pedestrian_id':observed['pedestrian_id'],
            'device_class_independently_verified':False,
            'sidewalk_designation_independently_verified':False}


def yield_observation(observed,context):
    return {'first_rider_pause_frame':observed['first_rider_pause_frame'],
            'first_footprint_overlap_frame':observed['first_footprint_overlap_frame'],
            'right_of_way_legal_verdict':None}


def source_audio_order(observed,context):
    return {'first_microphone_pulse_video_frame_approx':observed['first_microphone_pulse_video_frame_approx'],
            'first_footprint_overlap_frame':observed['first_footprint_overlap_frame'],
            'engineering_margin_observed':observed['pulse_precedes_overlap_with_engineering_margin'],
            'audible_signal_identity_verified':False}


def observation_streams(attempt,config):
    attempt=Path(attempt)
    actors=[json.loads(line) for line in required(attempt,'sidewalk-actors.jsonl').read_text().splitlines()]
    images=[json.loads(line) for line in required(attempt,'camera-frames.jsonl').read_text().splitlines()]
    context=json.loads(required(attempt,'sidewalk-map-readback.json').read_text())
    metadata=json.loads(required(attempt,'pedestrian-microphone.json').read_text())
    raw=load_pcm(attempt,metadata)
    samples=struct.unpack('<'+'h'*(len(raw)//2),raw)
    directory='saved-observations' if (attempt/'recorded-observations').exists() else 'recorded-observations'
    output=attempt/directory;output.mkdir(exist_ok=False)
    names={channel['name'] for channel in config['recording_description']['channels']}
    expected={'rider_and_pedestrian_footprints','pedestrian_location_audio',
              'sidewalk_map_context','four_source_views'}
    if names!=expected:raise ValueError('Selected observation channels changed')
    streams={name:[] for name in names}
    for i,actor in enumerate(actors):
        t=actor['time_s']
        span=samples[i*400:(i+1)*400]
        if not span:raise ValueError('Pedestrian microphone source too short')
        rms=math.sqrt(sum(v*v for v in span)/len(span))/32768
        values={'rider_and_pedestrian_footprints':{
                    'rider_xyz_m':actor['rider_xyz_m'],
                    'pedestrian_xyz_m':actor['pedestrian_xyz_m'],
                    'rider_bbox_extent_xyz_m':actor['rider_bbox_extent_xyz_m'],
                    'pedestrian_bbox_extent_xyz_m':actor['pedestrian_bbox_extent_xyz_m'],
                    'rider_velocity_xyz_mps':actor['rider_velocity_xyz_mps']},
                'pedestrian_location_audio':{'window_rms_relative':rms,
                    'sample_rate_hz':metadata['sample_rate_hz'],
                    'clock_calibrated_for_legal_order':False},
                'sidewalk_map_context':{'road_id':context['road_id'],
                    'lane_id':context['lane_id'],
                    'municipal_applicability_verified':False},
                'four_source_views':{row['camera']:row.get('rgb_sha256','synthetic_fixture')
                    for row in images[4*i:4*i+4]}}
        for name,value in values.items():
            streams[name].append({'time_s':t,'value':value})
    paths={}
    for name,rows in streams.items():
        relative=directory+'/'+name+'.jsonl'
        (attempt/relative).write_text(''.join(json.dumps(row,separators=(',',':'))+'\n'
                                              for row in rows))
        paths[name]=relative
    return paths


def _finalize_unprotected(attempt,output):
    from worker_exchange.native_output import provenance_record,write_result

    attempt,output=Path(attempt).resolve(),Path(output).resolve()
    if output.exists() or (attempt/'result.json').exists():
        raise ValueError('Use fresh recorded-only analysis output')
    config=json.loads(required(attempt,'config.json').read_text())
    sources=snapshot_finalization_sources(attempt,config)
    if (config['cell_id'],config['law_id'],config['actor'])!= (
            'C230266','LVMC-11-40-180-C','cycle_or_scooter_operator'):
        raise ValueError('Frozen sidewalk assignment identity changed')
    electric = validate_electric_sources(attempt, config) if config.get('device_class') in (
        'electric_bicycle', 'electric_scooter') else None
    verify_finalization_sources(sources)
    for name in SOURCES:required(attempt,name)
    observed=measure(attempt)
    verify_finalization_sources(sources)
    observations=attempt/('saved-observations' if
        (attempt/'recorded-observations').exists() else 'recorded-observations')
    stream_paths=observation_streams(attempt,config)
    verify_finalization_sources(sources,(observations,))
    source_hashes={name:sha(required(attempt,name)) for name in SOURCES}
    if electric is not None:
        source_hashes['electric-device-evidence.json'] = sha(required(attempt, 'electric-device-evidence.json'))
    microphone=json.loads(required(attempt,'pedestrian-microphone.json').read_text())
    source_hashes[microphone['pcm_path']]=sha(required(attempt,microphone['pcm_path']))
    contract=json.loads(required(attempt,'measurement-contract.json').read_text())
    methods={'covered_device_sidewalk':'device_and_sidewalk',
             'pedestrian_priority_response':'yield_observation',
             'audible_signal_order':'source_audio_order'}
    functions={'covered_device_sidewalk':device_and_sidewalk,
               'pedestrian_priority_response':yield_observation,
               'audible_signal_order':source_audio_order}
    measurements={}
    for requirement in contract['requirements']:
        key=requirement['output_key']
        if methods.get(key)!=requirement['method']:
            raise ValueError('Selected sidewalk measurement method changed')
        measurements[key]={'method':methods[key],'value':functions[key](observed,config),
                           'sources':{name:source_hashes[name]
                                      for name in requirement['inputs']}}
    provenance=provenance_record(attempt)
    original=provenance['provenance_kind']=='native' and not provenance['diagnostic_fixture']
    target=config.get('target_request',{})
    observed_pause=observed['first_rider_pause_frame'] is not None
    observed_signal=observed['first_microphone_pulse_video_frame_approx'] is not None
    matched=(observed_pause==target.get('pause_requested') and
             observed_signal==target.get('signal_requested'))
    result={'case_id':config['case_id'],'measured_values':observed,
            'target_checks':[{'target':'requested sidewalk rider pause and microphone signal',
                'requested':target,
                'measured':{'pause_observed':observed_pause,'audio_pulse_observed':observed_signal,
                            'full_pass_frame':observed['first_full_ahead_frame']},
                'method':'original actor, camera and microphone source join',
                'tolerance':'engineering observation only; legal judgment deferred',
                'matched':matched,'physical_cause_confirmed':False,
                'cause_evidence':list(source_hashes)}],
            'setup_confirmed':False,'behavior_attempted':original,
            'maneuver_completed':original and observed['first_full_ahead_frame'] is not None,
            'termination_reason':'600 source frames retained; sound identity and legal review pending',
            'physical_failure_flags':[] if matched else ['requested_sidewalk_behavior_not_observed'],
            'trace_reference':'trace.jsonl',
            'video_references':[name+'.mkv' for name in (
                'overview','approach','reference_corner','driver_reference')],
            'video_frame_map_reference':'video_frames.jsonl',
            'recording_description':config['recording_description'],
            'recording_evidence':[{'name':channel['name'],'unit':channel['unit'],
                                   'reference':stream_paths[channel['name']]}
                                  for channel in config['recording_description']['channels']],
            'realized_observables':{'minimum_lateral_footprint_gap_m':{
                'value':observed['minimum_lateral_footprint_gap_m'],'unit':'m',
                'method':'joined original rider and pedestrian bounding boxes',
                'time_window':'600 original frames','statistic':'minimum',
                'reference':'sidewalk-actors.jsonl'}},
            'provenance_kind':provenance['provenance_kind'],
            'diagnostic_fixture':provenance['diagnostic_fixture'],
            'physical_acceptance_claimed':False,'legal_verdict_claimed':False}
    if electric is not None:
        result['electric_device_evidence'] = electric
    write_result(attempt,result)
    verify_finalization_sources(sources,(observations,attempt/'result.json'))
    report={'format':'c230266-sidewalk-source-analysis-v1',
            'case_id':config['case_id'],'analysis_complete':True,
            'measurements':measurements,'source_hashes':source_hashes,
            'provenance':provenance,'legal_verdict_claimed':False,
            'physical_acceptance_claimed':False}
    if electric is not None:
        report['electric_device_evidence'] = electric
    output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    verify_finalization_sources(sources,(observations,attempt/'result.json',output))
    return report


def finalize(attempt, output):
    """Remove only new derived files if saved analysis does not finish."""
    attempt, output = Path(attempt).resolve(), Path(output).resolve()
    derived = (attempt/'recorded-observations', attempt/'saved-observations',
               attempt/'result.json', output)
    preexisting = {path: path.exists() or path.is_symlink() for path in derived}
    try:
        return _finalize_unprotected(attempt, output)
    except Exception:
        for path in derived:
            if not preexisting[path]:
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--attempt',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    print(json.dumps(finalize(args.attempt,args.output)))
