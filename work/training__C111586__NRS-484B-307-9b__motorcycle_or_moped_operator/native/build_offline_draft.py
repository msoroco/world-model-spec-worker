"""Build eight exact source-hashed C111586 offline construction drafts."""
import hashlib
import json
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
ASSIGNMENT = PACKAGE.name
NATIVE = PACKAGE / "native"
CASES = ("opposite_turn_after_two_cycles", "opposite_turn_after_one_cycle")
SPAWNS = {"primary": -30, "fallback1": -28,
          "fallback2": -32, "fallback3": -26}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save(path: Path, data: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    return sha(path.read_bytes())


def build() -> dict:
    map_bytes = (NATIVE / "authored-right-turn.xodr").read_bytes()
    source_files = {
        "runner.py": "offline_runner.py",
        "live_capture.py": "live_capture.py",
        "saved_turn.py": "saved_turn.py",
        "finalize_turn.py": "finalize_turn.py",
        "prove_live_capture.py": "prove_live_capture.py",
        "prove_turn_source.py": "prove_turn_source.py",
        "turn_pair.py": "turn_pair.py",
        "prove_turn_pair.py": "prove_turn_pair.py",
        "turn_readback.py": "turn_readback.py",
        "prove_turn_readback.py": "prove_turn_readback.py",
        "turn_drive.py": "turn_drive.py",
        "prove_turn_drive.py": "prove_turn_drive.py",
        "authored-right-turn.xodr": "authored-right-turn.xodr",
        "tests/test_offline_case.py": "test_offline_case.py",
    }
    static_files = [{"path": out,
                     "source": str((NATIVE / src).relative_to(ROOT)),
                     "content": (NATIVE / src).read_text()}
                    for out, src in source_files.items()]
    recording = {"channels": [
        {"name": name, "unit": "structured", "sampling_rate_hz": 20,
         "method": "original Native frame and body readback; source-shaped CPU diagnostic only",
         "time_window": "entire 30 s / 600-frame attempt",
         "reference_frame": "original Native frame identity",
         "uncertainty": "physical acquisition unverified"}
        for name in ("ego_body_pose", "signal_phase_readback", "detector_request",
                     "participant_body_pose", "frame_join")],
        "context_inputs": [],
        "limitations": ["Original Native acquisition and four-camera pixels remain unverified"]}
    manifest = {"format": "worker-execution-manifest", "assignment_id": ASSIGNMENT,
                "runtime_manifest_sha256": sha((ROOT / "runtime/SOURCE-MANIFEST.json").read_bytes()),
                "status": "offline_draft_not_selected", "cases": []}
    for short in CASES:
        case_id = ASSIGNMENT + "__" + short
        count = 2 if "two" in short else 1
        entries = {}
        for candidate, spawn in SPAWNS.items():
            config = {"assignment_id": ASSIGNMENT, "case_id": case_id,
                      "selected_case_id": case_id, "case": {"case_id": case_id},
                      "law_id": "NRS-484B-307-9b", "cell_id": "C111586",
                      "actor": "motorcycle_or_moped_operator", "candidate_id": candidate,
                      "ego_spawn_y_m": spawn, "target_cycles": count,
                      "rate_hz": 20, "duration_s": 30,
                      "map_sha256": sha(map_bytes), "required_atoms": [], "source_packets": [],
                      "recording_description": recording,
                      "cameras": [{"name": name, "width": width, "height": height}
                                  for name, width, height in (("overview", 1920, 1080),
                                      ("approach", 1280, 720), ("reference_corner", 1280, 720),
                                      ("driver_reference", 1280, 720))]}
            construction = {"case_id": case_id, "law_id": config["law_id"],
                            "cell_id": config["cell_id"], "actor": config["actor"],
                            "recording_description": recording, "entrypoint": "runner.py",
                            "status": "offline_draft_not_selected",
                            "files": static_files + [{"path": "config.json",
                                                      "content": json.dumps(config, indent=2, sort_keys=True) + "\n"}]}
            rel = f"cases/{short}/{candidate}-construction.json"
            digest = save(PACKAGE / rel, construction)
            entries[candidate] = {"id": candidate, "construction": rel,
                                  "construction_sha256": digest}
        selected = {"case_id": case_id, "kind": "delivery", **entries["primary"],
                    "fixture_recipe": f"work/{ASSIGNMENT}/cases/{short}/fixture-recipe.json",
                    "measurement_contract": f"cases/{short}/measurement-contract.json",
                    "measurement_procedure": {"entrypoint": "finalize_turn.py"},
                    "native_handoff": {"python_env_var": "CARLA_PYTHON",
                                       "host_env_var": "CARLA_HOST",
                                       "port_env_var": "CARLA_PORT"},
                    "candidate_risk": {"status": "physical",
                        "reason": "Original motorcycle approach may not stop and complete the sourced turn within 600 frames"},
                    "candidates": []}
        for candidate in ("fallback1", "fallback2", "fallback3"):
            item = entries[candidate]
            selected["candidates"].append({**item,
                "trigger": {"source": "original Native full-body approach and stop-reference readback",
                            "metric": "stopping and safe entry progress within 600 frames",
                            "failure_condition": "earlier approach spawn cannot realize a complete safe stop and turn"},
                "changed_knobs": [f"approach spawn y -30 m to {SPAWNS[candidate]} m; same turn cell, case, actor, cameras and duration"]})
        manifest["cases"].append(selected)
    save(PACKAGE / "draft-offline-manifest.json", manifest)
    return {"cases": len(manifest["cases"]), "constructions": len(CASES) * len(SPAWNS),
            "manifest_sha256": sha((PACKAGE / "draft-offline-manifest.json").read_bytes())}


if __name__ == "__main__":
    print(json.dumps(build(), sort_keys=True))
