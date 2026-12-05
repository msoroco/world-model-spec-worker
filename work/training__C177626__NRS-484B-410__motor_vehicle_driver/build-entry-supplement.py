"""Materialize the reviewed C177626 entry branch from C227853 CPU work.

This is a source-bound construction draft. It does not assert original Native
capture, Nevada highway status, or a legal safety determination.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ORIGINAL = REPO / "work/training__C227853__NRS-484B-410__motor_vehicle_driver"
AID = HERE.name
CONDITIONS = ("ample_observed_gap", "close_observed_gap")
CANDIDATES = ("primary", "fallback1", "fallback2", "fallback3")
NATIVE_FILES = (
    "entry_construction.py", "entry_geometry.py", "entry_controller.py",
    "entry_native_core.py", "entry_native_runner.py", "entry_capture_audit.py",
    "entry_capture_media_audit.py", "entry_media_audit.py", "entry_boundary.py",
    "entry_saved_measure.py", "finalize.py",
    "bridge_entry_source.py",
)


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write(path: Path, value: object) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    return digest(path)


def source(path: Path) -> dict:
    return {"path": str(path.relative_to(REPO)), "sha256": digest(path)}


def build() -> dict:
    assignment = json.loads((ORIGINAL / "supplemental-entry-assignment-draft.json").read_text())
    assert assignment["assignment_id"] == AID
    assert assignment["cell"]["maneuver"] == "enter_road"
    assert assignment["cell"]["actor_status"] == "compatible"
    assignment["supplemental_binding"] = {
        "original_assignment_id": ORIGINAL.name,
        "original_cell_incompatibility": "C227853 is depart_parked and cannot enact entry from outside the highway.",
        "binding_reason": "Current candidate catalog C177626 is a paved_road enter_road cell compatible with motor_vehicle_driver; preserve the original full-train role and keep road-status and safety claims pending source review.",
    }
    write(HERE / "assignment.json", assignment)
    law = assignment["law"]
    law_text = law["text"]
    law_sha = sha256(law_text.encode()).hexdigest()
    ids = [AID + "__" + condition for condition in CONDITIONS]
    cases = [{"case_id": case_id, "target_law_id": law["id"],
              "target_type": "delivery", "requested_not_measured": True,
              "physical_target": condition}
             for case_id, condition in zip(ids, CONDITIONS)]
    plan = {
        "assignment_id": AID, "law_id": law["id"], "cell_id": "C177626",
        "actor": "motor_vehicle_driver",
        "selected_branch": "Enter highway from outside the roadway after yielding to approaching traffic",
        "cases": cases,
        "comparisons": [{
            "comparison_id": AID + "__entry_gap",
            "case_ids": ids,
            "fixed_conditions": [
                "same authored private-way approach and highway geometry",
                "same motor vehicle, two approaching vehicles, four cameras and 600 frames at 20 Hz",
            ],
            "deliberate_differences": ["requested approaching-traffic starting positions"],
            "measured_question": "Was a source-reviewed safety condition established before first movement and maintained through entry?",
        }],
        "observations": [{"name": name, "mandatory": True, "reason": reason}
                         for name, reason in (
            ("ego_initial_status", "private-way origin before movement"),
            ("highway_boundary", "Nevada public-highway status and exact crossing boundary"),
            ("approaching_traffic", "original two-body motion and occupancy"),
            ("pre_movement_review", "independent source review before first ego movement"),
            ("ego_entry_trajectory", "original body trajectory through highway entry"),
            ("four_camera_join", "four source videos joined to all 600 Native frames"),
        )],
        "sources": [source(REPO / "inputs/coverage/candidate-cells.json"),
                    source(REPO / "inputs" / ORIGINAL.name / "assignment.json"),
                    source(HERE / "assignment.json")],
        "existing_evidence": [source(ORIGINAL / "native/entry_construction.py"),
                              source(ORIGINAL / "native/entry_native_runner.py"),
                              source(ORIGINAL / "native/entry_capture_audit.py")],
        "runtime_uncertainties": [
            "Original Native motion, Nevada public-highway designation, the legal boundary, four camera pixels and independent safety finding require local source review."
        ],
        "source_law": {"source": law["source"], "text": law_text, "sha256": law_sha},
        "requirement_dispositions": [{
            "requirement": name, "source": law["source"],
            "branch": "enter upon a highway unless and until such movement can be made with safety",
            "status": "selected_required", "case_ids": ids,
            "evidence_or_gap": "Source-bound CPU plan; original Native and independent legal/context review pending."
        } for name in (
            "Vehicle begins outside and enters a Nevada public highway",
            "Safety condition is established before first movement",
            "Approaching traffic and ego remain safe through entry",
            "Parking-prohibition exception is reviewed for applicability",
        )],
        "camera_plan": {"profile": "overview1080-capability", "duration_s": 30,
                        "rate_hz": 20, "frames": 600,
                        "composition": "synchronized_four_view_primary",
                        "coverage": [{"view": view, "interval": "all 600 frames"}
                                     for view in ("overview", "approach", "reference_corner", "driver_reference")]},
    }
    write(HERE / "case-plan.json", plan)

    for name in NATIVE_FILES:
        target = HERE / "native" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes((ORIGINAL / "native" / name).read_bytes())

    recording = {
        "channels": [{"name": name, "unit": "structured", "sampling_rate_hz": 20,
                      "method": "original source joined entry observation",
                      "time_window": "600 original Native frames",
                      "reference_frame": "reviewed private way and public-highway boundary",
                      "uncertainty": "50 ms sampling; original road-status and safety review pending",
                      "source": "channels/" + name + ".jsonl"}
                     for name in ("ego_initial_status", "highway_boundary",
                                  "approaching_traffic", "pre_movement_review",
                                  "ego_entry_trajectory", "four_camera_join")],
        "context_inputs": [],
        "limitations": ["Authored geometry and synthetic CPU evidence do not establish Nevada highway status, Native motion or legal safety."],
    }
    proposals = {
        "cell_id": "C177626", "actor": "motor_vehicle_driver",
        "status": "draft", "sweep_specs": [], "sweeps_expanded": True,
        "cases": [{"case_id": AID + "__baseline", "target_law_id": None,
                   "target_type": "baseline",
                   "rationale": "Record the authored private-way and highway setting before selecting an entry-gap probe.",
                   "variable_assignments": {},
                   "unresolved_judgment_calls": ["Nevada public highway", "with safety"],
                   "recording_description": recording}] + [
            {"case_id": case_id, "target_law_id": law["id"],
             "target_type": "boundary_probe",
             "rationale": "Request a measured entry under the " + condition + " traffic origin; the legal safety conclusion remains source review.",
             "variable_assignments": {"traffic_origin": {"kind": "world_setup",
                                                    "value": condition}},
             "unresolved_judgment_calls": ["Nevada public highway", "with safety"],
             "paired_probe_id": "entry_observed_gap_pair",
             "deliberate_differences": ["traffic_origin"],
             "probe": {"primary_variable": "measured entry event and observed traffic gap",
                       "comparison_or_standard": "separate independent pre-movement safety review",
                       "target_value_or_branch": condition},
             "recording_description": recording}
            for case_id, condition in zip(ids, CONDITIONS)]}
    write(HERE / "proposals/cases.json", proposals)
    manifest = {
        "format": "worker-execution-manifest", "assignment_id": AID,
        "runtime_manifest_sha256": digest(REPO / "runtime/SOURCE-MANIFEST.json"),
        "status": "draft_cpu_construction_unproved", "cases": [],
    }
    for condition in CONDITIONS:
        case_id = AID + "__" + condition
        entry = {"case_id": case_id, "kind": "delivery",
                 "candidate_risk": {"status": "physical",
                     "reason": "Original roadway designation, source cameras, vehicle path and independent safety review pending."},
                 "candidates": []}
        measurements = ("entry_boundary_event", "pre_movement_safety_review",
                        "highway_context", "parking_exception_context")
        source_files = ("private-entry-actors.jsonl", "entry-camera-frames.jsonl",
                        "private-entry-review.json", "entry-boundary-manifest.json",
                        "private-origin-source.txt", "public-highway-source.txt",
                        "boundary.json", "pre-movement-review.json")
        contract = {
            "format": "worker-measurement-contract", "case_id": case_id,
            "requirements": [{"disposition_index": index,
                              "requirement": disposition["requirement"],
                              "source": disposition["source"],
                              "output_key": measurements[index],
                              "method": measurements[index],
                              "value_type": "object",
                              "kind": "measured" if index < 2 else "sourced_context",
                              "inputs": list(source_files)}
                             for index, disposition in enumerate(plan["requirement_dispositions"])],
            "negative": {"remove": ["public-highway-source.txt"],
                         "error_contains": "Missing required source: public-highway-source.txt"},
        }
        contract_path = HERE / "draft-exact" / condition / "measurement-contract.json"
        write(contract_path, contract)
        entry["measurement_contract"] = str(contract_path.relative_to(HERE))
        entry["measurement_procedure"] = {"entrypoint": "native/finalize.py"}
        recipe_path = HERE / ("diagnostic-" + condition + "-recipe.json")
        if recipe_path.is_file():
            entry["fixture_recipe"] = str(recipe_path.relative_to(REPO))
        entry["native_handoff"] = {"python_env_var": "CARLA_PYTHON",
                                   "host_env_var": "CARLA_HOST",
                                   "port_env_var": "CARLA_PORT"}
        for candidate in CANDIDATES:
            config = json.loads((ORIGINAL / "entry-construction-draft" /
                                 f"{condition}-{candidate}.json").read_text())
            assert config["case_id"] == case_id
            config["selected_case_id"] = case_id
            config["supported_case_ids"] = ids
            config["source_packets"] = []
            config["case"] = {"case_id": case_id}
            config["recording_description"] = recording
            config["rate_hz"] = 20
            config["physical_completion"] = {
                "criterion": "travel_progress", "minimum_progress_m": 20,
                "completion_goal_method": "Engineering route progress from original positions; no statutory cutoff.",
            }
            runner = '''"""Exact C177626 candidate entrypoint."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent / "native"))
