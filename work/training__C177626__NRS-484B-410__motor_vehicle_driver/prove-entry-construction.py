"""Check exact source, case and fallback bindings for the entry draft."""
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> dict:
    assignment = json.loads((HERE / "assignment.json").read_text())
    plan = json.loads((HERE / "case-plan.json").read_text())
    manifest = json.loads((HERE / "draft-execution-manifest.json").read_text())
    assert assignment["assignment_id"] == plan["assignment_id"] == manifest["assignment_id"] == HERE.name
    assert assignment["cell"]["cell_id"] == plan["cell_id"] == "C177626"
    assert assignment["cell"]["maneuver"] == "enter_road"
    assert assignment["supplemental_binding"]["original_assignment_id"] == "training__C227853__NRS-484B-410__motor_vehicle_driver"
    assert len(plan["cases"]) == len(manifest["cases"]) == 2
    expected = {case["case_id"] for case in plan["cases"]}
    checked = []
    for entry in manifest["cases"]:
        case_id = entry["case_id"]
        assert case_id in expected
        rows = [("primary", entry)] + [(item["id"], item) for item in entry["candidates"]]
        assert [name for name, _ in rows] == ["primary", "fallback1", "fallback2", "fallback3"]
        profiles = []
        for name, row in rows:
            path = HERE / row["construction"]
            assert digest(path) == row["construction_sha256"]
            bundle = json.loads(path.read_text())
            config = json.loads(next(item["content"] for item in bundle["files"]
                                     if item["path"] == "config.json"))
            assert bundle["case_id"] == config["case_id"] == case_id
            assert bundle["cell_id"] == config["cell_id"] == "C177626"
            assert config["candidate_id"] == name
            assert config["frame_count"] == 600 and config["frame_rate_hz"] == 20
            assert len(config["camera_views"]) == 4
            assert config["original_native_observed"] is False
            assert config["legal_safety_cutoff_m"] is None
            assert row["offline"]["construction_sha256"] == digest(path)
            assert digest(HERE / row["offline"]["log"]) == row["offline"]["log_sha256"]
            profiles.append((config["steering_gain"], config["entry_speed_scale"],
                             config["survey_offset_x_m"]))
            checked.append(case_id + ":" + name)
        assert len(set(profiles)) == 4
    result = {"format": "entry-construction-proof-v1", "assignment_id": HERE.name,
              "selected_cases": sorted(expected), "checked_candidates": checked,
              "candidate_count": len(checked),
              "assignment_sha256": digest(HERE / "assignment.json"),
              "case_plan_sha256": digest(HERE / "case-plan.json"),
              "draft_manifest_sha256": digest(HERE / "draft-execution-manifest.json"),
              "original_native_observed": False,
              "legal_safety_claimed": False, "passed": True}
    path = HERE / "entry-construction-proof.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True))
