"""Independent saved-source and media audit for an unselected opposite turn.

Default mode requires original Native acquisition. Diagnostic mode is only for
synthetic CPU fixtures and never claims physical or legal acceptance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess

from conditional_turn_saved import CAMERAS, SOURCES, measure_attempt


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(value, message: str) -> None:
    if not value:
        raise ValueError(message)


def video_info(path: Path) -> dict:
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-count_frames", "-show_frames", "-show_entries",
               "stream=width,height,r_frame_rate,nb_read_frames:format=duration:frame=best_effort_timestamp_time",
               "-of", "json", str(path)]
    run = subprocess.run(command, text=True, capture_output=True, check=False)
    require(run.returncode == 0, "Conditional turn camera full decode probe failed: " + path.name)
    metadata = json.loads(run.stdout)
    streams = metadata.get("streams", [])
    require(len(streams) == 1, "Conditional turn camera video stream absent: " + path.name)
    stream = streams[0]
    rate = str(stream.get("r_frame_rate", ""))
    try:
        numerator, denominator = [int(part) for part in rate.split("/")]
        fps = numerator / denominator
        frames = int(stream["nb_read_frames"])
        width, height = int(stream["width"]), int(stream["height"])
    except (ValueError, KeyError, ZeroDivisionError) as error:
        raise ValueError("Conditional turn camera frame metadata absent: " + path.name) from error
    require(frames == 600 and abs(fps - 20) < 1e-6 and
            width > 0 and height > 0,
            "Conditional turn camera frame count, rate or dimensions differ: " + path.name)
    duration = float(metadata.get("format", {}).get("duration", math.nan))
    require(math.isfinite(duration) and abs(duration - 30) < .06,
            "Conditional turn camera duration differs: " + path.name)
    decoded = metadata.get("frames", [])
    require(len(decoded) == frames, "Conditional turn camera timestamps absent: " + path.name)
    for index, frame in enumerate(decoded):
        try:
            timestamp = float(frame["best_effort_timestamp_time"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("Conditional turn camera timestamp absent: " + path.name) from error
        require(math.isfinite(timestamp) and abs(timestamp - index / 20) <= .001,
                "Conditional turn camera 20 Hz frame timestamps differ: " + path.name)
    return {"sha256": sha(path), "frames": frames, "fps": fps,
            "width": width, "height": height, "duration_s": duration,
            "frame_timestamps_verified": True}


def audit(attempt: Path, saved_receipt: Path, diagnostic: bool = False) -> dict:
    attempt = Path(attempt)
    saved_receipt = Path(saved_receipt)
    require(saved_receipt.is_file(), "Conditional turn saved receipt absent")
    receipt = json.loads(saved_receipt.read_text())
    fresh = measure_attempt(attempt, diagnostic=diagnostic)
    require(receipt == fresh, "Conditional turn saved receipt differs from original sources")
    expected = {name: sha(attempt / name) for name in SOURCES}
    require(receipt.get("original_source_sha256") == expected and
            receipt.get("source_review_sha256") == sha(attempt / "source-review.json"),
            "Conditional turn receipt source binding differs")
    if not diagnostic:
        require(receipt.get("source_kind") == "original_native" and
                receipt.get("diagnostic_only") is False,
                "Conditional turn original Native receipt required")
    videos = {name: video_info(attempt / (name + ".mkv")) for name in CAMERAS}
    return {"format": "c111071-conditional-turn-delivery-audit-v1",
            "selected": False, "diagnostic_only": diagnostic,
            "source_kind": receipt["source_kind"],
            "saved_receipt_sha256": sha(saved_receipt),
            "source_review_sha256": receipt["source_review_sha256"],
            "camera_decode": videos,
            "measured_entry_frame": receipt["cycle_measurement"]["entry_frame"],
            "turn_motion_samples": receipt["turn_motion"]["sample_count"],
            "camera_pixels_reviewed": False,
            "actor_eligible_binding_verified": False,
            "physical_completion_claimed": False,
            "legal_verdict_claimed": False}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--saved-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--diagnostic", action="store_true")
    args = parser.parse_args()
    result = audit(args.attempt, args.saved_receipt, args.diagnostic)
    if args.output.exists():
        raise ValueError("Retain previous conditional turn delivery audit")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"selected": False, "decoded_cameras": len(result["camera_decode"]),
                      "diagnostic_only": args.diagnostic}))


if __name__ == "__main__":
    main()