from entry_native_runner import check, execute

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    config = json.loads(Path("config.json").read_text())
    condition = config["case_id"].rsplit("__", 1)[-1]
    candidate = config["candidate_id"]
    if args.check:
        print(json.dumps(check(condition, candidate), allow_nan=False))
    else:
        if args.output_dir is None or args.host is None or args.port is None:
            raise ValueError("explicit owned Native endpoint and output required")
        execute(condition, candidate, args.output_dir, args.host, args.port)

if __name__ == "__main__":
    main()
'''
            test = '''import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path.cwd() / "native"))
from entry_native_runner import check

class BundleTest(unittest.TestCase):
    def test_exact_entry_capture_contract(self):
        config = json.loads(Path("config.json").read_text())
        condition = config["case_id"].rsplit("__", 1)[-1]
        result = check(condition, config["candidate_id"])
        self.assertEqual(result["frame_count"], 600)
        self.assertEqual(len(result["camera_views"]), 4)
        self.assertFalse(result["native_original_observed"])
        self.assertFalse(result["legal_safety_claimed"])

if __name__ == "__main__":
    unittest.main()
'''
            files = [{"path": "runner.py", "content": runner},
                     {"path": "tests/test_bundle.py", "content": test},
                     {"path": "config.json", "content": json.dumps(config, indent=2) + "\n"}]
            files.extend({"path": "native/" + name,
                          "content": (HERE / "native" / name).read_text()}
                         for name in NATIVE_FILES)
            bundle = {
                "case_id": case_id, "law_id": law["id"], "cell_id": "C177626",
                "actor": "motor_vehicle_driver", "entrypoint": "runner.py",
                "files": files, "recording_description": recording,
                "measurement_plan": {"entrypoint": "native/finalize.py",
                                     "required_sources": ["overview", "approach", "reference_corner", "driver_reference"]},
                "static_checks": ["authored entry route", "600 frames at 20 Hz", "four source cameras"],
                "termination_rules": ["600 frames", "destroy actors and restore world"],
                "status": "draft_cpu_construction_unproved",
            }
            path = HERE / "draft-exact" / condition / candidate / "construction.json"
            binding = {"construction": str(path.relative_to(HERE)),
                       "construction_sha256": write(path, bundle)}
            if candidate == "primary":
                entry.update(binding)
            else:
                entry["candidates"].append({
                    "id": candidate, **binding,
                    "trigger": {"source": "original trace.jsonl, actor-poses.jsonl and source videos",
                                "failure_condition": config["failure_trigger"]},
                    "changed_knobs": [candidate + " exact controller or camera parameter"],
                })
        manifest["cases"].append(entry)
    write(HERE / "draft-execution-manifest.json", manifest)
    return {"assignment_id": AID, "cases": len(cases),
            "candidates": len(cases) * len(CANDIDATES),
            "assignment_sha256": digest(HERE / "assignment.json"),
            "plan_sha256": digest(HERE / "case-plan.json"),
            "draft_manifest_sha256": digest(HERE / "draft-execution-manifest.json")}


if __name__ == "__main__":
    print(json.dumps(build(), sort_keys=True))
