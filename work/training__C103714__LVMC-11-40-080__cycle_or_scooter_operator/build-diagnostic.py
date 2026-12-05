"""Build explicit synthetic right-turn sources for software diagnostics only.

The authored route is an input to this fixture. Generated rows are never
evidence of realized CARLA motion, rider posture, or an authorized sign.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
CAMERAS = (
    ("overview", 1920, 1080, "blue"),
    ("approach", 1280, 720, "green"),
    ("reference_corner", 1280, 720, "white"),
    ("driver_reference", 1280, 720, "red"),
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, separators=(",", ":"), allow_nan=False) + "\n")


def write_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n" for row in rows))


def body(x, y):
    return [[x + dx, y + dy, z] for dx, dy in
            ((-1, -.35), (-1, .35), (1, .35), (1, -.35)) for z in (0, 1.5)]


def build(number):
    case = "controlled_" + str(number)
    construction = json.loads((ROOT / "cases" / case / "primary-construction.json").read_text())
    files = {row["path"]: row["content"] for row in construction["files"]}
    config = json.loads(files["config.json"])
    route = [json.loads(line) for line in files["source.jsonl"].splitlines()]
    if len(route) != 600 or config["cell_id"] != "C103714":
        raise ValueError("Exact staged route missing")
    folder = ROOT / "diagnostic" / case
    folder.mkdir(parents=True, exist_ok=True)
    native, rider, mapping, trace, bodies, evidence, graphs, frame_rows = [], [], [], [], [], [], [], []
    for index, row in enumerate(route):
        x, y = row["body_center_xy_m"]
        previous = route[max(index - 1, 0)]["body_center_xy_m"]
        following = route[min(index + 1, 599)]["body_center_xy_m"]
        dx, dy = following[0] - previous[0], following[1] - previous[1]
        heading = math.degrees(math.atan2(dy, dx)) if dx or dy else 90.0
        angle = math.radians(heading)
        frame, time = 100 + index, .05 * (index + 1)
        road = 1 if index < 220 else (11 if index < 300 else 2) if number == 1 else (12 if index < 300 else 3)
        vertices = body(x, y)
        native.append({"native_frame": frame, "time_s": time,
                       "native_center_xy_m": [x, y], "native_heading_deg": heading,
                       "native_road_id": road, "native_lane_id": -1,
                       "native_body_vertices_m": vertices,
                       "controller_request": {"throttle": .2, "brake": 0, "steer": 0, "hand_brake": False}})
        rider.append({"frame": index, "time_s": time, "actor_id": 107,
                      "machine_class": "bicycle", "mounted": None,
                      "posture_source": "diagnostic_unreviewed", "sign_id": "11400803"})
        mapping.append({"video_frame": index, "native_frame": frame,
                        "carla_frame": frame, "time_s": time})
        speed = math.hypot(dx, dy) * 10
        trace.append({"frame": frame, "time_s": time,
                      "position": {"x": x, "y": y, "z": .5},
                      "position_m": [x, y, .5], "heading_deg": heading,
                      "speed_mps": speed, "speed_mph": speed * 2.2369362921,
                      "velocity_mps": [speed * math.cos(angle), speed * math.sin(angle), 0],
                      "control": {"throttle": .2, "brake": 0, "hand_brake": False}})
        bodies.append({"frame": frame, "time_s": time, "body_vertices_m": vertices})
        evidence.append({"original_frame": frame, "recording_time_s": time,
                         "replay_frame": frame, "replay_simulation_time_s": time,
                         "actor_id": 107,
                         "ego": {"body_vertices_m": vertices,
                                 "position_m": [x, y, .5], "heading_deg": heading,
                                 "speed_mps": speed, "speed_provenance": "synthetic_native_sample"},
                         "world": {"weather": {"cloudiness": 0, "precipitation": 0,
                                               "wetness": 0, "fog_density": 0},
                                   "road_projection": {"road_id": road, "section_id": 0,
                                                       "lane_id": -1, "s_m": float(index) / 5}}})
        graphs.append({"path": f"capture/native/graphs/base/{frame:08d}.adapter.json",
                       "attributes": {"frame": frame, "simulation_time_s": time},
                       "nodes": [{"id": "ego", "attributes": {
                           "vertex": [x, y, .5], "sem_class": "ego",
                           "forward": [math.cos(angle), math.sin(angle), 0],
                           "entity_id": 107, "carla_speed": speed,
                           "special_class": "ego"}}], "edges": []})
        frame_rows.append({"frame": frame, "simulation_time": time,
                           "time_s": time,
                           "adapter_graph": f"graphs/base/{frame:08d}.adapter.json",
                           "synthetic_diagnostic": True})
    for name, values in (("native_samples.jsonl", native),
                         ("rider_native_samples.jsonl", rider),
                         ("video_frames.jsonl", mapping), ("trace.jsonl", trace),
                         ("body_history.jsonl", bodies),
                         ("capture/evidence.jsonl", evidence),
                         ("capture/native/frames.jsonl", frame_rows)):
        write_rows(folder / name, values)
    road = folder / "road.xodr"
    road.write_text(files["road.xodr"])
    (folder / "native-map.xodr").write_text(files["road.xodr"])
    (folder / "authored-road.xodr").write_text(files["road.xodr"])
    write(folder / "sign-survey.json", {"landmark_id": "11400803",
          "approach_road_id": 1, "approach_lane_id": -1,
          "landmark_station_m": 56.0, "native_map_sha256": sha(road),
          "official_authorization_verified": False})
    write(folder / "scenario_geometry.json", {
          "source": "synthetic diagnostic map projection",
          "physical_verification": {"status": "synthetic_diagnostic"},
          "directed_roadways": [], "direction_sign_objects": []})
    write_rows(folder / "scenario_rule_evidence.jsonl", [
          {"frame": row["native_frame"], "time_s": row["time_s"],
           "value": {"devices": []},
           "review_status": "synthetic_diagnostic"} for row in native])
    write(folder / "capture/manifest.json", {"frames": 600,
          "extraction_confirmed": True, "acquisition": "synthetic_diagnostic",
          "synthetic_diagnostic": True,
          "sources": {"road.xodr": sha(road),
                      "trace.jsonl": sha(folder / "trace.jsonl")}})
    write(folder / "diagnostic-fixture.json", {"format": "signed-turn-diagnostic-v1",
          "source_kind": "synthetic_diagnostic", "case_id": config["case_id"],
          "physical_acceptance_claimed": False})
    (folder / "capture/recorder_info.txt").write_text("Create 107: vehicle.bh.crossbike\n")
    specification = {"files": {}, "graphs": graphs,
                     "videos": [{"path": name + ".mkv", "frames": 600,
                                 "width": width, "height": height, "fps": 20,
                                 "color": color} for name, width, height, color in CAMERAS]}
    generator = ROOT / "diagnostic" / (case + "-generator.json")
    write(generator, specification)
    sources = []
    for source in sorted(folder.rglob("*")):
        if source.is_file() and source.name != "road.xodr":
            sources.append({"path": source.relative_to(folder).as_posix(),
                            "source": source.relative_to(REPO).as_posix(),
                            "sha256": sha(source)})
    recipe = {"format": "worker-fixture-recipe", "sources": sources,
              "generator": {"source": generator.relative_to(REPO).as_posix(),
                            "sha256": sha(generator)}}
    write(ROOT / "diagnostic" / (case + "-recipe.json"), recipe)
    return {"case": case, "sources": len(sources), "generator_sha256": sha(generator)}


if __name__ == "__main__":
    for selected in (1, 2):
        print(json.dumps(build(selected), sort_keys=True))
