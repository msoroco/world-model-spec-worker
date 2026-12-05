"""Independent source and full-video audit for an exact C111586 saved turn."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "native"))
from saved_turn import audit as audit_saved  # noqa: E402


CAMERAS = ("overview", "approach", "reference_corner", "driver_reference")
SOURCES = ("config.json", "candidate-selection.json", "capture/manifest.json",
           "native_raw_readback.jsonl", "map-import-survey.json", "trace.jsonl",
           "video_frames.jsonl", *(name + ".mkv" for name in CAMERAS))
CHECKS = ("native_source", "all_participants", "time_join", "full_video_decode",
          "actual_pixels", "physical_completion")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def decode_camera(path, expected_size):
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
               "-show_frames", "-show_entries",
               "stream=width,height,r_frame_rate,nb_read_frames:frame=best_effort_timestamp_time",
               "-of", "json", str(path)]
    run = subprocess.run(command, text=True, capture_output=True, timeout=180)
    require(run.returncode == 0, "Independent camera probe failed: " + path.name)
    data = json.loads(run.stdout)
    streams = data.get("streams", [])
    require(len(streams) == 1, "Independent camera stream absent: " + path.name)
    stream = streams[0]
    require((stream.get("width"), stream.get("height")) == expected_size
            and stream.get("r_frame_rate") == "20/1"
            and str(stream.get("nb_read_frames")) == "600"
            and len(data.get("frames", [])) == 600,
            "Independent camera profile or frame count differs: " + path.name)
    for index, frame in enumerate(data["frames"]):
        try:
            timestamp = float(frame["best_effort_timestamp_time"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("Independent camera timestamp absent: " + path.name) from error
        require(abs(timestamp - index / 20) <= .001,
                "Independent camera timestamp differs: " + path.name)
    pixels = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                             "-i", str(path), "-map", "0:v:0", "-an", "-f", "null", "-"],
                            capture_output=True, text=True, timeout=180)
    require(pixels.returncode == 0,
            "Independent full pixel decode failed: " + path.name)
    return {"sha256": sha(path), "frames": 600, "dimensions": list(expected_size),
            "timestamps_verified": True, "full_pixel_decode_verified": True}


def audit(case, candidate, attempt, processing, diagnostic=False, owner_release=None,
          physical_review=None):
    attempt, processing = Path(attempt).resolve(), Path(processing).resolve()
    manifest_path = ROOT / "execution-manifest.json"
    if not manifest_path.is_file():
        manifest_path = ROOT / "draft-offline-manifest.json"
    manifest = read(manifest_path)
    entries = [entry for entry in manifest["cases"] if entry["case_id"] == case]
    require(len(entries) == 1, "Unselected supplemental turn case")
    entry = entries[0]
    selected = entry if candidate == "primary" else next(
        (item for item in entry["candidates"] if item["id"] == candidate), None)
    require(selected is not None and sha(ROOT / selected["construction"]) ==
            selected["construction_sha256"], "Selected turn construction changed")
    selection = read(attempt / "candidate-selection.json")
    require((selection.get("case_id") == case and selection.get("candidate_id") == candidate
             and selection.get("construction_sha256") == selected["construction_sha256"]),
            "Exact turn candidate selection differs")
    receipt = read(processing)
    require((receipt.get("case_id") == case and receipt.get("candidate_id") == candidate
             and receipt.get("passed") is True and receipt.get("recorded_only") is True
             and receipt.get("originals_preserved") is True
             and receipt.get("missing_evidence") is False
             and receipt.get("timestamp_joins", {}).get("frames") == 600
             and receipt.get("timestamp_joins", {}).get("passed") is True
             and receipt.get("final_video_checks", {}).get("passed") is True
             and receipt.get("final_video_checks", {}).get("frames") == 600),
            "Recorded-only saved processing incomplete")
    hashes = {}
    for name in SOURCES:
        path = attempt / name
        require(path.is_file() and not path.is_symlink(), "Missing original source: " + name)
        hashes[name] = sha(path)
        require(receipt.get("original_source_hashes", {}).get(name) == hashes[name],
                "Saved original source changed: " + name)
    fresh = audit_saved(attempt)
    require(fresh["case_id"] == case and fresh["candidate_id"] == candidate,
            "Independent source case or candidate differs")
    result_path = Path(receipt["result"])
    require(result_path.is_file() and sha(result_path) == receipt["result_sha256"],
            "Saved result changed")
    result = read(result_path)
    observed = fresh["measured_turn"]["cycles_before_entry"]
    require((result.get("case_id") == case
             and result.get("measured_values", {}).get("complete_cycles_before_turn") == observed
             and result.get("target_checks", [{}])[0].get("measured") == observed
             and result.get("legal_verdict_claimed") is False),
            "Saved target measurement differs from independent sources")
    sizes = {"overview": (1920, 1080), "approach": (1280, 720),
             "reference_corner": (1280, 720), "driver_reference": (1280, 720)}
    video = {name: decode_camera(attempt / (name + ".mkv"), sizes[name])
             for name in CAMERAS}
    base = {"format": "c111586-independent-turn-audit-v1", "case_id": case,
            "candidate_id": candidate, "source_sha256": hashes,
            "processing_sha256": sha(processing), "saved_result_sha256": sha(result_path),
            "measured_cycles": observed, "video_decode": video,
            "diagnostic_only": diagnostic, "physical_acceptance_claimed": False,
            "legal_verdict_claimed": False}
    if diagnostic:
        require(read(attempt / "acquisition-provenance.json").get("diagnostic_fixture") is True,
                "Diagnostic fixture provenance absent")
        return {**base, "passed": True, "original_native_verified": False,
                "checks": {key: key in ("time_join", "full_video_decode") for key in CHECKS}}
    require(selection.get("manifest_sha256") == sha(manifest_path),
            "Original turn manifest binding differs")
    seal_path, exit_path = attempt / "capture-seal.json", attempt / "native-exit.json"
    require(seal_path.is_file() and exit_path.is_file(), "Original Native closure absent")
    seal, exit_record = read(seal_path), read(exit_path)
    require((seal.get("format") == "worker-sealed-capture"
             and seal.get("provenance_kind") == "native"
             and seal.get("diagnostic_fixture") is False
             and seal.get("frames") == 600
             and seal.get("restoration", {}).get("restored") is True
             and seal.get("encoder_exit_codes") == {name: 0 for name in CAMERAS}
             and exit_record.get("event") == "native_exit"
             and exit_record.get("capture_seal_sha256") == sha(seal_path)),
            "Original Native closure differs")
    require(all(seal.get("sources", {}).get(name) == digest for name, digest in hashes.items()),
            "Original Native seal source binding differs")
    require(owner_release is not None and Path(owner_release).is_file(),
            "Operator owner-release receipt absent")
    owner = read(owner_release)
    require(owner.get("event") == "owner_released" and owner.get("operator_attested") is True
            and owner.get("native_exit_sha256") == sha(exit_path),
            "Operator owner-release binding differs")
    require(physical_review is not None and Path(physical_review).is_file(),
            "Independent physical and pixel review required")
    review = read(physical_review)
    require((review.get("case_id") == case and review.get("candidate_id") == candidate
             and review.get("source_sha256") == hashes and review.get("passed") is True
             and all(review.get(key) is True for key in (
                 "governing_signal_pixels_verified", "detector_cause_verified",
                 "stop_and_cycle_history_verified", "other_device_survey_verified",
                 "pedestrian_and_traffic_yield_verified", "full_body_turn_verified"))),
            "Independent turn physical review incomplete")
    return {**base, "passed": True, "original_native_verified": True,
            "physical_review_sha256": sha(physical_review),
            "checks": {key: True for key in CHECKS}}


def main():
    parser = argparse.ArgumentParser()
    for name in ("case", "candidate", "attempt", "processing", "output"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--diagnostic", action="store_true")
    parser.add_argument("--owner-release")
    parser.add_argument("--physical-review")
    args = parser.parse_args()
    value = audit(args.case, args.candidate, args.attempt, args.processing,
                  args.diagnostic, args.owner_release, args.physical_review)
    output = Path(args.output)
    if output.exists():
        raise ValueError("Retain previous independent turn audit")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"case_id": args.case, "candidate_id": args.candidate,
                      "diagnostic_only": args.diagnostic, "passed": value["passed"]},
                     sort_keys=True))


if __name__ == "__main__":
    main()
