"""Independent saved-only comparison for the C111586 cycle contrast."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from turn_pair import SOURCE, measure


ASSIGNMENT = "training__C111586__NRS-484B-307-9b__motorcycle_or_moped_operator"
TWO = ASSIGNMENT + "__opposite_turn_after_two_cycles"
ONE = ASSIGNMENT + "__opposite_turn_after_one_cycle"


def _fixed(rows: list[dict], source_sha256: str) -> dict:
    if not rows or any(row.get("source_kind") != "native_observation" for row in rows):
        raise ValueError("Saved original Native row provenance absent")
    map_hashes = {row.get("source_map_sha256") for row in rows}
    actor_ids = {row.get("actor_id") for row in rows}
    blueprints = {row.get("blueprint_id") for row in rows}
    detector_ids = {row.get("detector_readback", {}).get("source_device_id") for row in rows}
    red_arrow = {(row.get("signal_states", {}).get("red"),
                  row.get("signal_states", {}).get("arrow")) for row in rows}
    if (map_hashes != {source_sha256} or len(actor_ids) != 1 or len(blueprints) != 1
            or detector_ids != {"504"} or red_arrow != {("red", "green")}):
        raise ValueError("Saved source map, actor, detector or governing signal differs")
    return {"map_sha256": source_sha256, "blueprint_id": blueprints.pop(),
            "detector_source_id": "504", "red_arrow": ["red", "green"]}


def compare(two_rows: list[dict], one_rows: list[dict],
            two_meta: dict, one_meta: dict, map_bytes: bytes) -> dict:
    if map_bytes != SOURCE.read_bytes():
        raise ValueError("Comparison binds another authored turn map")
    if (two_meta.get("case_id") != TWO or one_meta.get("case_id") != ONE
            or not two_meta.get("capture_id") or not one_meta.get("capture_id")
            or two_meta["capture_id"] == one_meta["capture_id"]):
        raise ValueError("Two distinct exact capture identities required")
    camera = two_meta.get("camera_plan_sha256")
    if (not isinstance(camera, str) or len(camera) != 64
            or one_meta.get("camera_plan_sha256") != camera):
        raise ValueError("Controlled cases changed the four-camera plan")
    source_hash = hashlib.sha256(map_bytes).hexdigest()
    fixed_two = _fixed(two_rows, source_hash)
    fixed_one = _fixed(one_rows, source_hash)
    if fixed_two != fixed_one:
        raise ValueError("Controlled cases changed source map, actor, detector or signal")
    two = measure(two_rows, 2, map_bytes)
    one = measure(one_rows, 1, map_bytes)
    if not two["entry_frame"] > one["entry_frame"]:
        raise ValueError("Two-cycle case did not enter after one-cycle contrast")
    return {"format": "c111586-turn-comparison-v1",
            "comparison_id": ASSIGNMENT + "__cycle_comparison",
            "case_ids": [TWO, ONE], "capture_ids": [two_meta["capture_id"], one_meta["capture_id"]],
            "fixed": {**fixed_two, "camera_plan_sha256": camera},
            "deliberate_difference": "measured complete cycles before turn: two versus one",
            "two_cycle_measurement": two, "one_cycle_measurement": one,
            "software_comparison_passed": True,
            "physical_completion_claimed": False, "legal_verdict_claimed": False}


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--two-rows", type=Path, required=True)
    parser.add_argument("--one-rows", type=Path, required=True)
    parser.add_argument("--two-meta", type=Path, required=True)
    parser.add_argument("--one-meta", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(read_rows(args.two_rows), read_rows(args.one_rows),
                     json.loads(args.two_meta.read_text()), json.loads(args.one_meta.read_text()),
                     SOURCE.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"comparison_id": result["comparison_id"],
                      "software_comparison_passed": True}, sort_keys=True))
