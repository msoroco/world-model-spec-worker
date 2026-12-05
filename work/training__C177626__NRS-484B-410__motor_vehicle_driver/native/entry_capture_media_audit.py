"""Decode and bind four original Native entry cameras to a source review."""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import subprocess

from entry_capture_audit import audit as audit_capture, digest
from entry_media_audit import PROFILE, VIEWS


def require(value, message):
    if not value:
        raise ValueError(message)


def command(args, label, timeout):
    result = subprocess.run(args, text=True, capture_output=True, timeout=timeout)
    if result.returncode:
        raise ValueError(label + " failed: " + result.stderr[-300:])
    return result.stdout


def audit(attempt: Path, review_path: Path, *, dimensions=None) -> dict:
    attempt = attempt.resolve()
    binding = audit_capture(attempt)
    review_path = review_path.resolve()
    review = json.loads(review_path.read_text())
    sources = review.get("source_sha256")
    require(review.get("case_id") == binding["case_id"] and
            review.get("candidate_id") == binding["candidate_id"] and
            isinstance(sources, dict) and
            sources.get("private-entry-actors.jsonl") ==
            binding["actor_source_sha256"] and
            sources.get("entry-camera-frames.jsonl") ==
            binding["camera_join_source_sha256"] and
            review.get("capture_seal_sha256") == binding["capture_seal_sha256"],
            "Entry media review does not bind sealed actor/camera sources")
    dimensions = PROFILE if dimensions is None else dimensions
    require(set(dimensions) == set(VIEWS), "Four exact entry cameras required")
    media = {}
    for view in VIEWS:
        video = attempt / (view + ".mkv")
        require(video.is_file() and not video.is_symlink() and
                sources.get(video.name) == digest(video),
                "Reviewed original entry video differs: " + view)
        data = json.loads(command([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_name,width,height,r_frame_rate",
            "-of", "json", str(video)], view + " metadata", 90))
        streams = data.get("streams", [])
        require(len(streams) == 1 and
                streams[0].get("codec_name") == "ffv1" and
                [streams[0].get("width"), streams[0].get("height")] ==
                list(dimensions[view]) and
                streams[0].get("r_frame_rate") == "20/1",
                "Entry video codec, dimensions or rate differ: " + view)
        command(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i",
                 str(video), "-map", "0:v:0", "-f", "null", "-"],
                view + " full decode", 900)
        counted = json.loads(command([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-count_frames", "-show_entries", "stream=nb_read_frames",
            "-of", "json", str(video)], view + " count", 900)).get("streams", [])
        require(len(counted) == 1 and counted[0].get("nb_read_frames") == "600",
                "Entry video frame count differs: " + view)
        frames = json.loads(command([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_frames", "-show_entries",
            "frame=best_effort_timestamp_time", "-of", "json", str(video)],
            view + " timing", 900)).get("frames", [])
        require(len(frames) == 600, "Entry video timestamp count differs: " + view)
        for index, frame in enumerate(frames):
            try:
                observed = Decimal(frame["best_effort_timestamp_time"])
            except (KeyError, InvalidOperation, TypeError):
                raise ValueError("Entry video timestamp missing: " + view)
            require(observed.is_finite() and
                    abs(observed - Decimal(index) / 20) <= Decimal(".001"),
                    "Entry video 20 Hz timing differs: " + view)
        media[view] = {"sha256": sources[video.name], "frames": 600,
                       "dimensions": list(dimensions[view]),
                       "frame_timestamps_verified": True,
                       "full_decode": True}
    return {"format": "nrs-484b-410-native-entry-media-audit-v1",
            "case_id": binding["case_id"],
            "capture_seal_sha256": binding["capture_seal_sha256"],
            "source_review_sha256": digest(review_path),
            "cameras": media, "physical_entry_claimed": False,
            "legal_safety_claimed": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", required=True, type=Path)
    parser.add_argument("--source-review", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.attempt, args.source_review), sort_keys=True))


if __name__ == "__main__":
    main()
