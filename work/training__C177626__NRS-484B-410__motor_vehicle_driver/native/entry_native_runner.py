"""Prospective CARLA capture for exact C177626/NRS 484B.410 entry drafts.

Run only in an exclusively owned idle Native world. The authored map does not
establish private/public road status or a legal safety conclusion.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import queue
import subprocess
import traceback

from entry_construction import CAMERAS, construction
from entry_geometry import RAMP_HEADING, open_drive, route_points, validate_topology
from entry_native_core import step


def cameras(config: dict) -> list[dict]:
    offset = config["survey_offset_x_m"]
    return [
        {"name": "overview", "width": 1920, "height": 1080, "fov": 100,
         "xyz": [offset, 0, 60], "pitch": -90, "yaw": 0},
        {"name": "approach", "width": 1280, "height": 720, "fov": 95,
         "xyz": [2, 0, 4], "pitch": -8, "yaw": 0},
        {"name": "reference_corner", "width": 1280, "height": 720, "fov": 95,
         "xyz": [-5 + offset, 4, 8], "pitch": -15, "yaw": 145},
        {"name": "driver_reference", "width": 1280, "height": 720, "fov": 90,
         "xyz": [0.5, 0.2, 1.7], "pitch": 0, "yaw": 0},
    ]


def check(condition: str, candidate: str) -> dict:
    config = construction(condition, candidate)
    geometry = validate_topology(open_drive())
    specs = cameras(config)
    if tuple(spec["name"] for spec in specs) != CAMERAS:
        raise ValueError("four exact camera views required")
    if any(geometry[key] for key in (
        "private_way_status_verified", "public_highway_status_verified",
        "legal_boundary_verified")):
        raise ValueError("authored map cannot certify Nevada road status")
    return {"case_id": config["case_id"], "candidate_id": candidate,
            "frame_count": 600, "frame_rate_hz": 20,
            "camera_views": list(CAMERAS), "geometry": geometry,
            "native_original_observed": False, "legal_safety_claimed": False}


def _under_scratch(output: Path) -> Path:
    output = output.resolve()
    scratch = next((parent for parent in output.parents
                    if parent.name == ".runtime-work"), None)
    pipeline = os.environ.get("SCENARIO_PIPELINE_OUTPUT_ROOT")
    if (scratch is None or not output.is_dir() or
            not pipeline or scratch not in Path(pipeline).resolve().parents):
        raise ValueError("fresh output and pipeline root must be under .runtime-work")
    return output


def _write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def stage_source_contract(output: Path, config: dict) -> dict:
    """Stage exact inputs required by PipelineCapture and the pinned sealer."""
    if any((output / name).exists() for name in
           ("config.json", "construction.json", "runner.py",
            "acquisition-provenance.json")):
        raise ValueError("Native source contract requires a fresh output")
    _write_new(output / "config.json", config)
    _write_new(output / "construction.json", config)
    with (output / "runner.py").open("xb") as stream:
        stream.write(Path(__file__).read_bytes())
    provenance = {"provenance_kind": "native", "diagnostic_fixture": False,
                  "case_id": config["case_id"],
                  "scope": "Original Native source protocol; physical and legal findings pending"}
    _write_new(output / "acquisition-provenance.json", provenance)
    return provenance


def _joined_image(frame: int, spec: dict, source: queue.Queue,
                  encoder: subprocess.Popen, numpy_module) -> None:
    image = source.get(timeout=30)
    while image.frame < frame:
        image = source.get(timeout=30)
    if image.frame != frame:
        raise RuntimeError("original camera/Native frame join failed")
    rgba = numpy_module.frombuffer(image.raw_data, dtype=numpy_module.uint8)
    if rgba.size != spec["width"] * spec["height"] * 4:
        raise RuntimeError("original camera byte count differs")
    rgb = rgba.reshape(spec["height"], spec["width"], 4)[:, :, :3][:, :, ::-1]
    encoder.stdin.write(rgb.tobytes())


def execute(condition: str, candidate: str, output: Path,
            host: str, port: int) -> None:
    config = construction(condition, candidate)
    check(condition, candidate)
    output = _under_scratch(output)
    import carla
    import numpy as np
    from pipeline_capture import PipelineCapture
    from worker_exchange.native_output import FrameMap, seal_capture
    from worker_exchange.world_restore import snapshot, restore

    client = carla.Client(host, port)
    client.set_timeout(180)
    prior = client.get_world()
    saved = snapshot(client)
    if saved["settings"].synchronous_mode or any(
        actor.type_id.startswith(("vehicle.", "walker.", "sensor."))
        for actor in prior.get_actors()
    ):
        raise RuntimeError("exclusive idle asynchronous Native world required")
    owned = []
    camera_queues = {}
    encoders = {}
    encoder_logs = {}
    encoder_exit_codes = {}
    capture = None
    changed = False
    restored = None
    error = None
    frames = 0
    try:
        world = client.generate_opendrive_world(open_drive())
        changed = True
        settings = world.get_settings()
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = 1 / config["frame_rate_hz"]
        world.apply_settings(settings)
        world.set_weather(carla.WeatherParameters.ClearNoon)
        mapping = world.get_map()
        blueprint = world.get_blueprint_library().find("vehicle.lincoln.mkz_2020")
        route = route_points("ego_entry")
        start = route[40]
        ego = world.spawn_actor(blueprint, carla.Transform(
            carla.Location(x=start[0], y=start[1], z=1.0),
            carla.Rotation(yaw=RAMP_HEADING * 180 / 3.141592653589793)))
        owned.append(ego)
        traffic = {}
        for label, x in zip(("approach_1", "approach_2"),
                            config["traffic_start_x_m"]):
            actor = world.spawn_actor(blueprint, carla.Transform(
                carla.Location(x=x, y=-1.75, z=1.0)))
            owned.append(actor)
            traffic[label] = actor
        stage_source_contract(output, config)
        _write_new(output / "authored-context.json", {
            "case_id": config["case_id"], "candidate_id": candidate,
            "law_id": config["law_id"], "cell_id": config["cell_id"],
            "map_source_sha256": sha256(mapping.to_opendrive().encode()).hexdigest(),
            "private_way_status_verified": False,
            "public_highway_status_verified": False,
            "legal_boundary_verified": False,
            "legal_safety_conclusion": None})
        for spec in cameras(config):
            camera_blueprint = world.get_blueprint_library().find("sensor.camera.rgb")
            for key, value in (("image_size_x", spec["width"]),
                               ("image_size_y", spec["height"]),
                               ("fov", spec["fov"]), ("sensor_tick", 0)):
                camera_blueprint.set_attribute(key, str(value))
            xyz = spec["xyz"]
            sensor = world.spawn_actor(camera_blueprint,
                carla.Transform(carla.Location(x=xyz[0], y=xyz[1], z=xyz[2]),
                                carla.Rotation(pitch=spec["pitch"], yaw=spec["yaw"])),
                attach_to=ego)
            owned.append(sensor)
            source = queue.Queue()
            sensor.listen(source.put)
            camera_queues[spec["name"]] = source
            encoder_logs[spec["name"]] = (output / (spec["name"] + ".encoder.log")).open("x")
            encoders[spec["name"]] = subprocess.Popen([
                "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-n",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                f"{spec['width']}x{spec['height']}", "-r", str(config["frame_rate_hz"]),
                "-i", "pipe:0", "-an", "-c:v", "ffv1", "-level", "1",
                str(output / (spec["name"] + ".mkv"))],
                stdin=subprocess.PIPE, stderr=encoder_logs[spec["name"]])
        capture = PipelineCapture(client, ego, output, config["case_id"],
                                  required_observations=[])
        initial_time = world.get_snapshot().timestamp.elapsed_seconds
        with (output / "private-entry-actors.jsonl").open("x") as actor_stream, \
             (output / "entry-camera-frames.jsonl").open("x") as camera_stream, \
             FrameMap(output / "video_frames.jsonl") as frame_map:
            for index in range(config["frame_count"]):
                row, command = step(world, ego, traffic, config, index,
                                    carla.VehicleControl, carla.Vector3D)
                native_frame = row["native_frame"]
                elapsed = world.get_snapshot().timestamp.elapsed_seconds - initial_time
                row["time_s"] = elapsed
                for spec in cameras(config):
                    _joined_image(native_frame, spec,
                                  camera_queues[spec["name"]],
                                  encoders[spec["name"]], np)
                camera_row = {"video_frame": index, "native_frame": native_frame,
                              "time_s": elapsed,
                              "camera_native_frames": {view: native_frame
                                                       for view in CAMERAS}}
                actor_stream.write(json.dumps(row, allow_nan=False) + "\n")
                camera_stream.write(json.dumps(camera_row, allow_nan=False) + "\n")
                capture.capture(native_frame, elapsed,
                                extra={"nrs_484b_410_entry": row,
                                       "engineering_controller": command})
                frame_map.append(native_frame, elapsed)
                frames += 1
    except BaseException as exc:
        error = {"type": type(exc).__name__, "message": str(exc),
                 "traceback": traceback.format_exc()}
    finally:
        if capture is not None:
            try:
                capture.close(confirmed=error is None)
            except BaseException as exc:
                error = error or {"capture_close_error": str(exc)}
        for name, encoder in encoders.items():
            try:
                encoder.stdin.close()
                encoder_exit_codes[name] = encoder.wait(timeout=180)
                if encoder_exit_codes[name] != 0:
                    raise RuntimeError("lossless camera encoder failed: " + name)
            except BaseException as exc:
                error = error or {"encoder_error": str(exc)}
            encoder_logs[name].close()
        for actor in reversed(owned):
            try:
                if actor.type_id.startswith("sensor.") and actor.is_listening:
                    actor.stop()
                actor.destroy()
            except BaseException as exc:
                error = error or {"owned actor cleanup error": str(exc)}
        if changed:
            try:
                restored = restore(client, saved)
            except BaseException as exc:
                error = error or {"world restore error": str(exc)}
        _write_new(output / "native-draft-report.json", {
            "case_id": config["case_id"], "candidate_id": candidate,
            "observed_frames": frames, "expected_frames": config["frame_count"],
            "world_restoration": restored, "error": error,
            "selected_delivery": False, "legal_safety_claimed": False})
        if error is None and frames == config["frame_count"]:
            try:
                seal_capture(output, frames=config["frame_count"],
                             restoration=restored, errors=[],
                             encoder_exit_codes=encoder_exit_codes,
                             context={"case_id": config["case_id"],
                                      "candidate_id": candidate,
                                      "legal_boundary_verified": False})
                from entry_capture_audit import audit
                _write_new(output / "native-source-audit.json", audit(output))
            except BaseException as exc:
                error = {"capture_seal_error": str(exc)}
        if error is not None:
            _write_new(output / "native-run-status.json", {
                "errors": [error], "case_id": config["case_id"],
                "candidate_id": candidate})
    if error:
        raise RuntimeError("Native entry draft failed; inspect native-draft-report.json")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--condition", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    if args.check:
        print(json.dumps(check(args.condition, args.candidate), allow_nan=False))
    else:
        if args.output_dir is None or args.host is None or args.port is None:
            raise ValueError("explicit owned Native endpoint and output required")
        execute(args.condition, args.candidate, args.output_dir,
                args.host, args.port)


if __name__ == "__main__":
    main()
