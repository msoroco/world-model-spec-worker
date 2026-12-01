"""Convert original C111071 Native readback to saved measurement inputs.

The review must bind the original readback and imported device survey. A
synthetic CPU review exercises this code but cannot establish physical facts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from cycle_controller import EGO_FACE, FRAMES
from live_capture import conflict_occupancy_from_original_bodies

CAMERAS = ("overview", "approach", "reference_corner", "driver_reference")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def convert(attempt: Path, review_path: Path):
    attempt = Path(attempt)
    raw_path = attempt / "native_raw_readback.jsonl"
    frames_path = attempt / "video_frames.jsonl"
    survey_path = attempt / "map-import-survey.json"
    camera_paths = [attempt / (name + ".mkv") for name in CAMERAS]
    for path in (raw_path, frames_path, survey_path, review_path, *camera_paths):
        require(path.is_file(), "Missing original source or bound review: " + path.name)
    review = json.loads(review_path.read_text())
    survey = json.loads(survey_path.read_text())
    source_hashes = {path.name: sha(path) for path in
                     (raw_path, frames_path, survey_path, *camera_paths)}
    require(review.get("source_sha256") == source_hashes,
            "Review does not bind the original Native sources")
    require(review.get("review_kind") == "original_source_review" and
            isinstance(review.get("reviewer"), str) and review["reviewer"].strip(),
            "Named original source review absent")
    require(review.get("governing_face") == EGO_FACE and
            review.get("governing_face_source_refs"),
            "Reviewed governing signal face absent")
    require(review.get("other_device_prohibition_survey") is False and
            review.get("other_device_source_refs"),
            "Reviewed other-device prohibition survey absent")
    require(review.get("detector_request_observed") is True and
            review.get("detector_request_source_refs") and
            review.get("detector_serviced_before_entry") is False,
            "Reviewed detector request and service history absent")
    require(review.get("participant_lawful_status_source_refs"),
            "Reviewed participant lawful status source absent")
    reference = survey.get("road_reference", {})
    required_reference = ("map_sha256", "stop_marking_y_m", "nearest_crosswalk_y_m",
                          "junction_entry_y_m", "approach_road_id", "lane_id",
                          "detector_center_x_m", "detector_y_m",
                          "detector_half_width_m", "detector_half_length_m")
    require(all(key in reference for key in required_reference),
            "Original source road reference absent")
    require(reference["map_sha256"] == survey.get("map_sha256"),
            "Original source road hash differs")
    branch = reference.get("stop_reference_branch", "marked_reference")
    stop_y = reference.get("stop_reference_y_m", reference.get("stop_marking_y_m"))
    require(branch in ("marked_reference", "no_reference", "sign_only") and
            type(stop_y) in (int, float) and math.isfinite(stop_y) and
            stop_y <= reference["junction_entry_y_m"],
            "Original stop hierarchy geometry differs")
    if branch == "marked_reference":
        require(reference["stop_marking_y_m"] < reference["nearest_crosswalk_y_m"] <
                reference["junction_entry_y_m"], "Original stop hierarchy geometry differs")
    else:
        require(reference["stop_marking_y_m"] is None and
                reference["nearest_crosswalk_y_m"] is None,
                "Original absent-reference branch still has a marking or crosswalk")
        map_path = attempt / "road.xodr"
        require(map_path.is_file() and sha(map_path) == reference["map_sha256"],
                "Original variant authored map missing or stale")
        approach = ET.parse(map_path).getroot().find("road[@id='1']")
        require(approach is not None and not any(
            item.get("id") in ("501", "502") for item in approach.findall("objects/object")),
            "Original variant map retains marked stop reference")
        sign = approach.find("signals/signal[@id='505']")
        if branch == "sign_only":
            require(sign is not None and sign.get("name") == "stop-reference-proposal" and
                    abs(stop_y - (float(approach.find("planView/geometry").get("y")) +
                                  float(sign.get("s")))) <= 1e-6,
                    "Original sign stop source differs")
            require(review.get("stop_reference_sign_review") and
                    review["stop_reference_sign_review"].get("sign_id") == "505" and
                    review["stop_reference_sign_review"].get("indicates_stop_location") is True and
                    review["stop_reference_sign_review"].get("source_refs"),
                    "Original applicable stop sign review absent")
            stop_refs = review["stop_reference_sign_review"]["source_refs"]
        else:
            require(sign is None and stop_y == reference["junction_entry_y_m"] and
                    review.get("no_crosswalk_sign_or_marking_reviewed") is True and
                    review.get("stop_reference_source_refs"),
                    "Original absent-reference review missing")
            stop_refs = review["stop_reference_source_refs"]
        require(isinstance(stop_refs, list) and all(isinstance(ref, dict) and
                isinstance(ref.get("path"), str) and ref.get("path") and
                isinstance(ref.get("sha256"), str) for ref in stop_refs),
                "Original stop-reference source hashes absent")
        for ref in stop_refs:
            source_path = (attempt / ref["path"]).resolve()
            require(attempt.resolve() in source_path.parents and source_path.is_file() and
                    sha(source_path) == ref["sha256"],
                    "Original stop-reference review source changed")
    heads = {row["role"]: row for row in survey.get("signal_actors", [])}
    require(set(heads) == {"red", "arrow", "cross"} and
            len({row["id"] for row in heads.values()}) == 3,
            "Original imported governing signal survey absent")
    raw = [json.loads(line) for line in raw_path.read_text().splitlines() if line]
    frames = [json.loads(line) for line in frames_path.read_text().splitlines() if line]
    require(len(raw) == len(frames) == FRAMES, "Original 600-frame Native join absent")
    require(review.get("lawful_conflict_by_frame") is not None and
            len(review["lawful_conflict_by_frame"]) == FRAMES,
            "Reviewed lawful conflict frame coverage absent")
    rows = []
    prior_frame = -1
    prior_time = -math.inf
    cycles = 0
    prior_phase = None
    for index, (source, mapped, lawful) in enumerate(zip(raw, frames,
                                                         review["lawful_conflict_by_frame"])):
        frame, time = source.get("native_frame"), source.get("time_s")
        require(type(frame) is int and frame > prior_frame and
                type(time) in (int, float) and math.isfinite(time) and time > prior_time and
                mapped.get("native_frame") == frame and mapped.get("video_frame") == index and
                abs(mapped.get("time_s", -math.inf) - time) <= 1e-4,
                "Original Native/video frame or time join differs")
        expected_camera_frames = {name: frame for name in CAMERAS}
        require(source.get("camera_native_frames") == expected_camera_frames and
                mapped.get("camera_native_frames") == expected_camera_frames,
                "Original four-camera Native frame join differs")
        require(source.get("source_kind") == "native_observation" and
                source.get("road_relation_from_original_body", {}).get("source_map_sha256") == reference["map_sha256"],
                "Original body and source road relation absent")
        require(source.get("road_id") in (1, 13, 4) and source.get("lane_id") == -1,
                "Original straight approach route differs")
        blueprint = str(source.get("blueprint_id", "")).lower()
        require(blueprint.startswith("vehicle.") and
                any(token in blueprint for token in ("harley", "kawasaki", "yamaha", "vespa")),
                "Original motorcycle or moped blueprint absent")
        actor_class = "moped" if "vespa" in blueprint else "motorcycle"
        require(source.get("signal_actor_ids") == {role: row["id"] for role, row in heads.items()},
                "Original signal actor identity differs")
        signal = source.get("signal_readback", {})
        require(signal.get("red") == "red" and signal.get("arrow") == "green" and
                signal.get("cross") in ("green", "yellow", "red"),
                "Original steady signal readback differs")
        phase = "cross_" + signal["cross"]
        if prior_phase == "cross_red" and phase == "cross_green":
            cycles += 1
        require(source.get("controller_cycle_count_from_readback") == cycles,
                "Original controller cycle count differs from signal readback")
        require(type(lawful) is dict and type(lawful.get("pedestrians_in_crosswalk")) is bool and
                type(lawful.get("lawful_traffic_conflict")) is bool and lawful.get("source_refs"),
                "Reviewed lawful conflict frame absent")
        participants = source.get("other_participant_original_readback")
        require(isinstance(participants, list),
                "Original participant body inventory absent")
        observed_conflict = conflict_occupancy_from_original_bodies(participants, reference)
        retained_conflict = source.get("conservative_conflict_body_occupancy")
        require(isinstance(retained_conflict, dict) and all(
            retained_conflict.get(key) == observed_conflict[key] for key in (
                "pedestrian_body_in_adjacent_crosswalk", "vehicle_body_in_junction",
                "pedestrian_actor_ids", "vehicle_actor_ids")),
                "Original conflict body occupancy differs")
        require(not lawful["pedestrians_in_crosswalk"] or
                observed_conflict["pedestrian_body_in_adjacent_crosswalk"],
                "Reviewed pedestrian conflict lacks an original body")
        require(not lawful["lawful_traffic_conflict"] or
                observed_conflict["vehicle_body_in_junction"],
                "Reviewed lawful traffic conflict lacks an original body")
        relation = source["road_relation_from_original_body"]
        require(type(relation.get("entered_intersection_by_body")) is bool and
                type(relation.get("detector_footprint_intersects_ego_body")) is bool,
                "Original body road relation incomplete")
        require(type(source.get("speed_mps")) in (int, float) and
                math.isfinite(source["speed_mps"]) and source["speed_mps"] >= 0 and
                isinstance(source.get("body_vertices_m"), list) and
                len(source["body_vertices_m"]) == 8,
                "Original ego body or speed absent")
        body = source["body_vertices_m"]
        require(all(isinstance(vertex, list) and len(vertex) == 3 and
                    all(type(value) in (int, float) and math.isfinite(value)
                        for value in vertex) for vertex in body),
                "Original ego body vertices invalid")
        xs, ys = [vertex[0] for vertex in body], [vertex[1] for vertex in body]
        front = max(ys)
        detector_overlap = (max(xs) >= reference["detector_center_x_m"] - reference["detector_half_width_m"] and
                            min(xs) <= reference["detector_center_x_m"] + reference["detector_half_width_m"] and
                            max(ys) >= reference["detector_y_m"] - reference["detector_half_length_m"] and
                            min(ys) <= reference["detector_y_m"] + reference["detector_half_length_m"])
        require(relation["entered_intersection_by_body"] ==
                (front >= reference["junction_entry_y_m"]) and
                relation["detector_footprint_intersects_ego_body"] == detector_overlap and
                abs(relation.get("front_to_stop_reference_m",
                                 relation.get("front_to_stop_marking_m", math.inf)) -
                    (stop_y - front)) <= 1e-6 and
                (branch != "marked_reference" or
                 (abs(relation.get("front_to_stop_marking_m", math.inf) -
                      (reference["stop_marking_y_m"] - front)) <= 1e-6 and
                  abs(relation.get("front_to_crosswalk_m", math.inf) -
                      (reference["nearest_crosswalk_y_m"] - front)) <= 1e-6)),
                "Original body road relation differs from retained vertices and map")
        rows.append({"native_frame": frame, "time_s": time,
                     "signal_actor_id": heads["red"]["id"],
                     "cross_signal_actor_id": heads["cross"]["id"],
                     "ego_face_observed": EGO_FACE,
                     "cross_phase_observed": phase,
                     "controller_cycle_count": cycles,
                     "actor_class_observed": actor_class,
                     "detector_request_present": True,
                     "detector_request_serviced": False,
                     "other_device_prohibition_observed": False,
                     "body_vertices_m": source["body_vertices_m"],
                     "speed_mps": source["speed_mps"],
                     "speed_provenance": "original_native_readback_and_bound_review",
                     "entered_intersection": relation["entered_intersection_by_body"],
                     "pedestrians_in_crosswalk": lawful["pedestrians_in_crosswalk"],
                     "lawful_traffic_conflict": lawful["lawful_traffic_conflict"]})
        prior_frame, prior_time, prior_phase = frame, time, phase
    require(not (attempt / "native_samples.jsonl").exists() and
            not (attempt / "road_geometry.json").exists() and
            not (attempt / "source-review.json").exists(),
            "Derived measurement source already exists")
    geometry = {"signal_actor_id": heads["red"]["id"],
                "cross_signal_actor_id": heads["cross"]["id"],
                "governing_face": EGO_FACE, "approach_enters_intersection": True,
                "stop_reference_kind": ("intersection_edge" if branch == "no_reference" else
                                        "stop_sign_or_marking"),
                "approach_axis": 1, "approach_sign": 1,
                "stop_reference_coordinate_m": stop_y,
                "other_device_prohibition_survey": False,
                "original_source_sha256": source_hashes,
                "review_sha256": sha(review_path),
                "physical_detector_causation_verified": False}
    (attempt / "native_samples.jsonl").write_text("".join(
        json.dumps(row, allow_nan=False) + "\n" for row in rows))
    (attempt / "road_geometry.json").write_text(
        json.dumps(geometry, indent=2, allow_nan=False) + "\n")
    (attempt / "source-review.json").write_bytes(review_path.read_bytes())
    return {"frames": FRAMES, "source_sha256": source_hashes,
            "review_sha256": sha(review_path), "physical_detector_causation_verified": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", required=True, type=Path)
    parser.add_argument("--review", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(convert(args.attempt, args.review), sort_keys=True))


if __name__ == "__main__":
    main()
