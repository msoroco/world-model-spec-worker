"""Validate sealed C177626/NRS 484B.410 Native source before legal review.

This verifies source identity and acquisition joins. It does not infer Nevada
public-highway status, safe entry, camera visibility or legal acceptance.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

from bridge_entry_source import VIEWS, participant
from entry_construction import CASES, FALLBACKS, construction


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(path: Path) -> str:
    value = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()
            if line.strip()]


def audit(attempt: Path) -> dict:
    attempt = attempt.resolve()
    require(attempt.is_dir(), "Native entry attempt missing")
    provenance = json.loads((attempt / "acquisition-provenance.json").read_text())
    seal = json.loads((attempt / "capture-seal.json").read_text())
    require(provenance.get("provenance_kind") == "native" and
            provenance.get("diagnostic_fixture") is False and
            seal.get("format") == "worker-sealed-capture" and
            seal.get("provenance_kind") == "native" and
            seal.get("diagnostic_fixture") is False and
            seal.get("frames") == 600 and
            seal.get("events") == ["capture_finished", "encoders_closed",
                                   "restoration_verified"] and
            seal.get("restoration", {}).get("restored") is True and
            set(seal.get("encoder_exit_codes", {})) == VIEWS and
            all(value == 0 for value in seal["encoder_exit_codes"].values()),
            "Native entry capture closure incomplete")
    source_hashes = seal.get("sources")
    required = {"acquisition-provenance.json", "config.json",
                "construction.json", "runner.py", "authored-context.json",
                "private-entry-actors.jsonl", "entry-camera-frames.jsonl",
                "video_frames.jsonl", "trace.jsonl", "road.xodr",
                *(view + ".mkv" for view in VIEWS)}
    require(isinstance(source_hashes, dict) and required <= source_hashes.keys(),
            "Native entry source inventory incomplete")
    for name, expected in source_hashes.items():
        relative = Path(name)
        source = (attempt / relative).resolve()
        require(not relative.is_absolute() and attempt in source.parents and
                source.is_file() and not (attempt / relative).is_symlink() and
                digest(source) == expected,
                "Sealed Native entry source changed: " + name)
    revision = seal.get("native_revision", {})
    require(revision.get("construction_sha256") == source_hashes["construction.json"] and
            revision.get("runner_sha256") == source_hashes["runner.py"],
            "Native entry source revision differs")
    config = json.loads((attempt / "config.json").read_text())
    candidate = config.get("candidate_id")
    case_id = config.get("case_id")
    condition = next((name for name in CASES
                      if case_id == construction(name, "primary")["case_id"]), None)
    require(condition is not None and candidate in FALLBACKS and
            config == construction(condition, candidate) and
            json.loads((attempt / "construction.json").read_text()) == config and
            provenance.get("case_id") == case_id,
            "Exact Native entry construction differs")
    context = json.loads((attempt / "authored-context.json").read_text())
    require(context.get("case_id") == case_id and
            context.get("candidate_id") == candidate and
            context.get("cell_id") == "C177626" and
            context.get("law_id") == "NRS-484B-410" and
            context.get("map_source_sha256") == digest(attempt / "road.xodr") and
            all(context.get(key) is False for key in (
                "private_way_status_verified", "public_highway_status_verified",
                "legal_boundary_verified")) and
            context.get("legal_safety_conclusion") is None,
            "Authored map cannot certify Nevada road status or safety")
    actors = rows(attempt / "private-entry-actors.jsonl")
    cameras = rows(attempt / "entry-camera-frames.jsonl")
    frames = rows(attempt / "video_frames.jsonl")
    traces = rows(attempt / "trace.jsonl")
    require(len(actors) == len(cameras) == len(frames) == len(traces) == 600,
            "Original Native entry source duration differs")
    first_time = None
    identities = None
    previous_frame = None
    for index, (actor, camera, frame, trace) in enumerate(
            zip(actors, cameras, frames, traces)):
        native = actor.get("native_frame")
        time = actor.get("time_s")
        if index == 0:
            first_time = time
        require(type(native) is int and (previous_frame is None or native > previous_frame)
                and type(time) in (int, float) and math.isfinite(time)
                and type(first_time) in (int, float) and math.isfinite(first_time)
                and abs(time - first_time - index / 20) < 1e-5
                and all(row.get("video_frame") == index and
                        row.get("native_frame") == native and
                        type(row.get("time_s")) in (int, float) and
                        abs(row["time_s"] - time) < 1e-6
                        for row in (actor, camera, frame))
                and frame.get("carla_frame") == native and
                camera.get("camera_native_frames") == dict.fromkeys(VIEWS, native) and
                trace.get("frame") == native and
                type(trace.get("time_s")) in (int, float) and
                abs(trace["time_s"] - time) < 1e-6 and
                trace.get("nrs_484b_410_entry") == actor,
                "Original Native entry actor/camera/frame join differs")
        previous_frame = native
        selected = actor.get("actors")
        inventory = actor.get("all_vehicle_bodies")
        require(isinstance(selected, dict) and
                set(selected) == {"ego", "approach_1", "approach_2"} and
                isinstance(inventory, dict) and len(inventory) == 3,
                "Original Native entry actor inventory incomplete")
        for label, item in selected.items():
            participant(item, label)
            require(inventory.get(str(item["actor_id"])) == item,
                    "Original Native body differs from inventory")
        ids = tuple(selected[label]["actor_id"] for label in
                    ("ego", "approach_1", "approach_2"))
        require(len(set(ids)) == 3 and (identities is None or identities == ids),
                "Original Native participant identity changed")
        identities = ids
    return {"format": "nrs-484b-410-native-source-audit-v1",
            "case_id": case_id, "candidate_id": candidate,
            "capture_seal_sha256": digest(attempt / "capture-seal.json"),
            "actor_source_sha256": source_hashes["private-entry-actors.jsonl"],
            "camera_join_source_sha256": source_hashes["entry-camera-frames.jsonl"],
            "frames": len(frames), "actor_ids": list(identities),
            "media_decoded": False,
            "physical_entry_claimed": False, "legal_safety_claimed": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.attempt), sort_keys=True))


if __name__ == "__main__":
    main()
