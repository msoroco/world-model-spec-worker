"""Build explicit synthetic source fixtures for the two supplemental turn cases."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from prove_saved_turn import config_for
from prove_turn_readback import trace
from turn_pair import SOURCE


PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
CAMERAS = (("overview", 1920, 1080), ("approach", 1280, 720),
           ("reference_corner", 1280, 720), ("driver_reference", 1280, 720))
SHORTS = ("opposite_turn_after_two_cycles", "opposite_turn_after_one_cycle")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True) + "\n")


def write_rows(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in values))


def build(short):
    config = config_for(short)
    source = PACKAGE / "cases" / short / "fixture-source"
    source.mkdir(parents=True, exist_ok=True)
    names = [name for name, _, _ in CAMERAS]
    raw = trace(250 if config["target_cycles"] == 2 else 130, SOURCE.read_bytes())
    frames = []
    traces = []
    native_frames = []
    evidence = []
    graphs = []
    for index, row in enumerate(raw):
        frame = row["native_frame"]
        time_s = row["time_s"]
        point = [row["x_m"], row["y_m"], row["z_m"]]
        heading = math.degrees(row["heading_rad"])
        row["camera_native_frames"] = {name: frame for name in names}
        frames.append({"video_frame": index, "native_frame": frame,
                       "carla_frame": frame, "time_s": time_s,
                       "camera_native_frames": row["camera_native_frames"]})
        traces.append({"frame": frame, "time_s": time_s,
                       "simulation_time": time_s,
                       "position": dict(zip(("x", "y", "z"), point)),
                       "position_m": point, "heading_deg": heading,
                       "speed_mps": row["speed_mps"],
                       "speed_mph": row["speed_mps"] / 0.44704,
                       "velocity_mps": [row["speed_mps"] * math.cos(row["heading_rad"]),
                                        row["speed_mps"] * math.sin(row["heading_rad"]), 0.0],
                       "control": {"throttle": 0, "brake": 0, "hand_brake": False}})
        name = f"graphs/base/{frame:08d}.adapter.json"
        native_frames.append({"frame": frame, "simulation_time": time_s,
                              "time_s": time_s, "adapter_graph": name,
                              "synthetic_diagnostic": True})
        evidence.append({"original_frame": frame, "recording_time_s": time_s,
                         "replay_frame": frame, "replay_simulation_time_s": time_s,
                         "actor_id": row["actor_id"],
                         "ego": {"body_vertices_m": row["body_vertices_m"],
                                 "position_m": point, "heading_deg": heading,
                                 "speed_mps": row["speed_mps"],
                                 "speed_provenance": "synthetic_native_sample"},
                         "world": {"weather": {}, "road_projection": {
                             "road_id": row["road_id"], "section_id": 0,
                             "lane_id": row["lane_id"], "s_m": float(index) / 20}}})
        graphs.append({"path": "capture/native/" + name,
                       "attributes": {"frame": frame, "simulation_time_s": time_s},
                       "nodes": [{"id": "ego", "attributes": {
                           "vertex": point, "sem_class": "ego",
                           "forward": [math.cos(row["heading_rad"]),
                                       math.sin(row["heading_rad"]), 0.0],
                           "entity_id": row["actor_id"],
                           "carla_speed": row["speed_mps"],
                           "special_class": "ego"}}], "edges": []})
    survey = {"authored_map_sha256": config["map_sha256"],
              "source_signal_actor_ids": {"red": 11, "arrow": 12, "cross": 13},
              "source_detector_id": "504"}
    write(source / "map-import-survey.json", survey)
    (source / "road.xodr").write_bytes(SOURCE.read_bytes())
    write(source / "acquisition-provenance.json", {
        "provenance_kind": "synthetic_fixture", "diagnostic_fixture": True})
    write_rows(source / "native_raw_readback.jsonl", raw)
    write_rows(source / "video_frames.jsonl", frames)
    write_rows(source / "trace.jsonl", traces)
    write_rows(source / "capture/native/frames.jsonl", native_frames)
    write_rows(source / "capture/evidence.jsonl", evidence)
    write(source / "capture/manifest.json", {
        "extraction_confirmed": True, "frames": len(raw),
        "synthetic_diagnostic": True,
        "sources": {"road.xodr": sha(source / "road.xodr"),
                    "trace.jsonl": sha(source / "trace.jsonl")}})
    (source / "capture/recorder_info.txt").write_text(
        "Create 107: vehicle.kawasaki.ninja synthetic diagnostic actor\n"
        "Synthetic C111586 turn fixture; no Native acquisition\n")
    spec = {"files": {}, "graphs": graphs,
            "videos": [{"path": name + ".mkv", "frames": 600,
                        "width": width, "height": height, "fps": 20,
                        "color": "black"} for name, width, height in CAMERAS]}
    spec_path = PACKAGE / "cases" / short / "fixture-spec.json"
    write(spec_path, spec)
    sources = [{"path": str(path.relative_to(source)),
                "source": str(path.relative_to(ROOT)), "sha256": sha(path)}
               for path in sorted(source.rglob("*")) if path.is_file()]
    recipe = {"format": "worker-fixture-recipe", "sources": sources,
              "generator": {"source": str(spec_path.relative_to(ROOT)),
                            "sha256": sha(spec_path)}}
    recipe_path = PACKAGE / "cases" / short / "fixture-recipe.json"
    write(recipe_path, recipe)
    return {"case": short, "source_files": len(sources),
            "recipe_sha256": sha(recipe_path), "spec_sha256": sha(spec_path)}


if __name__ == "__main__":
    print(json.dumps([build(short) for short in SHORTS], sort_keys=True))
