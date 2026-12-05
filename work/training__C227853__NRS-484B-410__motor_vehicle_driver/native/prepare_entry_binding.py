"""Prepare a source-bound supplemental highway-entry assignment draft."""
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
OWNER = HERE.parent
REPO = HERE.parents[2]
ORIGINAL_ID = "training__C227853__NRS-484B-410__motor_vehicle_driver"
NEW_ID = "training__C177626__NRS-484B-410__motor_vehicle_driver"
CELL_ID = "C177626"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def eligible(cell):
    return (
        cell["cell_id"] == CELL_ID
        and cell["maneuver"] == "enter_road"
        and "motor_vehicle_driver" in cell["candidate_ego_parties"]
        and not {"full-test", "demo-test", "held-out"}.intersection(cell["allocated_sets"])
    )


def prepare():
    original_path = REPO / "inputs" / ORIGINAL_ID / "assignment.json"
    catalog_path = REPO / "inputs/coverage/candidate-cells.json"
    original = json.loads(original_path.read_text())
    catalog = json.loads(catalog_path.read_text())
    matches = [cell for cell in catalog["cells"] if cell["cell_id"] == CELL_ID]
    assert len(matches) == 1
    cell = matches[0]
    assert eligible(cell)
    assert not eligible(dict(cell, candidate_ego_parties=[]))
    assert not eligible(dict(cell, allocated_sets=["full-test"]))
    assert original["assignment_id"] == ORIGINAL_ID
    assert original["role"] == "training"
    assert original["law_id"] == "NRS-484B-410"
    assert original["actor"] == "motor_vehicle_driver"
    assert original["cell"]["maneuver"] == "depart_parked"

    draft = dict(original)
    draft["assignment_id"] = NEW_ID
    draft["cell_id"] = CELL_ID
    draft["cell"] = cell
    draft.pop("local_snapshot", None)
    draft["branches"] = [{
        "law_id": original["law_id"],
        "cell_id": CELL_ID,
        "actor": original["actor"],
        "requirement": original["law_id"],
        "branch": "Enter highway from outside the roadway after yielding to approaching traffic",
        "source": str(original_path.relative_to(REPO)),
        "source_sha256": sha(original_path),
        "coverage_status": "pending_review",
        "recording_ids": [],
        "law_partition": "training",
        "scenario_partition": "training",
    }]
    draft["objective"] = (
        "Prepare source-grounded NRS-484B-410 off-highway entry comparison "
        "at C177626 for motor_vehicle_driver, preserving the original training role."
    )
    draft["remaining_requirement"] = (
        "Construct and prove entry from a private road or driveway after yielding "
        "to approaching highway traffic, with original Native source acceptance pending."
    )
    draft_path = OWNER / "supplemental-entry-assignment-draft.json"
    draft_path.write_text(json.dumps(draft, indent=2, ensure_ascii=False) + "\n")
    proof = {
        "format": "nrs-484b-410-supplemental-entry-draft-v1",
        "original_assignment": str(original_path.relative_to(REPO)),
        "original_assignment_sha256": sha(original_path),
        "candidate_catalog": str(catalog_path.relative_to(REPO)),
        "candidate_catalog_sha256": sha(catalog_path),
        "draft": str(draft_path.relative_to(REPO)),
        "draft_sha256": sha(draft_path),
        "cell_id": CELL_ID,
        "eligible_for_training": True,
        "negative_mutations_rejected": ["actor_removed", "test_set_allocation"],
        "registered_additional_binding": False,
        "selected_entry_cases_proven": False,
    }
    proof_path = OWNER / "supplemental-entry-binding-proof.json"
    proof_path.write_text(json.dumps(proof, indent=2) + "\n")
    return proof


if __name__ == "__main__":
    print(json.dumps(prepare(), sort_keys=True))
