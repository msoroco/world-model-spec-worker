"""Native controlled-exit acquisition; official authority remains for review."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import queue
import subprocess

from exit_geometry import RAMP_START, check as geometry_check, open_drive
from exit_candidate import EXIT_X_M, FRAMES, RATE_HZ, ROUTE_ROADS, target

CAMERAS = ('overview', 'approach', 'reference_corner', 'driver_reference')
CAMERA_DIMENSIONS = {'overview': (1920, 1080),
                     'approach': (1280, 720),
                     'reference_corner': (1280, 720),
                     'driver_reference': (1280, 720)}
SURVEY_FRAMES = (0, FRAMES // 2, FRAMES - 1)


def check(config):
    geometry = geometry_check()
    if (config['cell_id'], config['law_id'], config['actor']) != (
            'C62507', 'NRS-484B-587-1', 'motor_vehicle_driver'):
        raise ValueError('Exact controlled-exit candidate identity differs')
    if config['exit_mode'] not in EXIT_X_M or config['case_id'].rsplit('__', 1)[-1] != config['exit_mode']:
        raise ValueError('Unknown exit candidate case')
    if config['rate_hz'] != RATE_HZ or config['duration_s'] != FRAMES / RATE_HZ:
        raise ValueError('600-frame original capture required')
    if tuple(c['name'] for c in config['cameras']) != CAMERAS:
        raise ValueError('Four source cameras required')
    for camera in config['cameras']:
        if ((camera.get('width'), camera.get('height')) !=
                CAMERA_DIMENSIONS[camera['name']] or
                type(camera.get('fov_deg')) not in (int, float) or
                not math.isfinite(camera['fov_deg']) or
                not 0 < camera['fov_deg'] < 180):
            raise ValueError('Original four-camera capture profile differs')
    if not 0 < config['steer_gain'] < 1:
        raise ValueError('Controller steering gain invalid')
    speed_scale = config.get('speed_scale', 1.0)
    if type(speed_scale) not in (int, float) or not math.isfinite(speed_scale) or not .5 <= speed_scale <= 1.0:
        raise ValueError('Controller speed scale invalid')
    survey_shift = config.get('survey_camera_shift_x_m', 0.0)
    if type(survey_shift) not in (int, float) or not math.isfinite(survey_shift) or not -3 <= survey_shift <= 3:
        raise ValueError('Survey camera shift invalid')
    return {'geometry': geometry, 'frames': FRAMES, 'source_cameras': CAMERAS,
            'original_physical_or_legal_status_verified': False}


def config_sha256(config):
    """Bind Native provenance to the exact reviewed candidate configuration."""
    raw = json.dumps(config, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(raw).hexdigest()


def footprint(actor):
    vertices = actor.bounding_box.get_world_vertices(actor.get_transform())
    if not vertices:
        raise RuntimeError('Original vehicle footprint missing')
    return {'min_x': min(p.x for p in vertices), 'max_x': max(p.x for p in vertices),
            'min_y': min(p.y for p in vertices), 'max_y': max(p.y for p in vertices)}


def validate_camera_image(image, name, spec, native_frame, snapshot_time_s):
    """Reject a same-frame camera packet with stale timing or wrong pixel bytes."""
    if name not in CAMERAS or image.frame != native_frame:
        raise RuntimeError('Source camera/frame mismatch: ' + name)
    if image.width != spec['width'] or image.height != spec['height']:
        raise RuntimeError('Source camera dimensions mismatch: ' + name)
    if len(image.raw_data) != 4 * spec['width'] * spec['height']:
        raise RuntimeError('Source camera BGRA payload mismatch: ' + name)
    timestamp = getattr(image, 'timestamp', None)
    if (type(timestamp) not in (int, float) or not math.isfinite(timestamp) or
            abs(timestamp - snapshot_time_s) > .01):
        raise RuntimeError('Source camera timestamp mismatch: ' + name)
    return True


def control(config, frame, subject):
    request = target(config['exit_mode'], frame)
    transform, velocity = subject.get_transform(), subject.get_velocity()
    speed = math.hypot(velocity.x, velocity.y)
    lateral_error = request['y_m'] - transform.location.y
    heading_target = math.degrees(math.atan2(
        request['y_m'] - transform.location.y,
        request['x_m'] - transform.location.x + 1))
    heading_error = ((heading_target - transform.rotation.yaw + 180) % 360) - 180
    steer = max(-.35, min(.35, config['steer_gain'] * lateral_error + .008 * heading_error))
    target_speed = request['target_speed_mps'] * config.get('speed_scale', 1.0)
    throttle = max(0, min(.4, .22 + .08 * (target_speed - speed)))
    brake = .25 if speed > target_speed + .6 else 0
    return {'throttle': throttle, 'brake': brake, 'steer': steer,
            'requested_x_m': request['x_m'], 'requested_y_m': request['y_m'],
            'requested_speed_mps': target_speed}


def survey_exit_path(mapping, carla_module, mode):
    """Verify each requested path reaches its own paved Native exit road."""
    highway_road, expected_road, frontage_road = ROUTE_ROADS[mode]
    survey = []
    for frame in SURVEY_FRAMES:
        request = target(mode, frame)
        x, y = request['x_m'], request['y_m']
        waypoint = mapping.get_waypoint(
            carla_module.Location(x=x, y=y, z=1.4), project_to_road=True,
            lane_type=carla_module.LaneType.Driving)
        if waypoint is None:
            raise RuntimeError('Native exit-point road survey failed')
        distance = math.hypot(waypoint.transform.location.x - x,
                              waypoint.transform.location.y - y)
        if distance > 3.0:
            raise RuntimeError('Native exit-point road survey projected too far')
        expected = (highway_road if frame == 0 else
                    expected_road if frame == FRAMES // 2 else frontage_road)
        if waypoint.road_id != expected:
            raise RuntimeError('Native exit path uses wrong paved road')
        survey.append({'frame': frame, 'x_m': x, 'y_m': y,
                       'road_id': waypoint.road_id, 'lane_id': waypoint.lane_id,
                       'waypoint_distance_m': distance})
    return survey


def survey_native_connectivity(mapping, mode):
    """Require a drivable Native lane chain from highway through this exit to frontage.

    This surveys CARLA's waypoint graph after OpenDRIVE import. Proximity of
    independently paved roads, or a projected point on each, is not a link.
    """
    if mode not in EXIT_X_M:
        raise ValueError('Unknown exit mode for Native connectivity survey')
    highway, branch, frontage = ROUTE_ROADS[mode]
    ramp_start_x = EXIT_X_M[mode] - 40 * (2.5 / 9)
    anchor_s = (ramp_start_x - 5.4 + 100 if highway == 1 else
                ramp_start_x - 5.4 - RAMP_START[0])
    anchor = mapping.get_waypoint_xodr(highway, -1, anchor_s)
    if anchor is None or anchor.road_id != highway or anchor.lane_id != -1:
        raise RuntimeError('Native highway lane anchor missing')
    # Explore the actual forward lane graph. The cap makes a malformed or
    # circular map fail closed without a long CARLA query loop.
    pending = [(anchor, (highway,))]
    visited = set()
    for _ in range(1024):
        if not pending:
            break
        waypoint, road_sequence = pending.pop(0)
        key = (waypoint.road_id, waypoint.lane_id,
               getattr(waypoint, 'section_id', 0), round(waypoint.s, 2))
        if key in visited:
            continue
        visited.add(key)
        if waypoint.road_id == frontage and road_sequence == (highway, branch, frontage):
            return {'verified': True, 'source': 'Native get_waypoint_xodr/next',
                    'road_sequence': list(road_sequence),
                    'highway_anchor_s_m': anchor_s,
                    'visited_waypoints': len(visited)}
        for following in waypoint.next(2.0):
            if following is None or following.lane_id >= 0:
                continue
            road_id = following.road_id
            if road_id == waypoint.road_id:
                sequence = road_sequence
            elif road_sequence == (highway,) and road_id == branch:
                sequence = (highway, branch)
            elif road_sequence == (highway, branch) and road_id == frontage:
                sequence = (highway, branch, frontage)
            else:
                continue
            pending.append((following, sequence))
    raise RuntimeError('Native highway-to-exit-to-frontage lane connectivity missing')


def execute(config, output_dir, host, port):
    import carla
    from pipeline_capture import PipelineCapture
    from worker_exchange.native_output import FrameMap, seal_capture
    from worker_exchange.world_restore import snapshot, restore

    check(config)
    authored_road = open_drive()
    authored_road_sha256 = hashlib.sha256(authored_road.encode()).hexdigest()
    output = Path(output_dir).resolve()
    if not output.is_dir() or (output / 'actor-poses.jsonl').exists():
        raise ValueError('Fresh materialized attempt required')
    client = carla.Client(host, port)
    client.set_timeout(180)
    saved = snapshot(client)
    previous_world = client.get_world()
    if saved['settings'].synchronous_mode or any(a.type_id.startswith(
            ('vehicle.', 'walker.', 'sensor.', 'controller.')) for a in previous_world.get_actors()):
        raise RuntimeError('Exclusive idle Native world required')
    owned, encoders, camera_queues = [], {}, {}
    capture = None
    changed = complete = False
    try:
        world = client.generate_opendrive_world(authored_road, carla.OpendriveGenerationParameters(
            vertex_distance=.5, max_road_length=25, wall_height=0, additional_width=0,
            smooth_junctions=False, enable_mesh_visibility=True,
            enable_pedestrian_navigation=False))
        changed = True
        settings = world.get_settings()
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = 1 / RATE_HZ
        settings.substepping = True
        settings.max_substep_delta_time = .01
        settings.max_substeps = 10
        world.apply_settings(settings)
        mapping = world.get_map()
        survey = survey_exit_path(mapping, carla, config['exit_mode'])
        route_connectivity = survey_native_connectivity(mapping, config['exit_mode'])
        (output / 'road.xodr').write_text(mapping.to_opendrive())
        (output / 'acquisition-provenance.json').write_text(json.dumps({
            'provenance_kind': 'native', 'diagnostic_fixture': False,
            'case_id': config['case_id'], 'candidate_id': config['candidate_id'],
            'exit_mode': config['exit_mode'], 'config_sha256': config_sha256(config),
            'authored_road_sha256': authored_road_sha256,
            'official_access_authority_reviewed': False,
            'physical_acceptance_claimed': False}, indent=2) + '\n')
        library = world.get_blueprint_library()
        cars = library.filter('vehicle.tesla.model3')
        if not cars:
            raise RuntimeError('Ordinary motor-vehicle blueprint unavailable')
        bp = cars[0]
        bp.set_attribute('role_name', 'c62507_exit_subject')
        first = target(config['exit_mode'], 0)
        subject = world.spawn_actor(bp, carla.Transform(
            carla.Location(x=first['x_m'], y=first['y_m'], z=2), carla.Rotation(yaw=0)))
        owned.append(subject)
        capture = PipelineCapture(client, subject, output, config['case_id'],
                                  visibility=False, required_observations=config.get('required_atoms', []))
        signs = library.filter('static.prop.*sign*')
        if not signs:
            raise RuntimeError('Visible sign prop blueprint unavailable; original device cannot be represented')
        sign = world.spawn_actor(sign[0], carla.Transform(
            carla.Location(x=0, y=-5, z=1), carla.Rotation(yaw=0)))
        owned.append(sign)
        sign_transform = sign.get_transform()
        (output / 'access-inventory.json').write_text(json.dumps({
            'source_kind': 'native_saved_sample', 'cell_id': 'C62507',
            'exit_mode': config['exit_mode'],
            'subject_id': subject.id, 'subject_blueprint_id': subject.type_id,
            'device_actor_id': sign.id, 'device_blueprint_id': sign.type_id,
            'device_location_m': [sign_transform.location.x,
                                  sign_transform.location.y,
                                  sign_transform.location.z],
            'device_yaw_deg': sign_transform.rotation.yaw,
            'device_pitch_deg': sign_transform.rotation.pitch,
            'device_roll_deg': sign_transform.rotation.roll,
            'road_survey': survey, 'highway_road_id_candidate': ROUTE_ROADS[config['exit_mode']][0],
            'route_connectivity': route_connectivity,
            'frontage_road_id_candidate': ROUTE_ROADS[config['exit_mode']][2],
            'paved_exit_road_id_candidate': 4,
            'outside_exit_road_id_candidate': 5,
            'official_status_reviewed': False,
            'lane_connectivity_native_survey_passed': route_connectivity['verified'],
            'lane_connectivity_reviewed': False}, indent=2) + '\n')
        mounts = {'overview': (30, -20, 38, -45), 'approach': (-15, -13, 10, -18),
                  'reference_corner': (0, -12, 12, -30), 'driver_reference': (35, 10, 22, -35)}
        for name in CAMERAS:
            x, y, z, pitch = mounts[name]
            if name in ('overview', 'reference_corner'):
                x += config.get('survey_camera_shift_x_m', 0.0)
            spec = next(c for c in config['cameras'] if c['name'] == name)
            cbp = library.find('sensor.camera.rgb')
            cbp.set_attribute('image_size_x', str(spec['width']))
            cbp.set_attribute('image_size_y', str(spec['height']))
            cbp.set_attribute('sensor_tick', str(1 / RATE_HZ))
            cbp.set_attribute('fov', str(spec['fov_deg']))
            camera = world.spawn_actor(cbp, carla.Transform(
                carla.Location(x=x, y=y, z=z), carla.Rotation(pitch=pitch)))
            owned.append(camera)
            q = queue.Queue()
            camera.listen(q.put)
            camera_queues[name] = q
            encoders[name] = subprocess.Popen([
                'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s',
                f"{spec['width']}x{spec['height']}", '-r', str(RATE_HZ), '-i', '-',
                '-frames:v', str(FRAMES), '-c:v', 'ffv1', '-level', '1',
                str(output / (name + '.mkv'))], stdin=subprocess.PIPE,
                stderr=subprocess.PIPE)
        with FrameMap(output / 'video_frames.jsonl') as frame_map, \
                (output / 'actor-poses.jsonl').open('x') as poses, \
                (output / 'trace.jsonl').open('x') as trace, \
                (output / 'device-poses.jsonl').open('x') as device_poses:
            initial_time = None
            for index in range(FRAMES):
                request = control(config, index, subject)
                subject.apply_control(carla.VehicleControl(
                    throttle=request['throttle'], brake=request['brake'], steer=request['steer']))
                native_frame = world.tick()
                snap = world.get_snapshot()
                if snap.frame != native_frame:
                    raise RuntimeError('Native snapshot/frame mismatch')
                if initial_time is None:
                    initial_time = snap.timestamp.elapsed_seconds
                time_s = snap.timestamp.elapsed_seconds - initial_time
                capture.capture(native_frame, time_s)
                if not sign.is_alive:
                    raise RuntimeError('Original exit sign actor disappeared')
                current_sign = sign.get_transform()
                device_poses.write(json.dumps({
                    'native_frame': native_frame, 'video_frame': index,
                    'time_s': time_s, 'device_actor_id': sign.id,
                    'device_blueprint_id': sign.type_id,
                    'location_m': [current_sign.location.x,
                                   current_sign.location.y,
                                   current_sign.location.z],
                    'yaw_deg': current_sign.rotation.yaw,
                    'pitch_deg': current_sign.rotation.pitch,
                    'roll_deg': current_sign.rotation.roll}) + '\n')
                camera_frames = {}
                for name, q in camera_queues.items():
                    image = q.get(timeout=30)
                    while image.frame < native_frame:
                        image = q.get(timeout=30)
                    spec = next(c for c in config['cameras'] if c['name'] == name)
                    validate_camera_image(image, name, spec, native_frame,
                                          snap.timestamp.elapsed_seconds)
                    encoders[name].stdin.write(image.raw_data)
                    camera_frames[name] = image.frame
                frame_map.append(native_frame, time_s, camera_native_frames=camera_frames)
                tr, velocity = subject.get_transform(), subject.get_velocity()
                waypoint = mapping.get_waypoint(
                    tr.location, project_to_road=True,
                    lane_type=carla.LaneType.Driving)
                if waypoint is None:
                    raise RuntimeError('Original subject road projection missing')
                waypoint_distance = math.hypot(
                    tr.location.x - waypoint.transform.location.x,
                    tr.location.y - waypoint.transform.location.y)
                if waypoint_distance > 3.0:
                    raise RuntimeError('Original subject road projection too far')
                road_waypoint = {'road_id': waypoint.road_id,
                                 'lane_id': waypoint.lane_id,
                                 'distance_m': waypoint_distance}
                trace.write(json.dumps({'frame': native_frame, 'time_s': time_s,
                    'position': {'x': tr.location.x, 'y': tr.location.y, 'z': tr.location.z},
                    'position_m': [tr.location.x, tr.location.y, tr.location.z],
                    'speed_mps': math.hypot(velocity.x, velocity.y)}) + '\n')
                poses.write(json.dumps({'native_frame': native_frame, 'video_frame': index,
                    'time_s': time_s, 'vehicle_id': subject.id,
                    'center_xy_m': [tr.location.x, tr.location.y],
                    'footprint_half_width_m': (footprint(subject)['max_y']-footprint(subject)['min_y'])/2,
                    'footprint_half_length_m': (footprint(subject)['max_x']-footprint(subject)['min_x'])/2,
                    'footprint_m': footprint(subject), 'road_waypoint': road_waypoint,
                    'camera_native_frames': camera_frames,
                    'requested_control': request}) + '\n')
        for name, process in encoders.items():
            process.stdin.close()
            stderr = process.stderr.read()
            if process.wait(timeout=180) or not (output / (name + '.mkv')).is_file():
                raise RuntimeError('Source video encoding failed: ' + name + ': ' + stderr.decode()[-300:])
        complete = True
        return {'frames': FRAMES, 'source_cameras': list(CAMERAS),
                'official_device_authority_verified': False, 'legal_outcome_claimed': False}
    finally:
        if capture is not None:
            capture.close(confirmed=complete)
        for process in encoders.values():
            if process.poll() is None:
                process.kill()
                process.wait()
        for actor in reversed(owned):
            try:
                if hasattr(actor, 'stop'):
                    actor.stop()
                actor.destroy()
            except Exception:
                pass
        restoration = restore(client, saved) if changed else {'restored': True, 'world_unchanged': True}
        if complete:
            seal_capture(output, frames=FRAMES, restoration=restoration, errors=[],
                encoder_exit_codes={name: process.returncode for name, process in encoders.items()},
                context={'case_id': config['case_id'], 'candidate_id': config['candidate_id'],
                         'exit_mode': config['exit_mode'], 'config_sha256': config_sha256(config),
                         'authored_road_sha256': authored_road_sha256,
                         'access_and_device_authority': 'pending_independent_review', 'candidate_selection': 'selected_cpu_preparation'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--config', default='config.json',
                        help='C62507 exact exit candidate config JSON')
    parser.add_argument('--output-dir')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=2000)
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text())
    if args.check:
        print(json.dumps(check(config)))
    else:
        if not args.output_dir:
            raise SystemExit('--output-dir required')
        print(json.dumps(execute(config, args.output_dir, args.host, args.port)))
