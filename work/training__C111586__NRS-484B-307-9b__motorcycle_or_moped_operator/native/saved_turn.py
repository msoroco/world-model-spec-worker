"""Independent original-attempt audit for the supplemental turn pair."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import subprocess

try:
    from runner import CAMERAS, check
except ModuleNotFoundError as exc:
    if exc.name != "runner":
        raise
    from offline_runner import CAMERAS, check
from turn_pair import FRAMES, RATE_HZ, measure


HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError("Original saved source missing: " + path.name)
    values = [json.loads(line) for line in path.read_text().splitlines()]
    if len(values) != FRAMES:
        raise ValueError("Original saved source is not 600 rows: " + path.name)
    return values


def probe_video(path):
    process = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-count_frames", "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,nb_read_frames",
        "-of", "json", str(path)], capture_output=True, text=True, timeout=120)
    if process.returncode:
        raise ValueError("Original camera ffprobe failed: " + path.name)
    streams = json.loads(process.stdout).get("streams", [])
    if len(streams) != 1:
        raise ValueError("Original camera has no unique video stream: " + path.name)
    return streams[0]


def audit(attempt, probe=probe_video):
    attempt = Path(attempt).resolve()
    config_path = attempt / "config.json"
    if not config_path.is_file():
        raise ValueError("Original exact case config absent")
    config = json.loads(config_path.read_text())
    check(config)
    source = HERE / "authored-right-turn.xodr"
    if not source.is_file() or sha(source) != config["map_sha256"]:
        raise ValueError("Original turn map source changed")
    survey_path = attempt / "map-import-survey.json"
    if not survey_path.is_file():
        raise ValueError("Missing required source: map-import-survey.json")
    survey = json.loads(survey_path.read_text())
    if (survey.get("authored_map_sha256") != sha(source)
            or set(survey.get("source_signal_actor_ids", {})) != {"red", "arrow", "cross"}
            or len(set(survey["source_signal_actor_ids"].values())) != 3
            or survey.get("source_detector_id") != "504"):
        raise ValueError("Original Native map, signal or detector source binding differs")
    samples_path = attempt / "native_raw_readback.jsonl"
    mapping_path = attempt / "video_frames.jsonl"
    samples, mapping = rows(samples_path), rows(mapping_path)
    names = {name for name, _, _ in CAMERAS}
    for index, (sample, frame_map) in enumerate(zip(samples, mapping)):
        frame = sample.get("native_frame")
        sample_time, mapped_time = sample.get("time_s"), frame_map.get("time_s")
        if (sample.get("frame") != index or frame_map.get("video_frame") != index
                or frame_map.get("native_frame") != frame
                or frame_map.get("carla_frame") != frame
                or not all(isinstance(value, (int, float)) and math.isfinite(value)
                           for value in (sample_time, mapped_time))
                or abs(mapped_time - sample_time) > 1e-4
                or set(sample.get("camera_native_frames", {})) != names
                or set(frame_map.get("camera_native_frames", {})) != names
                or any(sample["camera_native_frames"][name] != frame or
                       frame_map["camera_native_frames"][name] != frame for name in names)):
            raise ValueError("Original four-camera frame/time/source join differs")
    measured = measure(samples, config["target_cycles"], source.read_bytes())
    videos = {}
    for name, width, height in CAMERAS:
        path = attempt / (name + ".mkv")
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError("Original camera file absent: " + name)
        info = probe(path)
        if (info.get("codec_name") != "ffv1" or info.get("width") != width
                or info.get("height") != height
                or info.get("r_frame_rate") != str(RATE_HZ) + "/1"
                or str(info.get("nb_read_frames")) != str(FRAMES)):
            raise ValueError("Original camera codec, size, rate or frame count differs: " + name)
        videos[name] = {"path": path.name, "sha256": sha(path),
                        "frame_count": FRAMES, "width": width, "height": height}
    return {"format": "c111586-original-saved-turn-audit-v1",
            "case_id": config["case_id"], "candidate_id": config["candidate_id"],
            "map_sha256": sha(source), "survey_sha256": sha(survey_path),
            "readback_sha256": sha(samples_path), "frame_map_sha256": sha(mapping_path),
            "videos": videos, "measured_turn": measured,
            "original_source_shape_validated": True,
            "native_provenance_separately_required": True,
            "physical_detector_causation_verified": False,
            "rendered_signal_face_review_required": True,
            "physical_acceptance_claimed": False}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    target = Path(args.output)
    if target.exists():
        raise ValueError("Retain the previous saved audit")
    target.write_text(json.dumps(audit(args.attempt), indent=2, sort_keys=True) + "\n")
    print(json.dumps({"audit": str(target), "sha256": sha(target)}, sort_keys=True))
