"""Test synthetic signed-turn motion and ownership order, without Native claims."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent
KINDS = ("complete_motion", "incomplete_motion", "missing_evidence", "lifecycle")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(number):
    path = ROOT / "diagnostic" / ("controlled_" + str(number)) / "native_samples.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if len(rows) != 600 or [row["native_frame"] for row in rows] != list(range(100, 700)):
        raise ValueError("Diagnostic Native frame source is incomplete")
    return rows, path


def motion(number, kind):
    rows, path = read(number if kind != "incomplete_motion" else 3 - number)
    sources = [{"path": path.relative_to(ROOT).as_posix(), "sha256": sha(path)}]
    if kind == "missing_evidence":
        return {"status": "unverified", "method": "source-joined Native pose and destination readback",
                "sources": sources, "reason": "Native pose source intentionally omitted from this test"}
    road_sequence = [rows[0]["native_road_id"]]
    for row in rows[1:]:
        if row["native_road_id"] != road_sequence[-1]:
            road_sequence.append(row["native_road_id"])
    start = rows[200]["native_heading_deg"]
    end = rows[560]["native_heading_deg"]
    change = (end - start + 180) % 360 - 180
    destination = rows[-1]["native_road_id"]
    complete = ((road_sequence == ([1, 11, 2] if number == 1 else [1, 12, 3]))
                and (abs(change) < 20 if number == 1 else -120 <= change <= -60))
    if complete != (kind == "complete_motion"):
        raise ValueError("Synthetic motion fixture does not test requested outcome")
    return {"status": "met" if complete else "not_met",
            "method": "600 diagnostic pose rows, signed heading change and destination-road sequence",
            "sources": sources, "heading_change_deg": change,
            "destination_road_id": destination, "observed_road_sequence": road_sequence,
            "original_pixel_review": "pending"}


def lifecycle():
    required = ["capture_finished", "encoders_closed", "restoration_verified",
                "native_exit", "owner_released", "saved_processing_started"]
    def valid(events):
        return events == required
    premature = required[:-2] + list(reversed(required[-2:]))
    if not valid(required) or valid(premature):
        raise ValueError("Lifecycle order test failed")
    return {"events": required, "premature_rejected": True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", type=int, choices=(1, 2), required=True)
    parser.add_argument("--kind", choices=KINDS, required=True)
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.kind == "lifecycle":
        print(json.dumps(lifecycle(), sort_keys=True))
        return
    if not args.output:
        parser.error("--output required")
    check = motion(args.case, args.kind)
    result = {"format": "c103714-synthetic-motion-fixture-v1",
              "case_id": ROOT.name + "__controlled_" + str(args.case),
              "provenance_kind": "synthetic_fixture", "diagnostic_fixture": True,
              "native_executed": False, "physical_acceptance_claimed": False,
              "legal_verdict_claimed": False,
              "physical_checks": {"maneuver": check},
              "maneuver_completed": check["status"] == "met",
              "realized_observables": {"signed_turn_motion": check} if check["status"] == "met" else {}}
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"case_id": result["case_id"], "kind": args.kind,
                      "status": check["status"], "result_sha256": sha(path)}, sort_keys=True))


if __name__ == "__main__":
    main()
