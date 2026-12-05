"""Synthetic software proof of sealed-source joins; no Native claim."""
import json
import os
from pathlib import Path
import tempfile

from entry_capture_audit import audit, digest
from entry_construction import construction
from entry_native_core import _body
from prove_entry_native_core import Actor


def put(path, value):
    path.write_text(json.dumps(value, sort_keys=True, allow_nan=False) + "\n")


def put_rows(path, rows):
    path.write_text("".join(json.dumps(row, sort_keys=True, allow_nan=False) + "\n"
                            for row in rows))


def fails(path):
    try:
        audit(path)
    except (ValueError, FileNotFoundError):
        return True
    return False


def prove():
    with tempfile.TemporaryDirectory(prefix="entry-seal-software-",
                                     dir=Path(os.environ["TMPDIR"]).resolve()) as name:
        root = Path(name)
        config = construction("ample_observed_gap", "primary")
        put(root / "config.json", config)
        put(root / "construction.json", config)
        (root / "runner.py").write_text("# synthetic runner identity\n")
        put(root / "acquisition-provenance.json", {
            "provenance_kind": "native", "diagnostic_fixture": False,
            "case_id": config["case_id"]})
        (root / "road.xodr").write_text("synthetic map for audit unit test\n")
        put(root / "authored-context.json", {
            "case_id": config["case_id"], "candidate_id": "primary",
            "cell_id": "C177626", "law_id": "NRS-484B-410",
            "map_source_sha256": digest(root / "road.xodr"),
            "private_way_status_verified": False,
            "public_highway_status_verified": False,
            "legal_boundary_verified": False,
            "legal_safety_conclusion": None})
        actors = {label: _body(Actor(identity, x, y))
                  for label, identity, x, y in (
                      ("ego", 1, -100, -30),
                      ("approach_1", 2, -5, -1.75),
                      ("approach_2", 3, -120, -1.75))}
        source_rows, camera_rows, frame_rows, trace_rows = [], [], [], []
        for index in range(600):
            native, time = index + 101, index / 20
            actor = {"video_frame": index, "native_frame": native,
                     "time_s": time, "actors": actors,
                     "all_vehicle_bodies": {str(item["actor_id"]): item
                                            for item in actors.values()}}
            source_rows.append(actor)
            camera_rows.append({
                "video_frame": index, "native_frame": native, "time_s": time,
                "camera_native_frames": dict.fromkeys((
                    "overview", "approach", "reference_corner",
                    "driver_reference"), native)})
            frame_rows.append({"video_frame": index, "native_frame": native,
                               "carla_frame": native, "time_s": time})
            trace_rows.append({"frame": native, "time_s": time,
                               "nrs_484b_410_entry": actor})
        for filename, values in (
            ("private-entry-actors.jsonl", source_rows),
            ("entry-camera-frames.jsonl", camera_rows),
            ("video_frames.jsonl", frame_rows),
            ("trace.jsonl", trace_rows),
        ):
            put_rows(root / filename, values)
        for view in ("overview", "approach", "reference_corner",
                     "driver_reference"):
            (root / (view + ".mkv")).write_bytes(b"synthetic media placeholder\n")
        source_hashes = {path.name: digest(path) for path in root.iterdir()}
        seal = {"format": "worker-sealed-capture", "provenance_kind": "native",
                "diagnostic_fixture": False, "frames": 600,
                "events": ["capture_finished", "encoders_closed",
                           "restoration_verified"],
                "restoration": {"restored": True},
                "encoder_exit_codes": {view: 0 for view in (
                    "overview", "approach", "reference_corner",
                    "driver_reference")},
                "native_revision": {
                    "construction_sha256": source_hashes["construction.json"],
                    "runner_sha256": source_hashes["runner.py"]},
                "sources": source_hashes}
        put(root / "capture-seal.json", seal)
        result = audit(root)
        assert result["frames"] == 600 and result["actor_ids"] == [1, 2, 3]
        assert result["media_decoded"] is False
        original = (root / "entry-camera-frames.jsonl").read_bytes()
        (root / "entry-camera-frames.jsonl").write_bytes(original + b"{}\n")
        changed_camera_rejected = fails(root)
        (root / "entry-camera-frames.jsonl").write_bytes(original)
        camera_rows[42]["camera_native_frames"]["overview"] += 1
        put_rows(root / "entry-camera-frames.jsonl", camera_rows)
        seal["sources"]["entry-camera-frames.jsonl"] = digest(
            root / "entry-camera-frames.jsonl")
        put(root / "capture-seal.json", seal)
        bad_camera_join_rejected = fails(root)
        (root / "entry-camera-frames.jsonl").write_bytes(original)
        seal["sources"]["entry-camera-frames.jsonl"] = digest(
            root / "entry-camera-frames.jsonl")
        put(root / "capture-seal.json", seal)
        original = (root / "trace.jsonl").read_bytes()
        (root / "trace.jsonl").write_bytes(original[:-2])
        short_trace_rejected = fails(root)
        (root / "trace.jsonl").write_bytes(original)
        seal["encoder_exit_codes"]["overview"] = 1
        put(root / "capture-seal.json", seal)
        bad_encoder_rejected = fails(root)
        assert (changed_camera_rejected and bad_camera_join_rejected and
                short_trace_rejected and bad_encoder_rejected)
        return {"synthetic_software_proof_only": True,
                "positive_frame_joins": 600, "damaged_sources_rejected": 4,
                "media_decoded": False, "physical_entry_claimed": False,
                "legal_safety_claimed": False}


if __name__ == "__main__":
    print(json.dumps(prove(), sort_keys=True))
