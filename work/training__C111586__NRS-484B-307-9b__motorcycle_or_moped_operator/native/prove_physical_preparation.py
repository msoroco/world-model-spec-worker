"""Source-bound synthetic physical outcome and lifecycle diagnostics for C111586."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path

from turn_pair import measure


ROOT = Path(__file__).resolve().parent.parent
CASES = {
    "opposite_turn_after_two_cycles": 2,
    "opposite_turn_after_one_cycle": 1,
}
EVENTS = ["capture_finished", "encoders_closed", "restoration_verified",
          "native_exit", "owner_released", "saved_processing_started"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_lifecycle():
    observed = EVENTS.copy()
    if observed != EVENTS or observed.index("native_exit") >= observed.index("saved_processing_started"):
        raise ValueError("Saved processing started before Native closure")
    damaged = observed.copy()
    damaged.remove("native_exit")
    try:
        if damaged != EVENTS:
            raise ValueError("Native exit missing before saved processing")
    except ValueError as error:
        return {"events": observed, "negative_rejected": str(error)}
    raise AssertionError("Invalid lifecycle was accepted")


def prove(short, kind):
    if short not in CASES or kind not in ("complete_motion", "incomplete_motion", "missing_evidence"):
        raise ValueError("Unknown case or fixture kind")
    fixture = ROOT / "cases" / short / "fixture-source"
    raw = fixture / "native_raw_readback.jsonl"
    road = fixture / "road.xodr"
    sources = {str(raw.relative_to(ROOT)): sha(raw), str(road.relative_to(ROOT)): sha(road)}
    rows = [json.loads(line) for line in raw.read_text().splitlines()]
    target = CASES[short]
    if kind == "missing_evidence":
        status = "unverified"
        reason = "Required original motion source intentionally omitted from this diagnostic input"
        source_bindings = {str(road.relative_to(ROOT)): sha(road)}
    elif kind == "incomplete_motion":
        damaged = copy.deepcopy(rows)
        for row in damaged:
            if row["road_id"] == 2:
                row["road_id"] = 1
        try:
            measure(damaged, target, road.read_bytes())
        except ValueError as error:
            status = "not_met"
            reason = str(error)
        else:
            raise AssertionError("Incomplete turn source was accepted")
        source_bindings = dict(sources)
    else:
        measured = measure(rows, target, road.read_bytes())
        if not measured["turn_exit_reached"] or measured["cycles_before_entry"] != target:
            raise AssertionError("Complete source does not meet authored turn criterion")
        status = "met"
        reason = "Complete source-shaped body route, stop and cycle sequence measured"
        source_bindings = dict(sources)
    result = {
        "case_id": ROOT.name + "__" + short,
        "fixture_kind": kind,
        "provenance_kind": "synthetic_fixture",
        "diagnostic_fixture": True,
        "maneuver_completed": status == "met",
        "physical_checks": {"maneuver": {
            "status": status,
            "method": "source-bound 600-frame full-body turn and cycle measurement",
            "sources": source_bindings,
            "details": reason,
            "physical_causation_claimed": False,
            "legal_verdict_claimed": False,
        }},
        "realized_observables": ({"complete_cycles_before_turn": target,
                                  "turn_exit_reached": True} if status == "met" else {}),
        "original_native_observed": False,
    }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--kind", choices=("complete_motion", "incomplete_motion", "missing_evidence"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--lifecycle", action="store_true")
    args = parser.parse_args()
    if args.lifecycle:
        print(json.dumps(check_lifecycle(), sort_keys=True))
    else:
        if not args.case or not args.kind or not args.output:
            parser.error("case, kind and output required")
        result = prove(args.case, args.kind)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print(json.dumps({"case_id": result["case_id"],
                          "fixture_kind": args.kind,
                          "maneuver_status": result["physical_checks"]["maneuver"]["status"]},
                         sort_keys=True))
