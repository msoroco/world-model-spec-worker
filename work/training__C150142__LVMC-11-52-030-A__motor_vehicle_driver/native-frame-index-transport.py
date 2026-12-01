"""Lossless source-bound transport for a long synthetic Native frame index."""

import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mapped_rows(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if not rows or any(r["video_frame"] != i for i, r in enumerate(rows)):
        raise ValueError("Frame map is not consecutive")
    return rows


def encode_line(i, frame):
    if frame["carla_frame"] != i:
        raise ValueError("Native frame identity differs")
    row = {"frame": i, "time_s": frame["time_s"],
           "simulation_time": frame["time_s"],
           "base": f"graphs/base/{i:08d}.pkl"}
    return (json.dumps(row) + "\n").encode()


def expected_hash(rows):
    h = hashlib.sha256()
    for i, frame in enumerate(rows):
        h.update(encode_line(i, frame))
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("pack", "unpack"))
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rows = mapped_rows(args.map)
    if args.mode == "pack":
        if args.source is None or sha(args.source) != expected_hash(rows):
            raise ValueError("Native frame index differs from bound source")
        data = {"format": "synthetic-native-frame-index-v1", "frame_count": len(rows),
                "frame_map_sha256": sha(args.map), "source_sha256": sha(args.source),
                "base_pattern": "graphs/base/{frame:08d}.pkl"}
        args.archive.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    else:
        if args.output is None or ".runtime-work" not in args.output.resolve().parts:
            parser.error("unpack requires --output under .runtime-work")
        data = json.loads(args.archive.read_text())
        if data.get("format") != "synthetic-native-frame-index-v1" or data.get("frame_count") != len(rows) or data.get("frame_map_sha256") != sha(args.map) or data.get("base_pattern") != "graphs/base/{frame:08d}.pkl":
            raise ValueError("Native index archive binding differs")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256()
        with args.output.open("wb") as stream:
            for i, frame in enumerate(rows):
                line = encode_line(i, frame)
                stream.write(line)
                h.update(line)
        if h.hexdigest() != data["source_sha256"]:
            args.output.unlink()
            raise ValueError("Expanded Native index source hash differs")


if __name__ == "__main__":
    main()
