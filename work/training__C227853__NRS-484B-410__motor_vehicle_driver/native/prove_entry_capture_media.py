"""CPU media proof with four tiny 600-frame FFV1 diagnostic streams."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from entry_capture_audit import digest
from entry_capture_media_audit import audit
from entry_construction import construction
from entry_native_core import _body
from prove_entry_capture_audit import put, put_rows
from prove_entry_native_core import Actor


VIEWS = ("overview", "approach", "reference_corner", "driver_reference")
SMALL = {view: (16, 16) for view in VIEWS}


def encode(path, *, frames=600, rate=20):
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
               "-y", "-f", "lavfi", "-i", f"color=c=black:s=16x16:r={rate}",
               "-frames:v", str(frames), "-c:v", "ffv1", str(path)]
    subprocess.run(command, check=True, capture_output=True, timeout=120)


def fails(root, review):
    try:
        audit(root, review, dimensions=SMALL)
    except ValueError:
        return True
    return False


def prove():
    with tempfile.TemporaryDirectory(prefix="entry-media-software-",
                                     dir=Path(os.environ["TMPDIR"]).resolve()) as name:
        root = Path(name)
        config = construction("ample_observed_gap", "primary")
        put(root / "config.json", config)
        put(root / "construction.json", config)
        (root / "runner.py").write_text("# synthetic runner identity\n")
        put(root / "acquisition-provenance.json", {
            "provenance_kind": "native", "diagnostic_fixture": False,
            "case_id": config["case_id"]})
        (root / "road.xodr").write_text("synthetic map for media unit test\n")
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
        actor_rows, camera_rows, frame_rows, trace_rows = [], [], [], []
        for index in range(600):
            native, time = 101 + index, index / 20
            actor = {"video_frame": index, "native_frame": native,
                     "time_s": time, "actors": actors,
                     "all_vehicle_bodies": {str(item["actor_id"]): item
                                            for item in actors.values()}}
            actor_rows.append(actor)
            camera_rows.append({"video_frame": index, "native_frame": native,
                                "time_s": time,
                                "camera_native_frames": dict.fromkeys(VIEWS, native)})
            frame_rows.append({"video_frame": index, "native_frame": native,
                               "carla_frame": native, "time_s": time})
            trace_rows.append({"frame": native, "time_s": time,
                               "nrs_484b_410_entry": actor})
        for filename, values in (
            ("private-entry-actors.jsonl", actor_rows),
            ("entry-camera-frames.jsonl", camera_rows),
            ("video_frames.jsonl", frame_rows),
            ("trace.jsonl", trace_rows),
        ):
            put_rows(root / filename, values)
        for view in VIEWS:
            encode(root / (view + ".mkv"))
        hashes = {path.name: digest(path) for path in root.iterdir()}
        seal = {"format": "worker-sealed-capture", "provenance_kind": "native",
                "diagnostic_fixture": False, "frames": 600,
                "events": ["capture_finished", "encoders_closed",
                           "restoration_verified"],
                "restoration": {"restored": True},
                "encoder_exit_codes": {view: 0 for view in VIEWS},
                "native_revision": {
                    "construction_sha256": hashes["construction.json"],
                    "runner_sha256": hashes["runner.py"]},
                "sources": hashes}
        put(root / "capture-seal.json", seal)
        review = {"case_id": config["case_id"], "candidate_id": "primary",
                  "capture_seal_sha256": digest(root / "capture-seal.json"),
                  "source_sha256": {name: hashes[name] for name in (
                      "private-entry-actors.jsonl", "entry-camera-frames.jsonl",
                      *(view + ".mkv" for view in VIEWS))}}
        review_path = root / "source-review.json"
        put(review_path, review)
        positive = audit(root, review_path, dimensions=SMALL)
        assert all(item["full_decode"] and item["frames"] == 600
                   for item in positive["cameras"].values())
        wrong = dict(review, source_sha256=dict(review["source_sha256"]))
        wrong["source_sha256"]["overview.mkv"] = "0" * 64
        put(review_path, wrong)
        stale_video_rejected = fails(root, review_path)
        put(review_path, review)
        wrong_candidate = dict(review, candidate_id="fallback1")
        put(review_path, wrong_candidate)
        wrong_candidate_rejected = fails(root, review_path)
        put(review_path, review)
        encode(root / "overview.mkv", frames=599)
        seal["sources"]["overview.mkv"] = digest(root / "overview.mkv")
        put(root / "capture-seal.json", seal)
        review["capture_seal_sha256"] = digest(root / "capture-seal.json")
        review["source_sha256"]["overview.mkv"] = seal["sources"]["overview.mkv"]
        put(review_path, review)
        short_video_rejected = fails(root, review_path)
        assert stale_video_rejected and wrong_candidate_rejected and short_video_rejected
        return {"synthetic_software_proof_only": True,
                "four_full_decodes": 4, "frame_timestamps_per_view": 600,
                "damaged_media_rejections": 3, "physical_entry_claimed": False,
                "legal_safety_claimed": False}


if __name__ == "__main__":
    print(json.dumps(prove(), sort_keys=True))
