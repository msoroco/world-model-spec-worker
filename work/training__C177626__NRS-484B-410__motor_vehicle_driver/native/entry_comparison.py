"""Compare two source-bound entry attempts without assigning a safety label."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def facts(root: Path, condition: str) -> dict:
    root = Path(root)
    config = json.loads((root / "config.json").read_text())
    measured = json.loads((root / "saved-entry-facts.json").read_text())
    first = json.loads((root / "private-entry-actors.jsonl").open().readline())
    if (not config["case_id"].endswith("__" + condition) or
            measured.get("source_case_id") != config["case_id"] or
            measured.get("actor_source_sha256") != digest(root / "private-entry-actors.jsonl") or
            measured.get("frame_count") != 600 or measured.get("passed") is not True or
            measured.get("legal_safety_decision_claimed") is not False):
        raise ValueError("Entry comparison source or event binding differs")
    sources = measured.get("cited_sources", {})
    for role, name in (("private_origin", "private-origin-source.txt"),
                       ("public_highway", "public-highway-source.txt"),
                       ("boundary", "boundary.json"),
                       ("pre_movement_review", "pre-movement-review.json")):
        if sources.get(role, {}).get("sha256") != digest(root / name):
            raise ValueError("Entry comparison cited source hash differs: " + role)
    first_x = first["actors"]["approach_1"]["center_xy_m"][0]
    return {"case_id": config["case_id"], "first_traffic_x_m": first_x,
            "entry_gap_m": measured["entry_body_envelope_gap_m"],
            "first_highway_frame": measured["first_highway_frame"],
            "sources": {role: sources[role]["sha256"] for role in sources}}


def compare(ample_root: Path, close_root: Path) -> dict:
    ample = facts(ample_root, "ample_observed_gap")
    close = facts(close_root, "close_observed_gap")
    fixed = ("boundary", "private_origin", "public_highway")
    if any(ample["sources"][name] != close["sources"][name] for name in fixed):
        raise ValueError("Entry comparison fixed cited context differs")
    if (ample["first_traffic_x_m"] != -110.0 or close["first_traffic_x_m"] != -45.0 or
            ample["entry_gap_m"] <= close["entry_gap_m"]):
        raise ValueError("Entry comparison physical coverage differs")
    return {"format": "c177626-entry-comparison-v1", "passed": True,
            "ample": ample, "close": close,
            "legal_safety_label": "unassessed", "physical_acceptance_claimed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ample", required=True, type=Path)
    parser.add_argument("--close", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = compare(args.ample, args.close)
    if args.output:
        if args.output.exists():
            raise ValueError("Use a fresh entry comparison output")
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    else:
        print(json.dumps(result, sort_keys=True))
