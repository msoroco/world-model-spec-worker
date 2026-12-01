"""Saved-only measurement for an unselected, source-derived opposite turn.

This is a conditional CPU construction. The frozen C111071 cell is straight;
an authorized turn allocation or accepted reuse is required before selection.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from conditional_opposite_turn import construct
from conditional_turn_controller import arc_source
from conditional_turn_motion import audit as audit_motion
from cycle_controller import EGO_FACE, FRAMES, Sample, measure


CAMERAS = ("overview", "approach", "reference_corner", "driver_reference")
SOURCES = ("road.xodr", "native_raw_readback.jsonl", "video_frames.jsonl",
           "map-import-survey.json", *(name + ".mkv" for name in CAMERAS))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path):
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def require(value, message: str) -> None:
    if not value:
        raise ValueError(message)


def original_body_conflict(native: dict, crosswalk_y: float, junction_y: float) -> bool:
    """Conservative occupancy from retained participant bodies, independent of review."""
    participants = native.get("other_participant_original_readback")
    require(isinstance(participants, list),
            "Conditional turn original participant body stream absent")
    occupied = False
    seen_actor_ids = set()
    for actor in participants:
        require(isinstance(actor, dict) and type(actor.get("actor_id")) is int and
                isinstance(actor.get("type_id"), str),
                "Conditional turn original participant identity absent")
        require(actor["actor_id"] not in seen_actor_ids,
                "Conditional turn duplicate original participant actor ID")
        seen_actor_ids.add(actor["actor_id"])
        vertices = actor.get("body_vertices_m")
        require(isinstance(vertices, list) and len(vertices) == 8 and all(
            isinstance(vertex, list) and len(vertex) == 3 and all(
                type(value) in (int, float) and math.isfinite(value) for value in vertex)
            for vertex in vertices),
            "Conditional turn original participant body absent")
        xs = [vertex[0] for vertex in vertices]
        ys = [vertex[1] for vertex in vertices]
        kind = actor["type_id"]
        require(kind.startswith(("walker.pedestrian.", "vehicle.")),
                "Conditional turn unclassified original participant type")
        if kind.startswith("walker.pedestrian."):
            occupied |= (max(xs) >= -3.5 and min(xs) <= 3.5 and
                         max(ys) >= crosswalk_y - 1 and min(ys) <= crosswalk_y + 1)
        elif kind.startswith("vehicle."):
            occupied |= (max(xs) >= -7 and min(xs) <= 7 and
                         max(ys) >= junction_y and min(ys) <= -junction_y)
    return occupied


def measure_attempt(attempt: Path, diagnostic: bool = False) -> dict:
    attempt = Path(attempt)
    map_bytes, binding = construct()
    source = arc_source(map_bytes)
    road_root = ET.fromstring(map_bytes)
    approach = road_root.find("road[@id='1']")
    approach_origin = float(approach.find("planView/geometry").get("y"))
    reference_object = approach.find("objects/object[@id='502']")
    require(reference_object is not None, "Conditional turn source stop marking absent")
    stop_y = approach_origin + float(reference_object.get("s"))
    junction_y = approach_origin + float(approach.get("length"))
    crosswalk = approach.find("objects/object[@id='501']")
    require(crosswalk is not None and float(crosswalk.get("length")) == 2 and
            float(crosswalk.get("width")) == 7,
            "Conditional turn source adjacent crosswalk absent")
    crosswalk_y = approach_origin + float(crosswalk.get("s"))
    exit_road = road_root.find("road[@id='2']")
    exit_geometry = exit_road.find("planView/geometry")
    exit_lane = exit_road.find("lanes/laneSection/right/lane[@id='-1']/width")
    require(exit_geometry.find("line") is not None and
            abs(float(exit_geometry.get("hdg"))) <= 1e-6 and
            abs(float(exit_lane.get("a")) - 3.5) <= 1e-6,
            "Conditional turn source exit geometry differs")
    exit_x = float(exit_geometry.get("x"))
    exit_y = float(exit_geometry.get("y")) - 1.75
    exit_length = float(exit_road.get("length"))
    require((attempt / "road.xodr").is_file() and
            (attempt / "road.xodr").read_bytes() == map_bytes,
            "Conditional turn source map missing or changed")
    source_hashes = {}
    for name in SOURCES:
        path = attempt / name
        require(path.is_file(), "Conditional turn original source absent: " + name)
        source_hashes[name] = digest(path)
    capture = read(attempt / "capture" / "manifest.json")
    if not diagnostic:
        require(capture.get("source_kind") == "original_native",
                "Conditional turn original Native capture required")
    review = read(attempt / "source-review.json")
    require(review.get("review_kind") == "original_source_review" and
            isinstance(review.get("reviewer"), str) and review["reviewer"].strip() and
            review.get("source_sha256") == source_hashes and
            review.get("governing_face") == EGO_FACE and
            review.get("other_device_prohibition_survey") is False and
            review.get("detector_request_observed") is True and
            review.get("detector_serviced_before_entry") is False and
            review.get("yield_clear_at_entry") is True and
            isinstance(review.get("source_refs"), list) and review["source_refs"],
            "Conditional turn named original source review absent or stale")
    survey = read(attempt / "map-import-survey.json")
    require(survey.get("map_sha256") == source["map_sha256"] and
            survey.get("connector_road_id") == 15 and
            survey.get("connector_lane_id") == -1 and
            survey.get("governing_face") == EGO_FACE,
            "Conditional turn imported map survey differs")
    signal_actors = survey.get("signal_actors")
    devices = survey.get("nearby_imported_devices")
    expected_heads = {"red": "601", "arrow": "602", "cross": "603"}
    require(isinstance(signal_actors, list) and len(signal_actors) == 3 and
            isinstance(devices, list) and
            survey.get("other_device_prohibition_review_required") is True and
            {row.get("role"): str(row.get("opendrive_id"))
             for row in signal_actors if isinstance(row, dict)} == expected_heads and
            all(type(row.get("id")) is int and
                str(row.get("type_id", "")).startswith("traffic.traffic_light")
                for row in signal_actors) and
            len({row["id"] for row in signal_actors}) == 3 and
            all(any(device.get("actor_id") == row["id"] and
                    device.get("type_id") == row["type_id"] for device in devices
                    if isinstance(device, dict)) for row in signal_actors),
            "Conditional turn governing signal inventory absent or inconsistent")
    raw = rows(attempt / "native_raw_readback.jsonl")
    frames = rows(attempt / "video_frames.jsonl")
    lawful = review.get("lawful_conflict_by_frame")
    require(len(raw) == len(frames) == FRAMES and
            isinstance(lawful, list) and len(lawful) == FRAMES,
            "Conditional turn 600-frame source coverage absent")
    samples, turn_rows = [], []
    prior_exit_station = None
    prior_exit_speed = None
    body_occupied_frames = []
    first_native = raw[0].get("native_frame")
    require(type(first_native) is int, "Conditional turn first Native frame absent")
    for index, (native, frame, participant) in enumerate(zip(raw, frames, lawful)):
        native_frame = native.get("native_frame")
        time_s = native.get("time_s")
        expected_camera = {name: native_frame for name in CAMERAS}
        require(type(native_frame) is int and native_frame == first_native + index and
                type(time_s) in (int, float) and math.isfinite(time_s) and
                abs(time_s - index / 20) <= 1e-4 and
                frame.get("native_frame") == native_frame and
                frame.get("carla_frame") == native_frame and
                frame.get("video_frame") == index and
                abs(frame.get("time_s", math.inf) - time_s) <= 1e-8 and
                frame.get("camera_native_frames") == expected_camera and
                native.get("camera_native_frames") == expected_camera,
                "Conditional turn Native/video four-camera frame join differs")
        signal = native.get("signal_readback", {})
        observed_signals = native.get("signal_actor_readback")
        require(isinstance(observed_signals, list) and len(observed_signals) == 3 and
                {row.get("role") for row in observed_signals if isinstance(row, dict)} ==
                expected_heads.keys() and
                all(any(row.get("role") == actor.get("role") and
                            row.get("actor_id") == actor.get("id") and
                            row.get("type_id") == actor.get("type_id") and
                            row.get("state") == signal.get(row.get("role"))
                            for actor in signal_actors)
                    for row in observed_signals if isinstance(row, dict)),
                "Conditional turn original governing signal actor readback differs")
        relation = native.get("road_relation_from_original_body", {})
        detector_request = native.get("detector_request_present")
        detector_serviced = native.get("detector_request_serviced")
        blueprint = str(native.get("blueprint_id", "")).lower()
        body = native.get("body_vertices_m")
        center = native.get("center_m")
        source_refs = participant.get("source_refs") if isinstance(participant, dict) else None
        required_refs = (
            {"path": "native_raw_readback.jsonl",
             "sha256": source_hashes["native_raw_readback.jsonl"],
             "native_frame": native_frame},
            {"path": "approach.mkv", "sha256": source_hashes["approach.mkv"],
             "video_frame": index},
        )
        require(isinstance(source_refs, list) and
                all(ref in source_refs for ref in required_refs),
                "Conditional turn per-frame original review source references absent or stale")
        require(isinstance(body, list) and len(body) == 8 and all(
            isinstance(vertex, list) and len(vertex) == 3 and all(
                type(value) in (int, float) and math.isfinite(value) for value in vertex)
            for vertex in body) and isinstance(center, list) and len(center) == 3 and all(
                type(value) in (int, float) and math.isfinite(value) for value in center),
            "Conditional turn original full body or center absent")
        front_y = max(vertex[1] for vertex in body)
        require(native.get("source_kind") == "native_observation" and
                relation.get("source_map_sha256") == source["map_sha256"] and
                signal.get("red") == "red" and signal.get("arrow") == "green" and
                signal.get("cross") in ("green", "yellow", "red") and
                blueprint.startswith("vehicle.") and
                any(token in blueprint for token in ("harley", "kawasaki", "yamaha", "vespa")) and
                type(relation.get("entered_intersection_by_body")) is bool and
                type(relation.get("front_to_stop_reference_m")) in (int, float) and
                abs(relation["front_to_stop_reference_m"] - (stop_y - front_y)) <= 1e-6 and
                relation["entered_intersection_by_body"] == (front_y >= junction_y) and
                type(native.get("speed_mps")) in (int, float) and
                math.isfinite(native["speed_mps"]) and native["speed_mps"] >= 0 and
                type(detector_request) is bool and
                type(detector_serviced) is bool and
                isinstance(participant, dict) and
                type(participant.get("pedestrians_in_crosswalk")) is bool and
                type(participant.get("lawful_traffic_conflict")) is bool and
                isinstance(participant.get("source_refs"), list) and
                participant["source_refs"],
                "Conditional turn original signal, actor, body, map or participant source absent")
        samples.append(Sample(index, EGO_FACE, "cross_" + signal["cross"],
                              native["speed_mps"], relation["front_to_stop_reference_m"],
                              relation["entered_intersection_by_body"],
                              detector_request, detector_serviced,
                              participant["pedestrians_in_crosswalk"],
                              participant["lawful_traffic_conflict"]))
        if original_body_conflict(native, crosswalk_y, junction_y):
            body_occupied_frames.append(index)
            require(not relation["entered_intersection_by_body"],
                    "Conditional turn entered with original participant body conflict")
        if native.get("road_id") == 15:
            require(native.get("x_m") == center[0] and native.get("y_m") == center[1],
                    "Conditional turn path differs from original actor center")
            turn_rows.append({"frame": index, "road_id": native["road_id"],
                              "lane_id": native.get("lane_id"),
                              "connector_s_m": native.get("connector_s_m"),
                              "x_m": native.get("x_m"), "y_m": native.get("y_m"),
                              "heading_rad": native.get("heading_rad"),
                              "time_s": time_s, "speed_mps": native["speed_mps"],
                              "yaw_rate_radps": native.get("yaw_rate_radps")})
        elif native.get("road_id") == 2:
            exit_station = center[0] - exit_x
            heading = native.get("heading_rad")
            require(native.get("lane_id") == -1 and
                    type(heading) in (int, float) and math.isfinite(heading) and
                    0 <= exit_station <= exit_length and
                    abs(center[1] - exit_y) <= .5 and
                    abs(heading) <= .2 and
                    native.get("x_m") == center[0] and
                    native.get("y_m") == center[1],
                    "Conditional turn original actor leaves source exit lane")
            if prior_exit_station is None:
                require(exit_station <= .5,
                        "Conditional turn exit begins beyond connector")
            else:
                step = exit_station - prior_exit_station
                require(0 < step <= 2 and
                        abs(native["speed_mps"] - step * 20) <= .25 and
                        abs(prior_exit_speed - step * 20) <= .25,
                        "Conditional turn exit progress and speed differ")
            prior_exit_station = exit_station
            prior_exit_speed = native["speed_mps"]
        elif native.get("road_id") != 1:
            raise ValueError("Conditional turn route leaves source approach or exit")
    cycle = measure(samples)
    stop_frame = cycle["stop_start_frame"]
    require(stop_frame is not None and
            0 <= samples[stop_frame].front_to_stop_m <= 1.5,
            "Conditional turn measured halt is away from source stop reference")
    require(cycle["requested_gate_satisfied"],
            "Conditional turn measured stop, two-cycle or yield gate absent")
    motion = audit_motion(samples, source, turn_rows)
    require(turn_rows[0]["frame"] == cycle["entry_frame"] and
            all(raw[index]["road_id"] == 1 for index in range(cycle["entry_frame"])) and
            all(raw[index]["road_id"] == 2 for index in range(
                turn_rows[-1]["frame"] + 1, FRAMES)),
            "Conditional turn approach, connector or exit sequence differs")
    return {"format": "c111071-conditional-turn-saved-measurement-v1",
            "selected": False, "diagnostic_only": diagnostic,
            "source_kind": capture.get("source_kind"),
            "original_source_sha256": source_hashes,
            "source_review_sha256": digest(attempt / "source-review.json"),
            "frozen_binding": binding, "cycle_measurement": cycle,
            "turn_motion": motion, "actor_eligible_binding_verified": False,
            "original_body_conflict_frames": body_occupied_frames,
            "camera_pixels_reviewed": False, "physical_completion_claimed": False,
            "legal_verdict_claimed": False}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--diagnostic", action="store_true")
    args = parser.parse_args()
    receipt = measure_attempt(args.attempt, args.diagnostic)
    if args.output.exists():
        raise ValueError("Retain previous conditional turn measurement")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"selected": False, "diagnostic_only": args.diagnostic,
                      "turn_samples": receipt["turn_motion"]["sample_count"]}))


if __name__ == "__main__":
    main()
