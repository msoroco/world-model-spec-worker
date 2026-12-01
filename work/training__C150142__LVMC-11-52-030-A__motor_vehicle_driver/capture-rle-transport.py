"""Losslessly pack a synthetic long Native capture evidence stream.

Expansion is a pre-submission source preparation step. The pinned public
fixture recipe has no mechanism to perform it before compatibility analysis.
"""

import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frames(path):
    result = [json.loads(s) for s in path.read_text().splitlines()]
    if not result or any(r["video_frame"] != i for i, r in enumerate(result)):
        raise ValueError("Frame map is not consecutive")
    return result


def payload(row, frame, index):
    if (row.get("original_frame"), row.get("replay_frame"), row.get("recording_time_s"),
            row.get("replay_simulation_time_s")) != (index, index, frame["time_s"], frame["time_s"]):
        raise ValueError("Capture outer frame/time join differs")
    obs = row.get("original_observations", {})
    if (obs.get("frame"), obs.get("time_s")) != (index, frame["time_s"]):
        raise ValueError("Capture observation frame/time join differs")
    sensors = obs.get("rgb_sensors", {})
    if any(sensor.get("frame") != index for sensor in sensors.values()):
        raise ValueError("Capture sensor frame join differs")
    trimmed_obs = {q: ({name: {field: field_value for field, field_value in sensor.items() if field != "frame"}
                        for name, sensor in value.items()}
                       if q == "rgb_sensors" else value)
                   for q, value in obs.items() if q not in ("frame", "time_s")}
    return {k: (trimmed_obs if k == "original_observations" else value)
            for k, value in row.items()
            if k not in ("original_frame", "replay_frame", "recording_time_s", "replay_simulation_time_s")}


def pack(source, mapping, archive):
    runs = []
    count = 0
    h = hashlib.sha256()
    with source.open("rb") as stream:
        for i, line in enumerate(stream):
            if i >= len(mapping):
                raise ValueError("Capture exceeds frame map")
            h.update(line)
            value = payload(json.loads(line), mapping[i], i)
            if not runs or value != runs[-1][1]:
                runs.append([i, value])
            count += 1
    if count != len(mapping):
        raise ValueError("Capture is shorter than frame map")
    archive.write_text(json.dumps({"format": "synthetic-native-capture-rle-v1",
                                   "frame_map_sha256": sha(args.map), "frame_count": count,
                                   "source_sha256": h.hexdigest(), "runs": runs},
                                  separators=(",", ":")) + "\n")


def unpack(archive, mapping, target):
    data = json.loads(archive.read_text())
    if data.get("format") != "synthetic-native-capture-rle-v1" or data.get("frame_map_sha256") != sha(args.map) or data.get("frame_count") != len(mapping):
        raise ValueError("Capture archive frame map binding differs")
    runs = data["runs"]
    if not runs or runs[0][0] != 0 or runs[-1][0] >= len(mapping) or any(a[0] >= b[0] for a, b in zip(runs, runs[1:])):
        raise ValueError("Invalid capture run boundaries")
    target.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    j = 0
    with target.open("wb") as stream:
        for i, frame in enumerate(mapping):
            if j + 1 < len(runs) and runs[j + 1][0] == i:
                j += 1
            value = runs[j][1]
            obs = {"frame": i, "time_s": frame["time_s"]}
            for key, item in value["original_observations"].items():
                if key == "rgb_sensors":
                    obs[key] = {name: {"frame": i, **sensor} for name, sensor in item.items()}
                else:
                    obs[key] = item
            row = {"original_frame": i, "replay_frame": i, "actor_id": value["actor_id"],
                   "recording_time_s": frame["time_s"], "replay_simulation_time_s": frame["time_s"]}
            row.update({k: obs if k == "original_observations" else v for k, v in value.items() if k != "actor_id"})
            line = (json.dumps(row) + "\n").encode()
            stream.write(line)
            h.update(line)
    if h.hexdigest() != data["source_sha256"]:
        target.unlink()
        raise ValueError("Expanded capture source hash differs")


parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=("pack", "unpack"))
parser.add_argument("--map", type=Path, required=True)
parser.add_argument("--archive", type=Path, required=True)
parser.add_argument("--source", type=Path)
parser.add_argument("--output", type=Path)
args = parser.parse_args()
mapping = frames(args.map)
if args.mode == "pack":
    if args.source is None:
        parser.error("pack requires --source")
    pack(args.source, mapping, args.archive)
else:
    if args.output is None or ".runtime-work" not in args.output.resolve().parts:
        parser.error("unpack requires --output under .runtime-work")
    unpack(args.archive, mapping, args.output)
