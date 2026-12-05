"""Finalize saved C177626 entry evidence without a legal safety verdict."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from entry_saved_measure import measure


CHANNELS = ("ego_initial_status", "highway_boundary", "approaching_traffic",
            "pre_movement_review", "ego_entry_trajectory", "four_camera_join")
SOURCES = ("private-entry-actors.jsonl", "entry-camera-frames.jsonl",
           "private-entry-review.json", "entry-boundary-manifest.json",
           "private-origin-source.txt", "public-highway-source.txt",
           "boundary.json", "pre-movement-review.json")
CAMERAS = ("overview", "approach", "reference_corner", "driver_reference")


def required(root: Path, name: str) -> Path:
    path = root / name
    if not path.is_file():
        raise ValueError("Missing required source: " + name)
    return path


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def facts(root: Path) -> dict:
    for name in SOURCES:
        required(root, name)
    marker = json.loads(required(root, "acquisition-provenance.json").read_text())
    original = marker.get("provenance_kind") == "native" and marker.get("diagnostic_fixture") is False
    output = root / "saved-entry-facts.json"
    if output.exists():
        raise ValueError("Retain previous saved entry facts; use a fresh attempt")
    return measure(root / "private-entry-actors.jsonl",
                   root / "entry-camera-frames.jsonl",
                   root / "private-entry-review.json",
                   root / "entry-boundary-manifest.json", output,
                   original_attempt=root if original else None)


def entry_boundary_event(root: Path, value: dict) -> dict:
    return {"first_movement_frame": value["first_movement_frame"],
            "first_contact_frame": value["first_contact_frame"],
            "first_highway_frame": value["first_highway_frame"],
            "source_case_id": value["source_case_id"],
            "actor_source_sha256": value["actor_source_sha256"]}


def pre_movement_safety_review(root: Path, value: dict) -> dict:
    return {"review_conclusion": value["review_conclusion"],
            "review_completed_native_frame": value["review_completed_native_frame"],
            "first_movement_frame": value["first_movement_frame"],
            "review_source_sha256": value["cited_sources"]["pre_movement_review"]["sha256"],
            "legal_safety_decision_claimed": False}


def highway_context(root: Path, value: dict) -> dict:
    boundary = json.loads(required(root, "boundary.json").read_text())
    marker = json.loads(required(root, "acquisition-provenance.json").read_text())
    return {"cited_state": boundary["state"],
            "cited_boundary_kind": boundary["boundary_kind"],
            "boundary_source_sha256": value["boundary_source_sha256"],
            "public_highway_source_sha256": value["cited_sources"]["public_highway"]["sha256"],
            "independent_authority_verified": False,
            "diagnostic_fixture": marker.get("diagnostic_fixture") is True}


def parking_exception_context(root: Path, value: dict) -> dict:
    return {"branch": "enter upon a highway from outside its boundary",
            "initial_status_source_sha256": value["cited_sources"]["private_origin"]["sha256"],
            "initial_position_outside_boundary": True,
            "parking_exception_applies_to_this_entry_branch": False,
            "legal_verdict_claimed": False}


def report(root: Path, value: dict) -> dict:
    config = json.loads(required(root, "config.json").read_text())
    methods = {
        "entry_boundary_event": entry_boundary_event,
        "pre_movement_safety_review": pre_movement_safety_review,
        "highway_context": highway_context,
        "parking_exception_context": parking_exception_context,
    }
    sources = {name: digest(root / name) for name in SOURCES}
    measurements = {name: {"method": name, "value": method(root, value),
                           "sources": sources}
                    for name, method in methods.items()}
    return {"format": "worker-analysis-report-v1", "case_id": config["case_id"],
            "measurements": measurements,
            "scope": "Saved private-way-to-highway entry and source-bound pre-movement review; legal judgment unassessed"}


def finalize(root: Path, output: Path) -> None:
    from worker_exchange.native_output import physical_result, provenance_record, write_result
    root, output = Path(root), Path(output)
    if output.exists() or (root / "result.json").exists():
        raise ValueError("Use a fresh finalization stage")
    config = json.loads(required(root, "config.json").read_text())
    value = facts(root)
    if value["source_case_id"] != config["case_id"]:
        raise ValueError("Saved entry facts bind another selected case")
    if {item["name"] for item in config["recording_description"]["channels"]} != set(CHANNELS):
        raise ValueError("Declared entry channels differ")
    report_data = report(root, value)
    channel_dir = root / "channels"
    channel_dir.mkdir(exist_ok=True)
    for name in CHANNELS:
        with (channel_dir / (name + ".jsonl")).open("x") as stream:
            for index in range(600):
                stream.write(json.dumps({"time_s": index / 20,
                    "value": {"saved_entry_facts_sha256": digest(root / "saved-entry-facts.json"),
                              "source_review_conclusion": value["review_conclusion"],
                              "legal_outcome": "unassessed"}}) + "\n")
    target = {"target": "source-bound private-way-to-highway entry event",
              "requested": True, "measured": value["passed"],
              "method": "saved actor body, 600-frame camera and cited boundary join",
              "tolerance": 0, "matched": value["passed"] is True,
              "physical_cause_confirmed": False, "cause_evidence": list(SOURCES)}
    evidence = [{"name": name, "unit": "source", "reference": name} for name in SOURCES]
    evidence.extend({"name": row["name"], "unit": row["unit"],
                     "reference": row["source"]}
                    for row in config["recording_description"]["channels"])
    result = {"case_id": config["case_id"], "measured_values": value,
              "target_checks": [target], "setup_confirmed": False,
              "behavior_attempted": False, "maneuver_completed": False,
              "termination_reason": "Awaiting original physical and independent safety review",
              "physical_failure_flags": [], "trace_reference": "trace.jsonl",
              "video_references": [name + ".mkv" for name in CAMERAS],
              "video_frame_map_reference": "video_frames.jsonl",
              "recording_description": config["recording_description"],
              "recording_evidence": evidence, "realized_observables": {},
              **provenance_record(root), "accepted": False,
              "legal_verdict_claimed": False}
    physical_result(root, result)
    output.write_text(json.dumps(report_data, indent=2, allow_nan=False) + "\n")
    write_result(root, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    finalize(args.attempt, args.output)
