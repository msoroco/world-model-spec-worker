"""Test full-length synthetic camera video transport in ignored scratch.

This is a direct media feasibility test, not a public fixture or Native source.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess

from scenario_pipeline.worker_exchange.media import audit


FRAMES = 36122
SOURCES = {
    "overview": (1920, 1080, "black"),
    "approach": (1280, 720, "red"),
    "reference_corner": (1280, 720, "green"),
    "driver_reference": (1280, 720, "blue"),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def one(root, name, spec):
    width, height, color = spec
    target = root / (name + ".mkv")
    subprocess.run([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c={color}:s={width}x{height}:r=20",
        "-frames:v", str(FRAMES), "-an", "-c:v", "libx264",
        "-threads", "1", "-preset", "ultrafast", "-crf", "51",
        "-x264-params", "keyint=1000:min-keyint=1000:scenecut=0",
        "-pix_fmt", "yuv420p", "-y", str(target),
    ], check=True, timeout=300)
    decoded = audit(target, FRAMES, threads=2)
    if decoded["dimensions"] != [width, height] or target.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Full-frame source dimensions or size differ")
    return {"path": target.name, "bytes": target.stat().st_size,
            "sha256": sha(target), "decoded_frames": decoded["frames"],
            "dimensions": decoded["dimensions"],
            "rgb_sequence_sha256": decoded["rgb_sequence_sha256"]}


def run(root):
    repo = Path(__file__).resolve().parents[2]
    scratch = repo / ".runtime-work"
    root = root.resolve()
    output = Path(os.environ.get("SCENARIO_PIPELINE_OUTPUT_ROOT", "")).resolve()
    tmp = Path(os.environ.get("TMPDIR", "")).resolve()
    if scratch not in root.parents or scratch not in output.parents or scratch not in tmp.parents:
        raise ValueError("Output and temporary paths must be ignored scratch")
    root.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {name: pool.submit(one, root, name, spec)
                   for name, spec in SOURCES.items()}
        sources = {name: future.result() for name, future in futures.items()}
    return {"format": "c150142-compact-long-media-feasibility-v1",
            "passed": True, "frames": FRAMES, "sources": sources,
            "scope": "synthetic full-frame media only; no public fixture recipe",
            "official_fixture_recipe_compatibility_passed": False,
            "original_native_observed": False,
            "physical_acceptance_claimed": False,
            "legal_acceptance_claimed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.output), sort_keys=True, indent=2))
