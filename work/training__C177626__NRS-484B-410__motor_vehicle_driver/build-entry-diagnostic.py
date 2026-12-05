"""Build two explicit synthetic source fixtures for selected entry software tests."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE / "native"))
from bridge_entry_source import derive
from entry_geometry import open_drive

CAMERAS = ("overview", "approach", "reference_corner", "driver_reference")
START_X = {"ample_observed_gap": (-110.0, -175.0),
           "close_observed_gap": (-45.0, -110.0)}


def encode(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode()


def rows(values: list[dict]) -> bytes:
    return b"".join(encode(value) + b"\n" for value in values)


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write(root: Path, name: str, raw: bytes) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw.rstrip(b"\n") + b"\n")
    return path


def actor(identifier: int, x: float, y: float, speed: float,
          velocity: tuple[float, float]) -> dict:
    return {"actor_id": identifier, "blueprint_id": "vehicle.tesla.model3",
            "center_xy_m": [x, y],
            "body_xy_m": [[x + dx, y + dy] for dx in (-0.2, 0.2)
                          for dy in (-0.2, 0.2)],
            "velocity_xy_mps": list(velocity), "speed_mps": speed}


def cited(root: Path, name: str, citation: str) -> dict:
    return {"path": name, "citation": citation, "sha256": digest(root / name)}


def build(condition: str) -> dict:
    if condition not in START_X:
        raise ValueError("Exact selected condition required")
    case_id = HERE.name + "__" + condition
    root = HERE / "diagnostic-source" / condition
    root.mkdir(parents=True, exist_ok=True)
    actors, camera_rows, frame_map, core, evidence, graph_frames, graphs = [], [], [], [], [], [], []
    near_start, far_start = START_X[condition]
    for index in range(600):
        native = 1001 + index
        time_s = index / 20
        y = -4 if index < 150 else min(1, -4 + (index - 149) * 0.1)
        ego = actor(1, 0, y, 0 if index < 150 else 2,
                    (0, 0 if index < 150 else 2))
        near = actor(2, near_start + index * 0.1, 2, 2, (2, 0))
        far = actor(3, far_start + index * 0.1, 2, 2, (2, 0))
        selected = {"ego": ego, "approach_1": near, "approach_2": far}
        cameras = dict.fromkeys(CAMERAS, native)
        actors.append({"video_frame": index, "native_frame": native,
                       "time_s": time_s, "actors": selected,
                       "all_vehicle_bodies": {str(item["actor_id"]): item
                                              for item in selected.values()},
                       "controller_legal_safety_conclusion": None})
        camera_rows.append({"video_frame": index, "native_frame": native,
                            "time_s": time_s, "camera_native_frames": cameras})
        frame_map.append({"video_frame": index, "native_frame": native,
                          "carla_frame": native, "time_s": time_s,
                          "camera_native_frames": cameras})
        core.append({"frame": native, "time_s": time_s,
                     "position": {"x": 0, "y": y, "z": 1},
                     "position_m": [0, y, 1], "heading_deg": 90,
                     "speed_mps": ego["speed_mps"],
                     "speed_mph": ego["speed_mps"] / 0.44704,
                     "velocity_mps": [0, ego["speed_mps"], 0],
                     "speed_provenance": "synthetic_native_sample",
                     "control": {"throttle": 0, "brake": 0, "hand_brake": False},
                     "synthetic_diagnostic": True})
        body = [[x, yy, z] for x, yy in ego["body_xy_m"] for z in (0, 1.5)]
        evidence.append({"original_frame": native, "replay_frame": native,
                         "actor_id": 1, "recording_time_s": time_s,
                         "replay_simulation_time_s": time_s,
                         "ego": {"position_m": [0, y, 1], "heading_deg": 90,
                                 "speed_mps": ego["speed_mps"],
                                 "speed_provenance": "synthetic_native_sample",
                                 "body_vertices_m": body},
                         "world": {"weather": {"cloudiness": 0,
                                                  "precipitation": 0,
                                                  "wetness": 0,
                                                  "fog_density": 0},
                                   "road_projection": {"road_id": 1,
                                                       "section_id": 0,
                                                       "lane_id": -1,
                                                       "s_m": index * 0.1}}})
        graph_name = f"{native:08d}.adapter.json"
        graph_frames.append({"frame": native, "time_s": time_s,
                             "simulation_time": time_s,
                             "synthetic_diagnostic": True,
                             "adapter_graph": "graphs/base/" + graph_name})
        graphs.append({"path": "capture/native/graphs/base/" + graph_name,
                       "attributes": {"frame": native}, "nodes": [], "edges": []})
    actor_raw, camera_raw = rows(actors), rows(camera_rows)
    bridged = derive(actor_raw, camera_raw, [0, 0], [0, 1])
    trace_bridge = b"".join(json.dumps(row, sort_keys=True, allow_nan=False).encode() + b"\n"
                            for row in bridged["rows"])
    write(root, "private-entry-actors.jsonl", actor_raw)
    write(root, "entry-camera-frames.jsonl", camera_raw)
    write(root, "video_frames.jsonl", rows(frame_map))
    write(root, "trace.jsonl", rows(core))
    write(root, "capture/evidence.jsonl", rows(evidence))
    write(root, "capture/native/frames.jsonl", rows(graph_frames))
    write(root, "road.xodr", open_drive().encode())
    write(root, "capture/recorder_info.txt", b"Create 1: vehicle.tesla.model3 (synthetic CPU diagnostic)\n")
    write(root, "acquisition-provenance.json", encode({"provenance_kind": "synthetic_fixture",
                                                      "diagnostic_fixture": True,
                                                      "native_executed": False}))
    write(root, "fixture-provenance.json", encode({"diagnostic_fixture": True,
                                                  "source": "synthetic entry source shape",
                                                  "physical_acceptance_claimed": False}))
    write(root, "private-origin-source.txt", b"Synthetic private-way origin hypothesis for software testing only.\n")
    write(root, "public-highway-source.txt", b"Synthetic Nevada public-highway hypothesis for software testing only.\n")
    boundary = {"state": "Nevada", "boundary_kind": "private_to_public_highway",
                "point_xy_m": [0, 0], "toward_public_highway_unit_xy": [0, 1]}
    write(root, "boundary.json", encode(boundary))
    review = {"conclusion": "undetermined", "completed_native_frame": 1001,
              "completed_time_s": 0, "reviewer": "synthetic CPU reviewer",
              "trace_sha256": sha256(trace_bridge).hexdigest(),
              "boundary_sha256": digest(root / "boundary.json")}
    write(root, "pre-movement-review.json", encode(review))
    source_names = {"private_origin": "private-origin-source.txt",
                    "public_highway": "public-highway-source.txt",
                    "boundary": "boundary.json",
                    "pre_movement_review": "pre-movement-review.json"}
    boundary_manifest = {
        "format": "nrs-484b-410-entry-boundary-v1", "state": "Nevada",
        "boundary_coordinate_system": "local_xy_m",
        "sources": {key: cited(root, name, "synthetic CPU " + key)
                    for key, name in source_names.items()},
        "trace_sha256": sha256(trace_bridge).hexdigest(),
        "review_conclusion": "undetermined",
        "review_completed_before_movement": True,
    }
    write(root, "entry-boundary-manifest.json", encode(boundary_manifest))
    source_review = {"case_id": case_id,
                     "source_sha256": {"private-entry-actors.jsonl": digest(root / "private-entry-actors.jsonl"),
                                       "entry-camera-frames.jsonl": digest(root / "entry-camera-frames.jsonl")}}
    write(root, "private-entry-review.json", encode(source_review))
    capture_manifest = {"status": "draft", "acquisition": "diagnostic_fixture",
                        "case_id": case_id, "source_run": "synthetic diagnostic only",
                        "map": "OpenDriveMap", "frames": 600,
                        "required_observations": [], "extraction_confirmed": True,
                        "sources": {name: digest(root / name)
                                    for name in ("road.xodr", "trace.jsonl")},
                        "complete_driving_lanes": False}
    write(root, "capture/manifest.json", encode(capture_manifest))
    generator = {"files": {}, "graphs": graphs,
                 "videos": [{"path": name + ".mkv", "frames": 600,
                             "width": 1920 if name == "overview" else 1280,
                             "height": 1080 if name == "overview" else 720,
                             "fps": 20, "color": color}
                            for name, color in zip(CAMERAS,
                                                   ("blue", "green", "white", "red"))]}
    generator_path = HERE / ("diagnostic-" + condition + "-generator.json")
    generator_path.write_text(json.dumps(generator, separators=(",", ":")) + "\n")
    inventory = [{"path": str(path.relative_to(root)),
                  "source": str(path.relative_to(REPO)),
                  "sha256": digest(path)}
                 for path in sorted(root.rglob("*")) if path.is_file()]
    recipe = {"format": "worker-fixture-recipe", "sources": inventory,
              "generator": {"source": str(generator_path.relative_to(REPO)),
                            "sha256": digest(generator_path)}}
    recipe_path = HERE / ("diagnostic-" + condition + "-recipe.json")
    recipe_path.write_text(json.dumps(recipe, indent=2) + "\n")
    return {"case_id": case_id, "sources": len(inventory),
            "generator_sha256": digest(generator_path),
            "recipe_sha256": digest(recipe_path),
            "max_source_bytes": max(path.stat().st_size for path in root.rglob("*")
                                    if path.is_file())}


if __name__ == "__main__":
    print(json.dumps([build(condition) for condition in START_X], sort_keys=True))
