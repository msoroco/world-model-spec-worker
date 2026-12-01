"""Lossless transport for long synthetic Native actor sources.

The archive is a source container, not an official fixture recipe. Expansion
must finish before a capture is submitted to the pinned compatibility runner.
"""

import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_map(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if not rows or any(row["video_frame"] != i for i, row in enumerate(rows)):
        raise ValueError("Frame map is not consecutive")
    return rows


def encode(source, frames):
    runs = []
    count = 0
    h = hashlib.sha256()
    with source.open("rb") as stream:
        for i, line in enumerate(stream):
            if i >= len(frames):
                raise ValueError("Actor source exceeds frame map")
            h.update(line)
            row = json.loads(line)
            frame = frames[i]
            if row.get("frame") != i or row.get("native_frame") != frame["carla_frame"] or row.get("time_s") != frame["time_s"]:
                raise ValueError("Actor and frame map disagree")
            payload = {k: v for k, v in row.items() if k not in ("frame", "native_frame", "time_s")}
            if not runs or runs[-1][1] != payload:
                runs.append([i, payload])
            count += 1
    if count != len(frames):
        raise ValueError("Actor source is shorter than frame map")
    return {"sha256": h.hexdigest(), "runs": runs}


def decode(part, frames, target):
    runs = part["runs"]
    if not runs or runs[0][0] != 0 or any(a[0] >= b[0] for a, b in zip(runs, runs[1:])):
        raise ValueError("Invalid actor run boundaries")
    if runs[-1][0] >= len(frames):
        raise ValueError("Actor run exceeds frame map")
    h = hashlib.sha256()
    j = 0
    with target.open("wb") as stream:
        for i, frame in enumerate(frames):
            if j + 1 < len(runs) and runs[j + 1][0] == i:
                j += 1
            row = {"frame": i, "native_frame": frame["carla_frame"], "time_s": frame["time_s"]}
            row.update(runs[j][1])
            line = (json.dumps(row) + "\n").encode()
            stream.write(line)
            h.update(line)
    if h.hexdigest() != part["sha256"]:
        target.unlink()
        raise ValueError("Expanded actor source hash differs")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("pack", "unpack"))
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--passenger", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    frames = read_map(args.map)
    if args.mode == "pack":
        if not args.raw or not args.passenger:
            parser.error("pack requires --raw and --passenger")
        archive = {"format": "synthetic-native-actor-rle-v1", "frame_map_sha256": digest(args.map),
                   "frame_count": len(frames), "raw": encode(args.raw, frames),
                   "passenger": encode(args.passenger, frames)}
        args.archive.write_text(json.dumps(archive, separators=(",", ":")) + "\n")
    else:
        if not args.output_dir or ".runtime-work" not in args.output_dir.resolve().parts:
            parser.error("unpack requires an --output-dir under .runtime-work")
        archive = json.loads(args.archive.read_text())
        if archive.get("format") != "synthetic-native-actor-rle-v1" or archive.get("frame_map_sha256") != digest(args.map) or archive.get("frame_count") != len(frames):
            raise ValueError("Archive frame map binding differs")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        decode(archive["raw"], frames, args.output_dir / "native-raw-actors.jsonl")
        decode(archive["passenger"], frames, args.output_dir / "native-passenger-actors.jsonl")


if __name__ == "__main__":
    main()
