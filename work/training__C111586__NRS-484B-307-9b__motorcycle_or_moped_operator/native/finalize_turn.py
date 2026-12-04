"""Saved-only C111586 turn finalizer; no physical or legal verdict."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from saved_turn import audit, rows, sha


CHANNELS = ("ego_body_pose", "signal_phase_readback", "detector_request",
            "participant_body_pose", "frame_join")


def measure_turn_cycles(saved_audit):
    """Return the exact count measured from saved body and signal rows."""
    return saved_audit["measured_turn"]["cycles_before_entry"]


def _native_closure(attempt):
    seal_path = attempt / "capture-seal.json"
    exit_path = attempt / "native-exit.json"
    if not seal_path.is_file() or not exit_path.is_file():
        raise ValueError("Sealed Native capture and process-exit receipts absent")
    seal = json.loads(seal_path.read_text())
    exit_record = json.loads(exit_path.read_text())
    if (seal.get("format") != "worker-sealed-capture"
            or seal.get("provenance_kind") != "native"
            or seal.get("diagnostic_fixture") is not False
            or seal.get("frames") != 600
            or seal.get("restoration", {}).get("restored") is not True
            or seal.get("events") != ["capture_finished", "encoders_closed",
                                      "restoration_verified"]
            or set(seal.get("encoder_exit_codes", {})) != {
                "overview", "approach", "reference_corner", "driver_reference"}
            or any(code != 0 for code in seal["encoder_exit_codes"].values())):
        raise ValueError("Native capture closure does not prove four streams and restoration")
    revision = seal.get("native_revision", {})
    if not (attempt / "construction.json").is_file() or not (attempt / "runner.py").is_file():
        raise ValueError("Original Native construction or runner absent")
    if (revision.get("construction_sha256") != sha(attempt / "construction.json")
            or revision.get("runner_sha256") != sha(attempt / "runner.py")
            or exit_record.get("event") != "native_exit"
            or exit_record.get("native_revision") != revision
            or exit_record.get("capture_seal_sha256") != sha(seal_path)):
        raise ValueError("Native construction or process-exit binding differs")
    required = {"config.json", "native_raw_readback.jsonl", "video_frames.jsonl",
                "trace.jsonl", "map-import-survey.json", "capture/manifest.json"} | {
                    name + ".mkv" for name in
                    ("overview", "approach", "reference_corner", "driver_reference")}
    sources = seal.get("sources", {})
    if not required <= set(sources):
        raise ValueError("Native seal omits a required original source")
    for name, digest in sources.items():
        source = attempt / name
        if not source.is_file() or source.is_symlink() or sha(source) != digest:
            raise ValueError("Sealed original source changed: " + name)
    return {"kind": "sealed_native", "capture_seal_sha256": sha(seal_path),
            "native_exit_sha256": sha(exit_path)}


def provenance(attempt):
    declaration = attempt / "acquisition-provenance.json"
    if declaration.is_file():
        value = json.loads(declaration.read_text())
        if value.get("diagnostic_fixture") is True:
            if (attempt / "capture-seal.json").exists():
                raise ValueError("Diagnostic fixture cannot claim a Native seal")
            return {"kind": "diagnostic_fixture", "declaration_sha256": sha(declaration)}
    return _native_closure(attempt)


def _channels(attempt, source_rows, frame_rows, source_hashes):
    output = attempt / "channels"
    if output.exists():
        raise ValueError("Derived channels already exist; retain prior finalization")
    output.mkdir()
    extract = {
        "ego_body_pose": lambda row, frame: {
            "actor_id": row["actor_id"], "body_vertices_m": row["body_vertices_m"],
            "road_id": row["road_id"], "lane_id": row["lane_id"],
            "speed_mps": row["speed_mps"], "heading_rad": row["heading_rad"]},
        "signal_phase_readback": lambda row, frame: {
            "states": row["signal_states"], "cross_phase": row["cross_phase"],
            "ego_face": row["ego_face"]},
        "detector_request": lambda row, frame: row["detector_readback"],
        "participant_body_pose": lambda row, frame: {
            "actor_ids": row["participant_actor_ids"],
            "conflict_body_occupied": row["conflict_body_occupied"]},
        "frame_join": lambda row, frame: {
            "video_frame": frame["video_frame"],
            "native_frame": frame["native_frame"],
            "camera_native_frames": frame["camera_native_frames"]},
    }
    for name, transform in extract.items():
        path = output / (name + ".jsonl")
        with path.open("x") as stream:
            for row, frame in zip(source_rows, frame_rows):
                stream.write(json.dumps({"native_frame": frame["native_frame"],
                    "time_s": frame["time_s"], "value": transform(row, frame),
                    "source_sha256": source_hashes}, allow_nan=False) + "\n")
    return {name: sha(output / (name + ".jsonl")) for name in CHANNELS}


def finalize(attempt, output, probe=None):
    attempt, output = Path(attempt).resolve(), Path(output).resolve()
    if output.exists() or (attempt / "result.json").exists():
        raise ValueError("Retain prior finalization; use a fresh attempt")
    source = audit(attempt) if probe is None else audit(attempt, probe)
    origin = provenance(attempt)
    trace = attempt / "trace.jsonl"
    if not trace.is_file() or len(trace.read_text().splitlines()) != 600:
        raise ValueError("Original 600-frame capture trace absent")
    config = json.loads((attempt / "config.json").read_text())
    measured = source["measured_turn"]
    samples = rows(attempt / "native_raw_readback.jsonl")
    frames = rows(attempt / "video_frames.jsonl")
    source_hashes = {"config.json": sha(attempt / "config.json"),
                     "native_raw_readback.jsonl": source["readback_sha256"],
                     "video_frames.jsonl": source["frame_map_sha256"],
                     "map-import-survey.json": source["survey_sha256"],
                     "trace.jsonl": sha(trace)}
    channel_hashes = _channels(attempt, samples, frames, source_hashes)
    if any(sha(attempt / name) != digest for name, digest in source_hashes.items()):
        raise ValueError("Finalizer changed original saved source")
    target = config["target_cycles"]
    observed = measure_turn_cycles(source)
    description = config["recording_description"]
    result = {"case_id": config["case_id"],
        "measured_values": {"complete_cycles_before_turn": observed,
                            "turn_exit_reached": measured["turn_exit_reached"]},
        "target_checks": [{"target": "complete cross-signal cycles before right turn",
            "requested": target, "measured": observed,
            "method": "original full-body halt and signal phase transitions before connector entry",
            "tolerance": 0, "matched": observed == target,
            "physical_cause_confirmed": False,
            "cause_evidence": sorted(source_hashes)}],
        "setup_confirmed": False, "behavior_attempted": True,
        "maneuver_completed": False,
        "termination_reason": "Saved source measurement completed; physical review pending",
        "physical_failure_flags": ["detector_physical_causation_unverified",
                                   "rendered_signal_face_review_pending"],
        "trace_reference": "trace.jsonl",
        "video_references": [item["path"] for item in source["videos"].values()],
        "video_frame_map_reference": "video_frames.jsonl",
        "recording_description": description,
        "recording_evidence": [{"name": name, "unit": "structured",
                                "reference": "channels/" + name + ".jsonl"}
                               for name in CHANNELS],
        "realized_observables": {"complete_cycles_before_turn": {
            "value": observed, "unit": "complete observed device cycles",
            "statistic": "count", "method": "source-bound phase transitions after full halt",
            "time_window": "halt to connector entry",
            "reference": "native_raw_readback.jsonl"}},
        "provenance_kind": origin["kind"],
        "physical_acceptance_claimed": False, "legal_verdict_claimed": False}
    report = {"format": "c111586-saved-turn-finalizer-v1",
              "case_id": config["case_id"], "candidate_id": config["candidate_id"],
              "provenance": origin, "saved_audit": source,
              "measurements": {"complete_cycles_before_turn": {
                  "value": observed, "unit": "complete observed device cycles",
                  "statistic": "count", "method": "measure_turn_cycles",
                  "time_window": "halt to connector entry",
                  "reference": "native_raw_readback.jsonl",
                  "sources": {name: source_hashes[name] for name in
                      ("native_raw_readback.jsonl", "map-import-survey.json")}},
                  "turn_exit_reached": {"value": measured["turn_exit_reached"],
                      "unit": "boolean", "statistic": "last sourced route stage",
                      "method": "body and lane waypoint exit check",
                      "reference": "native_raw_readback.jsonl"}},
              "derived_channels": channel_hashes, "source_sha256": source_hashes,
              "physical_acceptance_claimed": False, "legal_verdict_claimed": False}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    (attempt / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = finalize(args.attempt, args.output)
    print(json.dumps({"case_id": receipt["case_id"],
                      "analysis_sha256": sha(args.output)}, sort_keys=True))
