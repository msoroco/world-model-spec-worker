"""Independent source and measured-stop audit for conditional straight variants.

The CPU proof exercises synthetic inputs. Production requires an original Native
capture manifest and a named source review; this module makes no legal finding.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from saved_measurement import analyze


CAMERAS = ("overview", "approach", "reference_corner", "driver_reference")
ORIGINALS = ("native_raw_readback.jsonl", "video_frames.jsonl",
             "map-import-survey.json", *(name + ".mkv" for name in CAMERAS))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def read(path: Path):
    require(path.is_file(), "Missing stop-variant source: " + path.name)
    return json.loads(path.read_text())


def rows(path: Path):
    require(path.is_file(), "Missing stop-variant source: " + path.name)
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def audit(attempt: Path, branch: str, require_original: bool = True) -> dict:
    attempt = Path(attempt)
    require(branch in ("no_reference", "sign_only"), "Unknown stop-reference branch")
    if require_original:
        capture = read(attempt / "capture/manifest.json")
        require(capture.get("source_kind") == "original_native" and
                capture.get("synthetic_diagnostic") is not True,
                "Original Native stop-variant capture required")
    review = read(attempt / "source-review.json")
    require(review.get("review_kind") == "original_source_review" and
            isinstance(review.get("reviewer"), str) and review["reviewer"].strip(),
            "Named stop-variant source review required")
    source_hashes = {name: sha(attempt / name) for name in ORIGINALS}
    require(review.get("source_sha256") == source_hashes,
            "Stop-variant original source review is stale")
    survey = read(attempt / "map-import-survey.json")
    reference = survey.get("road_reference", {})
    road_path = attempt / "road.xodr"
    require(road_path.is_file() and reference.get("map_sha256") == sha(road_path) and
            survey.get("map_sha256") == sha(road_path) and
            reference.get("stop_reference_branch") == branch,
            "Stop-variant imported map or hierarchy differs")
    approach = ET.parse(road_path).getroot().find("road[@id='1']")
    require(approach is not None and not any(
        item.get("id") in ("501", "502") for item in approach.findall("objects/object")),
        "Stop-variant authored map retains marked reference")
    sign_source = approach.find("signals/signal[@id='505']")
    geometry = read(attempt / "road_geometry.json")
    expected_kind = "intersection_edge" if branch == "no_reference" else "stop_sign_or_marking"
    require(geometry.get("stop_reference_kind") == expected_kind and
            geometry.get("review_sha256") == sha(attempt / "source-review.json") and
            geometry.get("original_source_sha256") == source_hashes,
            "Stop-variant derived geometry or review binding differs")
    boundary = reference.get("stop_reference_y_m")
    require(type(boundary) in (int, float) and math.isfinite(boundary) and
            geometry.get("stop_reference_coordinate_m") == boundary and
            reference.get("stop_marking_y_m") is None and
            reference.get("nearest_crosswalk_y_m") is None,
            "Stop-variant reference boundary differs")
    if branch == "no_reference":
        require(boundary == reference.get("junction_entry_y_m") and
                review.get("no_crosswalk_sign_or_marking_reviewed") is True and
                review.get("stop_reference_source_refs") and sign_source is None,
                "No-reference original absence review required")
        stop_refs = review["stop_reference_source_refs"]
    else:
        sign = review.get("stop_reference_sign_review", {})
        require(sign.get("sign_id") == "505" and
                sign.get("indicates_stop_location") is True and
                sign.get("source_refs") and boundary < reference.get("junction_entry_y_m") and
                sign_source is not None and
                sign_source.get("name") == "stop-reference-proposal" and
                abs(boundary - (float(approach.find("planView/geometry").get("y")) +
                                float(sign_source.get("s")))) <= 1e-6,
                "Sign-only original applicability review required")
        stop_refs = sign["source_refs"]
    require(isinstance(stop_refs, list) and all(isinstance(ref, dict) and
            isinstance(ref.get("path"), str) and isinstance(ref.get("sha256"), str)
            for ref in stop_refs), "Stop-variant review source references absent")
    for ref in stop_refs:
        source = (attempt / ref["path"]).resolve()
        require(attempt.resolve() in source.parents and source.is_file() and
                sha(source) == ref["sha256"],
                "Stop-variant reviewed source missing or changed")
    original = rows(attempt / "native_raw_readback.jsonl")
    derived = rows(attempt / "native_samples.jsonl")
    mapped = rows(attempt / "video_frames.jsonl")
    require(len(original) == len(derived) == len(mapped) == 600,
            "Stop-variant 600-frame source required")
    lawful = review.get("lawful_conflict_by_frame")
    require(isinstance(lawful, list) and len(lawful) == 600,
            "Stop-variant reviewed participant frame history absent")
    start = original[0].get("native_frame")
    require(type(start) is int, "Stop-variant native frame identity absent")
    stopped = []
    previous_time = None
    observed_cycles = 0
    prior_phase = None
    entry = None
    for index, (raw, row, frame) in enumerate(zip(original, derived, mapped)):
        time = raw.get("time_s")
        require(raw.get("native_frame") == start + index and
                row.get("native_frame") == start + index and
                frame.get("native_frame") == start + index and
                frame.get("video_frame") == index and
                type(time) in (float, int) and math.isfinite(time) and
                row.get("time_s") == time and frame.get("time_s") == time and
                (previous_time is None or abs(time - previous_time - .05) <= 1e-4),
                "Stop-variant original 20 Hz frame join differs")
        previous_time = time
        signal = raw.get("signal_readback", {})
        require(signal.get("red") == "red" and signal.get("arrow") == "green" and
                row.get("cross_phase_observed") == "cross_" + str(signal.get("cross")),
                "Stop-variant derived signal differs from original")
        blueprint = str(raw.get("blueprint_id", "")).lower()
        expected_actor = "moped" if "vespa" in blueprint else "motorcycle"
        require(blueprint.startswith("vehicle.") and
                any(token in blueprint for token in ("vespa", "harley", "kawasaki", "yamaha")) and
                row.get("actor_class_observed") == expected_actor,
                "Stop-variant derived rider differs from original")
        require(isinstance(lawful[index], dict) and
                row.get("pedestrians_in_crosswalk") == lawful[index].get("pedestrians_in_crosswalk") and
                row.get("lawful_traffic_conflict") == lawful[index].get("lawful_traffic_conflict"),
                "Stop-variant reviewed participants differ from saved source")
        phase = row.get("cross_phase_observed")
        require(phase in ("cross_green", "cross_yellow", "cross_red"),
                "Stop-variant observed cycle phase absent")
        if prior_phase is not None and phase != prior_phase:
            expected = {"cross_green": "cross_yellow", "cross_yellow": "cross_red",
                        "cross_red": "cross_green"}[prior_phase]
            require(phase == expected, "Stop-variant observed cycle skipped a phase")
            if prior_phase == "cross_red":
                observed_cycles += 1
        prior_phase = phase
        require(row.get("controller_cycle_count") == observed_cycles,
                "Stop-variant controller cycles differ from source")
        vertices = raw.get("body_vertices_m")
        require(isinstance(vertices, list) and len(vertices) == 8 and
                all(isinstance(vertex, list) and len(vertex) == 3 and
                    all(type(value) in (int, float) and math.isfinite(value)
                        for value in vertex) for vertex in vertices) and
                row.get("body_vertices_m") == vertices,
                "Stop-variant full body differs from original")
        front = max(vertex[1] for vertex in vertices)
        speed = raw.get("speed_mps")
        require(type(speed) in (float, int) and math.isfinite(speed) and
                row.get("speed_mps") == speed,
                "Stop-variant speed differs from original")
        if row.get("entered_intersection") is True:
            if entry is None:
                entry = index
            require(observed_cycles >= 2,
                    "Stop-variant entered before two observed cycles")
        elif entry is not None:
            raise ValueError("Stop-variant intersection entry reversed")
        if entry is None and speed <= .05 and front <= boundary + 1e-6:
            stopped.append(index)
    require(entry is not None and len(stopped) >= 10 and
            stopped[-1] < entry and any(index < entry - 1 for index in stopped),
            "Stop-variant measured pre-entry halt absent")
    measurement = analyze(attempt)
    observation = measurement["case_observation"]
    require(observation.get("entry_frame") == entry and
            observation.get("two_cycles_before_entry") is True and
            observation.get("yield_clear_at_entry") is True,
            "Stop-variant saved measurement differs from original")
    return {"format": "c111071-conditional-stop-source-audit-v1", "branch": branch,
            "frame_count": 600, "entry_frame": entry,
            "measured_halt_frames": len(stopped), "cycles_before_entry": observed_cycles,
            "road_sha256": sha(road_path), "review_sha256": sha(attempt / "source-review.json"),
            "original_source_sha256": source_hashes,
            "diagnostic_only": not require_original,
            "original_native_verified": require_original,
            "physical_acceptance_claimed": False, "legal_verdict_claimed": False}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", required=True, type=Path)
    parser.add_argument("--branch", required=True, choices=("no_reference", "sign_only"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = audit(args.attempt, args.branch)
    require(not args.output.exists(), "Retain previous stop-variant audit")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"passed": True, "branch": args.branch,
                      "audit_sha256": sha(args.output)}, sort_keys=True))


if __name__ == "__main__":
    main()
