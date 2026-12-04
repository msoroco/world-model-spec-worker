"""Original Native acquisition for the supplemental motorcycle right turn.

The detector request is an authored controller request. Its physical actuation
and the rendered signal face remain review items in the saved attempt.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import sys

try:
    from runner import CAMERAS, check, spawn_ego
except ModuleNotFoundError as exc:
    if exc.name != "runner":
        raise
    from offline_runner import CAMERAS, check, spawn_ego
from turn_drive import TurnDrive
from turn_pair import FRAMES, RATE_HZ, measure
from turn_readback import TurnReadback


HERE = Path(__file__).resolve().parent
ROAD = HERE / "authored-right-turn.xodr"
POSITIONS = {"overview": (0, -18, 22, -35),
             "approach": (1.75, -24, 9, -15),
             "reference_corner": (-12, -12, 10, -25),
             "driver_reference": (1.75, -5, 8, -40)}


def runtime_paths():
    if not os.environ.get("SCENARIO_PIPELINE_OUTPUT_ROOT"):
        raise RuntimeError("Set SCENARIO_PIPELINE_OUTPUT_ROOT before Native runtime imports")
    for parent in HERE.parents:
        package = parent / "runtime/scenario_pipeline"
        python = parent / "runtime/python"
        if package.is_dir() and python.is_dir():
            sys.path[:0] = [str(package), str(python)]
            return
    raise RuntimeError("Pinned runtime module paths absent")


def source_heads(actors):
    """Find distinct imported lights using their original OpenDRIVE IDs."""
    expected = {"red": "601", "arrow": "602", "cross": "603"}
    found = {}
    for actor in actors:
        if not str(getattr(actor, "type_id", "")).startswith("traffic.traffic_light"):
            continue
        getter = getattr(actor, "get_opendrive_id", None)
        if getter is None:
            continue
        for name, wanted in expected.items():
            if str(getter()) == wanted:
                if name in found:
                    raise ValueError("Duplicate imported source signal " + name)
                found[name] = actor
    if set(found) != set(expected) or len({actor.id for actor in found.values()}) != 3:
        raise ValueError("Three distinct imported source signals absent")
    return found


def signal_readback(heads):
    states = {name: str(actor.get_state()).split(".")[-1].lower()
              for name, actor in heads.items()}
    if states["red"] != "red" or states["arrow"] != "green" or states["cross"] not in (
            "green", "yellow", "red"):
        raise ValueError("Original source signal states differ")
    return states


def participant_bodies(actors, ego_id):
    rows = []
    for actor in actors:
        kind = str(getattr(actor, "type_id", ""))
        if actor.id == ego_id or not kind.startswith(("vehicle.", "walker.pedestrian.")):
            continue
        points = actor.bounding_box.get_world_vertices(actor.get_transform())
        if len(points) != 8:
            raise ValueError("Original participant full body absent")
        rows.append({"actor_id": actor.id, "type_id": kind,
                     "body_vertices_m": [[v.x, v.y, v.z] for v in points]})
    return rows


def camera_bytes(image, frame, width, height):
    if (image.frame != frame or image.width != width or image.height != height):
        raise ValueError("Four-camera original frame or resolution join differs")
    raw = bytes(image.raw_data)
    if len(raw) != width * height * 4:
        raise ValueError("Original BGRA camera payload differs")
    return raw


def camera_join(queues, encoders, frame):
    mapped = {}
    for name, width, height in CAMERAS:
        image = queues[name].get(timeout=30)
        while image.frame < frame:
            image = queues[name].get(timeout=30)
        encoders[name].stdin.write(camera_bytes(image, frame, width, height))
        mapped[name] = image.frame
    return mapped


def output_check(output, config):
    output = Path(output).resolve()
    if not output.is_dir() or not (output / "config.json").is_file():
        raise ValueError("Use the exact fresh materialized Native attempt")
    if json.loads((output / "config.json").read_text()) != config:
        raise ValueError("Materialized Native case differs")
    if any((output / name).exists() for name in
           ("capture", "native_raw_readback.jsonl", "video_frames.jsonl")):
        raise ValueError("Retain the prior attempt; choose a fresh one")
    return output


def capture(output_dir, host="127.0.0.1", port=2000):
    output = Path(output_dir).resolve()
    config = json.loads((output / "config.json").read_text())
    check(config)
    output_check(output, config)
    map_bytes = ROAD.read_bytes()
    reader = TurnReadback(map_bytes)
    driver = TurnDrive(map_bytes, config["target_cycles"])
    import carla
    runtime_paths()
    from pipeline_capture import PipelineCapture
    from worker_exchange.world_restore import snapshot, restore
    from worker_exchange.native_output import FrameMap, seal_capture

    client = carla.Client(host, int(port))
    client.set_timeout(180)
    saved = snapshot(client)
    original = client.get_world()
    if saved["settings"].synchronous_mode or any(actor.type_id.startswith(
            ("vehicle.", "walker.", "sensor.", "controller."))
            for actor in original.get_actors()):
        raise RuntimeError("Exclusive idle asynchronous Native world required")
    owned, encoders, queues = [], {}, {}
    writer = None
    changed = False
    finished = False
    exits = {}
    try:
        world = client.generate_opendrive_world(map_bytes.decode(),
            carla.OpendriveGenerationParameters(vertex_distance=.5,
                max_road_length=25, wall_height=0, additional_width=0,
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
        heads = source_heads(world.get_actors())
        heads["red"].set_state(carla.TrafficLightState.Red)
        heads["arrow"].set_state(carla.TrafficLightState.Green)
        for light in heads.values():
            light.freeze(True)
        ego = spawn_ego(world, carla, world.get_blueprint_library(), config)
        owned.append(ego)
        start = mapping.get_waypoint(ego.get_transform().location,
            project_to_road=True, lane_type=carla.LaneType.Driving)
        if start is None or start.road_id != 1 or start.lane_id != -1:
            raise RuntimeError("Original approach spawn is not on sourced lane")
        (output / "map-import-survey.json").write_text(json.dumps({
            "authored_map_sha256": hashlib.sha256(map_bytes).hexdigest(),
            "native_import_map_sha256": hashlib.sha256(mapping.to_opendrive().encode()).hexdigest(),
            "source_signal_actor_ids": {name: actor.id for name, actor in heads.items()},
            "source_detector_id": "504", "detector_physical_causation_verified": False,
            "rendered_signal_face_review_required": True}, indent=2) + "\n")
        library = world.get_blueprint_library()
        for name, width, height in CAMERAS:
            x, y, z, pitch = POSITIONS[name]
            bp = library.find("sensor.camera.rgb")
            for key, value in (("image_size_x", width), ("image_size_y", height),
                               ("sensor_tick", 1 / RATE_HZ), ("fov", 85)):
                bp.set_attribute(key, str(value))
            camera = world.spawn_actor(bp, carla.Transform(
                carla.Location(x=x, y=y, z=z), carla.Rotation(pitch=pitch)))
            owned.append(camera)
            queues[name] = queue.Queue()
            camera.listen(queues[name].put)
            encoders[name] = subprocess.Popen([
                "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-n",
                "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{width}x{height}",
                "-r", str(RATE_HZ), "-i", "pipe:0", "-an", "-c:v", "ffv1",
                "-level", "1", str(output / (name + ".mkv"))],
                stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        writer = PipelineCapture(client, ego, output, config["case_id"],
                                 required_observations=config["required_atoms"])
        ego.apply_control(carla.VehicleControl(throttle=.2))
        rows = []
        phase_tick = 0
        try:
            with (output / "native_raw_readback.jsonl").open("x") as stream, \
                 FrameMap(output / "video_frames.jsonl") as frame_map:
                for index in range(FRAMES):
                    phase = ("Green", "Yellow", "Red")[(phase_tick % 120) // 40]
                    heads["cross"].set_state(getattr(carla.TrafficLightState, phase))
                    native_frame = world.tick()
                    snap = world.get_snapshot()
                    if snap.frame != native_frame:
                        raise RuntimeError("Native tick/snapshot identity differs")
                    waypoint = mapping.get_waypoint(ego.get_transform().location,
                        project_to_road=True, lane_type=carla.LaneType.Driving)
                    states = signal_readback(heads)
                    detector = {"source_device_id": "504", "request_present": True,
                                "request_serviced": False,
                                "request_source": "authored_controller_command",
                                "physical_causation_verified": False}
                    row = reader.row(index, native_frame, snap.timestamp.elapsed_seconds,
                                     ego, waypoint, states,
                                     participant_bodies(world.get_actors(), ego.id), detector)
                    writer.capture(native_frame, row["time_s"], extra={"c111586_raw": row})
                    mapped = camera_join(queues, encoders, native_frame)
                    row["camera_native_frames"] = mapped
                    request = driver.apply(ego, carla, row)
                    row["next_tick_control_request"] = request
                    rows.append(row)
                    stream.write(json.dumps(row, allow_nan=False) + "\n")
                    frame_map.append(native_frame, row["time_s"], camera_native_frames=mapped)
                    if driver.halt_verified:
                        phase_tick += 1
        finally:
            for name, process in encoders.items():
                if process.stdin and not process.stdin.closed:
                    process.stdin.close()
                stderr = process.stderr.read() if process.stderr else b""
                exits[name] = process.wait(timeout=180)
                if exits[name] or not (output / (name + ".mkv")).is_file():
                    raise RuntimeError("Original camera encode failed: " + name + ": " + stderr.decode()[-300:])
        measured = measure(rows, config["target_cycles"], map_bytes)
        (output / "turn-source-measurement.json").write_text(json.dumps({
            **measured, "original_native_observed": True,
            "detector_physical_causation_verified": False,
            "rendered_signal_face_review_required": True}, indent=2) + "\n")
        writer.close(confirmed=True)
        writer = None
        finished = True
        return {"frames": FRAMES, "source_run": str(output),
                "original_native_observed": True, "physical_acceptance_claimed": False}
    finally:
        errors = []
        if writer is not None:
            try:
                writer.close(confirmed=False)
            except BaseException as exc:
                errors.append("capture close: " + str(exc))
        for process in encoders.values():
            if process.poll() is None:
                process.kill()
                process.wait()
        for actor in reversed(owned):
            try:
                if hasattr(actor, "stop"):
                    actor.stop()
                actor.destroy()
            except BaseException as exc:
                errors.append("actor cleanup: " + str(exc))
        if changed:
            try:
                restoration = restore(client, saved)
            except BaseException as exc:
                errors.append("world restore: " + str(exc))
                restoration = None
            if finished and not errors:
                seal_capture(output, frames=FRAMES, restoration=restoration,
                             errors=[], encoder_exit_codes=exits,
                             context={"case_id": config["case_id"]})
        if errors:
            raise RuntimeError("Original Native cleanup failed: " + "; ".join(errors))
