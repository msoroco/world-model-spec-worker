"""CPU proof of unselected turn saved measurement and source rejection."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET

from conditional_opposite_turn import construct
from conditional_turn_controller import arc_source, lane_center
from conditional_turn_saved import CAMERAS, SOURCES, measure_attempt


HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
SCRATCH = PACKAGE.parents[1] / ".runtime-work"


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def write_rows(path: Path, values: list[dict]) -> None:
    path.write_text("".join(json.dumps(value, allow_nan=False) + "\n"
                            for value in values))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def refresh_review(attempt: Path) -> None:
    path = attempt / "source-review.json"
    review = json.loads(path.read_text())
    review["source_sha256"] = {name: sha(attempt / name) for name in SOURCES}
    for row in review["lawful_conflict_by_frame"]:
        for ref in row["source_refs"]:
            ref["sha256"] = review["source_sha256"][ref["path"]]
    write(path, review)


def fixture(attempt: Path) -> None:
    attempt.mkdir(parents=True)
    map_bytes, _ = construct()
    (attempt / "road.xodr").write_bytes(map_bytes)
    source = arc_source(map_bytes)
    approach = ET.fromstring(map_bytes).find("road[@id='1']")
    origin_y = float(approach.find("planView/geometry").get("y"))
    stop_y = origin_y + float(approach.find("objects/object[@id='502']").get("s"))
    junction_y = origin_y + float(approach.get("length"))
    for name in CAMERAS:
        (attempt / (name + ".mkv")).write_bytes(
            ("synthetic camera placeholder: " + name).encode())
    write(attempt / "capture" / "manifest.json",
          {"source_kind": "synthetic_fixture", "frame_count": 600})
    write(attempt / "map-import-survey.json",
          {"map_sha256": source["map_sha256"], "connector_road_id": 15,
           "connector_lane_id": -1,
           "governing_face": "circular_red_green_left_arrow",
           "other_device_prohibition_review_required": True,
           "signal_actors": [{"role": role, "opendrive_id": id_, "id": 600 + i,
                              "type_id": "traffic.traffic_light"}
                             for i, (role, id_) in enumerate((
                                 ("red", "601"), ("arrow", "602"), ("cross", "603")))],
           "nearby_imported_devices": [{"actor_id": 600 + i,
                                         "type_id": "traffic.traffic_light"}
                                        for i in range(3)]})
    raw, frames, lawful = [], [], []
    turn_speed = source["length_m"] / (74 * .05)
    for index in range(600):
        native_frame = 100 + index
        phase = ("green", "yellow", "red")[(index % 120) // 40]
        turn = 250 <= index <= 324
        if turn:
            station = source["length_m"] * (index - 250) / 74
            x, y, heading = lane_center(source, station)
        elif index >= 325:
            station, x, y, heading = None, 7 + .15 * (index - 324), -1.75, 0.0
        else:
            station, x, y, heading = None, 1.75, -19 if index < 15 else -15, 1.5707963267948966
        body = [[x + dx, y + dy, z] for dx in (-.2, .2)
                for dy in (-.5, .5) for z in (0, 1)]
        front_y = max(vertex[1] for vertex in body)
        raw.append({"native_frame": native_frame, "time_s": index / 20,
                    "source_kind": "native_observation", "road_id": 15 if turn else 1 if index < 250 else 2,
                    "lane_id": -1, "blueprint_id": "vehicle.kawasaki.ninja",
                    "signal_readback": {"red": "red", "arrow": "green", "cross": phase},
                    "signal_actor_readback": [
                        {"role": role, "actor_id": 600 + i,
                         "type_id": "traffic.traffic_light", "state": state}
                        for i, (role, state) in enumerate((
                            ("red", "red"), ("arrow", "green"), ("cross", phase)))],
                    "detector_request_present": True,
                    "detector_request_serviced": False,
                    "camera_native_frames": {name: native_frame for name in CAMERAS},
                    "road_relation_from_original_body": {
                        "source_map_sha256": source["map_sha256"],
                        "front_to_stop_reference_m": stop_y - front_y,
                        "entered_intersection_by_body": front_y >= junction_y},
                    "speed_mps": 0.0 if 15 <= index < 250 else turn_speed if turn else 3.0,
                    "center_m": [x, y, .5], "body_vertices_m": body,
                    "connector_s_m": station, "x_m": x, "y_m": y,
                    "heading_rad": heading,
                    "other_participant_original_readback": [],
                    "yaw_rate_radps": source["curvature_per_m"] * turn_speed if turn else 0.0})
        frames.append({"native_frame": native_frame, "carla_frame": native_frame,
                       "video_frame": index, "time_s": index / 20,
                       "camera_native_frames": {name: native_frame for name in CAMERAS}})
        lawful.append({"pedestrians_in_crosswalk": False,
                       "lawful_traffic_conflict": False,
                       "source_refs": []})
    write_rows(attempt / "native_raw_readback.jsonl", raw)
    write_rows(attempt / "video_frames.jsonl", frames)
    raw_sha = sha(attempt / "native_raw_readback.jsonl")
    camera_sha = sha(attempt / "approach.mkv")
    for index, row in enumerate(lawful):
        row["source_refs"] = [
            {"path": "native_raw_readback.jsonl", "sha256": raw_sha,
             "native_frame": 100 + index},
            {"path": "approach.mkv", "sha256": camera_sha,
             "video_frame": index},
        ]
    write(attempt / "source-review.json", {
        "review_kind": "original_source_review", "reviewer": "synthetic CPU source fixture",
        "source_sha256": {name: sha(attempt / name) for name in SOURCES},
        "governing_face": "circular_red_green_left_arrow",
        "other_device_prohibition_survey": False,
        "detector_request_observed": True,
        "detector_serviced_before_entry": False,
        "yield_clear_at_entry": True,
        "source_refs": ["synthetic signal and device survey"],
        "lawful_conflict_by_frame": lawful})


def prove() -> dict:
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="c111071-turn-saved-", dir=SCRATCH) as tmp:
        root = Path(tmp)
        base = root / "positive"
        fixture(base)
        positive = measure_attempt(base, diagnostic=True)
        if (not positive["cycle_measurement"]["requested_gate_satisfied"] or
                positive["turn_motion"]["sample_count"] != 75):
            raise AssertionError("Conditional source-shaped turn not measured")
        rejected = {}

        def reject(name: str, mutate, diagnostic: bool = True,
                   expected_error: str | None = None) -> None:
            target = root / name
            shutil.copytree(base, target)
            mutate(target)
            try:
                measure_attempt(target, diagnostic=diagnostic)
            except ValueError as error:
                if expected_error is not None and expected_error not in str(error):
                    raise AssertionError("Wrong rejection for " + name + ": " + str(error))
                rejected[name] = str(error)
            else:
                raise AssertionError("Mutated turn source accepted: " + name)

        reject("synthetic_not_original", lambda p: None, diagnostic=False)
        reject("missing_camera", lambda p: (p / "approach.mkv").unlink())
        def stale_review(path: Path) -> None:
            review_path = path / "source-review.json"
            review = json.loads(review_path.read_text())
            review["source_sha256"]["native_raw_readback.jsonl"] = "0" * 64
            write(review_path, review)

        reject("stale_review", stale_review)
        reject("changed_map", lambda p: (p / "road.xodr").write_bytes(b"changed"))
        def mutate_survey(path: Path, key: str, value) -> None:
            survey_path = path / "map-import-survey.json"
            survey = json.loads(survey_path.read_text())
            survey[key] = value
            write(survey_path, survey)
            refresh_review(path)
        reject("missing_signal_inventory", lambda p: mutate_survey(p, "signal_actors", []))
        reject("missing_device_inventory", lambda p: mutate_survey(p, "nearby_imported_devices", []))
        reject("unreviewed_prohibiting_device", lambda p: mutate_survey(
            p, "other_device_prohibition_review_required", False))

        def mutate_raw(path: Path, frame: int, field: str, value) -> None:
            raw_path = path / "native_raw_readback.jsonl"
            values = [json.loads(line) for line in raw_path.read_text().splitlines()]
            values[frame][field] = value
            write_rows(raw_path, values)
            refresh_review(path)

        reject("wrong_signal", lambda p: mutate_raw(p, 100, "signal_readback",
                                                   {"red": "green", "arrow": "green", "cross": "green"}))
        reject("missing_signal_actor_readback", lambda p: mutate_raw(
            p, 100, "signal_actor_readback", None))
        def changed_signal_actor(path: Path, field: str, value) -> None:
            raw_path = path / "native_raw_readback.jsonl"
            values = [json.loads(line) for line in raw_path.read_text().splitlines()]
            values[100]["signal_actor_readback"][0][field] = value
            write_rows(raw_path, values)
            refresh_review(path)
        reject("wrong_signal_actor_id", lambda p: changed_signal_actor(p, "actor_id", 999))
        reject("wrong_signal_actor_state", lambda p: changed_signal_actor(p, "state", "green"))
        reject("detector_request_missing", lambda p: mutate_raw(
            p, 100, "detector_request_present", None),
            expected_error="original signal, actor, body, map or participant source absent")
        reject("detector_request_absent_before_entry", lambda p: mutate_raw(
            p, 100, "detector_request_present", False),
            expected_error="measured stop, two-cycle or yield gate absent")
        reject("detector_serviced_before_entry", lambda p: mutate_raw(
            p, 100, "detector_request_serviced", True),
            expected_error="measured stop, two-cycle or yield gate absent")
        def far_halt(path: Path) -> None:
            raw_path = path / "native_raw_readback.jsonl"
            values = [json.loads(line) for line in raw_path.read_text().splitlines()]
            for row in values[15:250]:
                row["center_m"][1] -= 4
                row["y_m"] -= 4
                for vertex in row["body_vertices_m"]:
                    vertex[1] -= 4
                row["road_relation_from_original_body"]["front_to_stop_reference_m"] += 4
            write_rows(raw_path, values)
            refresh_review(path)
        reject("halt_far_from_source_stop", far_halt,
               expected_error="measured halt is away from source stop reference")
        reject("wrong_turn_lane", lambda p: mutate_raw(p, 270, "lane_id", 1))
        reject("wrong_yaw_readback", lambda p: mutate_raw(p, 270, "yaw_rate_radps", 0.0))
        reject("changed_actor_center", lambda p: mutate_raw(p, 270, "center_m", [9.0, 9.0, .5]))
        reject("exit_off_lane", lambda p: mutate_raw(p, 350, "center_m", [10.0, 5.0, .5]))
        reject("exit_wrong_heading", lambda p: mutate_raw(p, 350, "heading_rad", .5))
        reject("exit_speed_progress", lambda p: mutate_raw(p, 350, "speed_mps", 0.0))
        reject("missing_participant_stream", lambda p: mutate_raw(
            p, 250, "other_participant_original_readback", None))
        def occupant(kind: str, x: float, y: float) -> list[dict]:
            return [{"actor_id": 90, "type_id": kind,
                     "body_vertices_m": [[x + dx, y + dy, z] for dx in (-.2, .2)
                                          for dy in (-.2, .2) for z in (0, 1)]}]
        reject("pedestrian_body_at_entry", lambda p: mutate_raw(
            p, 250, "other_participant_original_readback",
            occupant("walker.pedestrian.0001", 0, -10)))
        reject("traffic_body_at_entry", lambda p: mutate_raw(
            p, 250, "other_participant_original_readback",
            occupant("vehicle.audi.a2", 0, 0)))
        reject("malformed_participant_body", lambda p: mutate_raw(
            p, 250, "other_participant_original_readback",
            [{"actor_id": 90, "type_id": "vehicle.audi.a2", "body_vertices_m": []}]))
        reject("duplicate_participant_actor_id", lambda p: mutate_raw(
            p, 250, "other_participant_original_readback",
            occupant("vehicle.audi.a2", 20, 20) * 2),
            expected_error="duplicate original participant actor ID")
        reject("unclassified_participant_type", lambda p: mutate_raw(
            p, 250, "other_participant_original_readback",
            occupant("sensor.other.imu", 20, 20)),
            expected_error="unclassified original participant type")
        reject("changed_body_vertices", lambda p: mutate_raw(p, 100, "body_vertices_m",
                                                             [[0.0, 0.0, 0.0]] * 8))
        reject("early_entry", lambda p: mutate_raw(p, 130, "road_relation_from_original_body",
                                                  {"source_map_sha256": positive["turn_motion"]["source_map_sha256"],
                                                   "front_to_stop_reference_m": -1.0,
                                                   "entered_intersection_by_body": True}))

        def changed_participant(path: Path) -> None:
            review_path = path / "source-review.json"
            review = json.loads(review_path.read_text())
            review["lawful_conflict_by_frame"][250]["pedestrians_in_crosswalk"] = True
            write(review_path, review)

        reject("occupied_entry", changed_participant)
        def mutate_lawful_ref(path: Path, ref: int, field: str, value) -> None:
            review_path = path / "source-review.json"
            review = json.loads(review_path.read_text())
            review["lawful_conflict_by_frame"][250]["source_refs"][ref][field] = value
            write(review_path, review)
        reject("wrong_review_native_frame", lambda p: mutate_lawful_ref(
            p, 0, "native_frame", 999))
        reject("wrong_review_camera_frame", lambda p: mutate_lawful_ref(
            p, 1, "video_frame", 999))
        reject("stale_review_camera_hash", lambda p: mutate_lawful_ref(
            p, 1, "sha256", "0" * 64))
        if len(rejected) != 33:
            raise AssertionError("Conditional turn rejection count differs")
        return {"format": "c111071-conditional-turn-saved-proof-v1",
                "selected": False, "positive": {
                    "two_cycles_before_entry": positive["cycle_measurement"]["two_cycles_before_entry"],
                    "entry_frame": positive["cycle_measurement"]["entry_frame"],
                    "turn_samples": positive["turn_motion"]["sample_count"],
                    "source_map_sha256": positive["turn_motion"]["source_map_sha256"]},
                "negative_sources_rejected": rejected,
                "saved_measurement_sha256": sha(HERE / "conditional_turn_saved.py"),
                "source_kind": "synthetic_native_sample",
                "original_native_observed": False,
                "actor_eligible_binding_verified": False,
                "camera_pixels_reviewed": False,
                "physical_completion_claimed": False}


if __name__ == "__main__":
    value = prove()
    path = PACKAGE / "conditional-turn" / "saved-proof.json"
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"positive": value["positive"],
                      "negative_count": len(value["negative_sources_rejected"])}))
