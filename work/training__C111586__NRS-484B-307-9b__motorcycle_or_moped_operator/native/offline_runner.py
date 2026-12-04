"""Exact C111586 turn bundle preflight and Native capture entrypoint."""
import argparse
import hashlib
import json
from pathlib import Path

from prove_turn_pair import fixture
from turn_pair import measure
from prove_turn_source import inspect_map


HERE = Path(__file__).resolve().parent
ASSIGNMENT = "training__C111586__NRS-484B-307-9b__motorcycle_or_moped_operator"
CAMERAS = (("overview", 1920, 1080), ("approach", 1280, 720),
           ("reference_corner", 1280, 720), ("driver_reference", 1280, 720))
SPAWNS = {"primary": -30, "fallback1": -28,
          "fallback2": -32, "fallback3": -26}
TARGETS = {ASSIGNMENT + "__opposite_turn_after_two_cycles": 2,
           ASSIGNMENT + "__opposite_turn_after_one_cycle": 1}


def check(config: dict) -> dict:
    case = config.get("selected_case_id")
    candidate = config.get("candidate_id")
    if (config.get("assignment_id") != ASSIGNMENT or config.get("law_id") != "NRS-484B-307-9b"
            or config.get("cell_id") != "C111586"
            or config.get("actor") != "motorcycle_or_moped_operator"
            or case not in TARGETS or config.get("case_id") != case
            or config.get("case", {}).get("case_id") != case
            or config.get("target_cycles") != TARGETS[case]):
        raise ValueError("Exact supplemental turn identity or cycle case differs")
    if (candidate not in SPAWNS or config.get("ego_spawn_y_m") != SPAWNS[candidate]
            or config.get("rate_hz") != 20 or config.get("duration_s") != 30
            or config.get("required_atoms") != [] or config.get("source_packets") != []):
        raise ValueError("Turn candidate, timing or packet declaration differs")
    cameras = tuple((c["name"], c["width"], c["height"])
                    for c in config.get("cameras", []))
    if cameras != CAMERAS:
        raise ValueError("Four-view turn capture profile differs")
    source = (HERE / "authored-right-turn.xodr").read_bytes()
    inspect_map(source)
    if hashlib.sha256(source).hexdigest() != config.get("map_sha256"):
        raise ValueError("Turn map source changed")
    expected = measure(fixture(250 if TARGETS[case] == 2 else 130, source),
                       TARGETS[case], source)
    return {"case_id": case, "candidate_id": candidate,
            "frames": 600, "map_sha256": config["map_sha256"],
            "synthetic_saved_pair_passed": expected["turn_exit_reached"],
            "simulation_started": False, "original_native_observed": False}


def spawn_ego(world, carla, blueprint_library, config: dict):
    """Apply the declared approach spawn using Native-style world calls."""
    check(config)
    options = [bp for bp in blueprint_library.filter("vehicle.*")
               if any(token in str(bp.id).lower() for token in
                      ("harley", "kawasaki", "yamaha", "vespa"))]
    if not options:
        raise ValueError("No reviewed motorcycle or moped blueprint")
    blueprint = sorted(options, key=lambda bp: bp.id)[0]
    blueprint.set_attribute("role_name", "motorcycle_484b_307_9b")
    transform = carla.Transform(
        carla.Location(x=1.75, y=config["ego_spawn_y_m"], z=0.5),
        carla.Rotation(yaw=90))
    actor = world.try_spawn_actor(blueprint, transform)
    if actor is None:
        raise ValueError("Motorcycle spawn failed at declared approach")
    return actor


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output-dir")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=2000)
    args = parser.parse_args()
    config = json.loads((HERE / "config.json").read_text())
    if args.check:
        print(json.dumps(check(config), sort_keys=True))
    elif args.output_dir:
        from live_capture import capture
        print(json.dumps(capture(args.output_dir, args.host, args.port), sort_keys=True))
    else:
        parser.error("Specify --check or --output-dir")
