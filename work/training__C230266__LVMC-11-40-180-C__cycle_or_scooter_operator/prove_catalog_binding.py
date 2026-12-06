#!/usr/bin/env python3
"""Check direct catalog grounding and reviewed supplemental bindings."""

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "inputs/coverage/candidate-cells.json"
OUTPUT = Path(__file__).with_name("catalog-binding-proof.json")
REVIEWED = ROOT / "work/_shared/branch-coverage.json"
ACTOR = "cycle_or_scooter_operator"
LAWS = ("LVMC-11-40-180-A", "LVMC-11-40-180-C")
SET = "full-train"


def eligible(cell, law):
    return (
        ACTOR in cell.get("candidate_ego_parties", ())
        and SET in cell.get("allocated_sets", ())
        and law in cell.get("source_laws", ())
        and law in (cell.get("grounding_by_party") or {}).get(ACTOR, ())
    )


def exercise_guard():
    base = {
        "cell_id": "synthetic-guard-case",
        "candidate_ego_parties": [ACTOR],
        "allocated_sets": [SET],
        "source_laws": [LAWS[0]],
        "grounding_by_party": {ACTOR: [LAWS[0]]},
        "provenance": {"annotation_refs": [LAWS[0]]},
    }
    assert eligible(base, LAWS[0])
    for key, value in (
        ("candidate_ego_parties", ["motor_vehicle_driver"]),
        ("allocated_sets", ["test"]),
        ("source_laws", []),
        ("grounding_by_party", {ACTOR: []}),
    ):
        changed = dict(base, **{key: value})
        assert not eligible(changed, LAWS[0]), key
    annotation_only = dict(base, source_laws=[], grounding_by_party={})
    assert not eligible(annotation_only, LAWS[0])
    assert not eligible(base, LAWS[1])
    return 7


def main():
    guard_cases = exercise_guard()
    raw = CATALOG.read_bytes()
    catalog = json.loads(raw)
    rows = []
    for law in LAWS:
        mentioned = [
            c for c in catalog["cells"]
            if law in (c.get("provenance") or {}).get("annotation_refs", ())
            and ACTOR in c.get("candidate_ego_parties", ())
            and SET in c.get("allocated_sets", ())
        ]
        grounded = [c["cell_id"] for c in catalog["cells"] if eligible(c, law)]
        rows.append({
            "law": law,
            "annotation_actor_set_mentions": len(mentioned),
            "eligible_source_grounded_cells": grounded,
        })
    reviewed_raw = REVIEWED.read_bytes()
    reviewed = json.loads(reviewed_raw)["additional_bindings"]
    matching_reviewed = [
        row for row in reviewed
        if any(f"__{law}__{ACTOR}" in row.get("original_assignment_id", "") for law in LAWS)
    ]
    proof = {
        "catalog": "inputs/coverage/candidate-cells.json",
        "catalog_sha256": hashlib.sha256(raw).hexdigest(),
        "catalog_cell_count": len(catalog["cells"]),
        "actor": ACTOR,
        "allocated_set": SET,
        "guard_cases_passed": guard_cases,
        "bindings": rows,
        "reviewed_additional_bindings_sha256": hashlib.sha256(reviewed_raw).hexdigest(),
        "reviewed_additional_bindings_count": len(reviewed),
        "reviewed_matching_bindings": matching_reviewed,
        "binding_eligibility_claimed": any(r["eligible_source_grounded_cells"] for r in rows) or bool(matching_reviewed),
        "physical_acceptance_claimed": False,
    }
    OUTPUT.write_text(json.dumps(proof, sort_keys=True) + "\n")
    print(json.dumps(proof, sort_keys=True))


if __name__ == "__main__":
    main()
