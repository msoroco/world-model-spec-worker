"""Compare source-bound straight stop-reference branches without a legal verdict."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from conditional_stop_variant_audit import audit


FIXED_RAW = ("blueprint_id", "signal_actor_ids", "signal_readback",
             "controller_cycle_count_from_readback", "other_participant_original_readback",
             "conservative_conflict_body_occupancy")
FIXED_REVIEW = ("governing_face", "other_device_prohibition_survey",
                "detector_request_observed", "detector_serviced_before_entry",
                "lawful_conflict_by_frame")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def compare(no_reference: Path, sign_only: Path, require_original: bool = True) -> dict:
    no_reference, sign_only = Path(no_reference), Path(sign_only)
    first = audit(no_reference, "no_reference", require_original=require_original)
    second = audit(sign_only, "sign_only", require_original=require_original)
    first_review = read(no_reference / "source-review.json")
    second_review = read(sign_only / "source-review.json")
    for field in FIXED_REVIEW:
        if first_review.get(field) != second_review.get(field):
            raise ValueError("Stop-reference comparison changed fixed review: " + field)
    a = rows(no_reference / "native_raw_readback.jsonl")
    b = rows(sign_only / "native_raw_readback.jsonl")
    for index, (left, right) in enumerate(zip(a, b)):
        if any(left.get(field) != right.get(field) for field in FIXED_RAW):
            raise ValueError("Stop-reference comparison changed fixed Native source at " + str(index))
        if (left.get("time_s") != right.get("time_s") or
                left.get("native_frame") != right.get("native_frame") or
                left.get("camera_native_frames") != right.get("camera_native_frames")):
            raise ValueError("Stop-reference comparison changed fixed timing or cameras")
    first_ref = read(no_reference / "map-import-survey.json")["road_reference"]
    second_ref = read(sign_only / "map-import-survey.json")["road_reference"]
    fixed_map = ("approach_road_id", "lane_id", "junction_entry_y_m",
                 "detector_center_x_m", "detector_y_m",
                 "detector_half_width_m", "detector_half_length_m")
    if any(first_ref.get(field) != second_ref.get(field) for field in fixed_map):
        raise ValueError("Stop-reference comparison changed fixed approach or detector")
    if (first_ref["stop_reference_y_m"] != first_ref["junction_entry_y_m"] or
            second_ref["stop_reference_y_m"] >= second_ref["junction_entry_y_m"] or
            first_ref["stop_reference_y_m"] == second_ref["stop_reference_y_m"]):
        raise ValueError("Stop-reference comparison lacks intended boundary difference")
    return {"format": "c111071-conditional-stop-comparison-v1",
            "branches": ["no_reference", "sign_only"],
            "fixed_source_checks": list(FIXED_RAW + FIXED_REVIEW + fixed_map),
            "deliberate_difference": "source-reviewed stop reference boundary",
            "stop_boundaries_m": [first_ref["stop_reference_y_m"],
                                  second_ref["stop_reference_y_m"]],
            "source_audits": [first, second],
            "diagnostic_only": not require_original,
            "original_native_verified": require_original,
            "physical_acceptance_claimed": False, "legal_verdict_claimed": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-reference", required=True, type=Path)
    parser.add_argument("--sign-only", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    value = compare(args.no_reference, args.sign_only)
    if args.output.exists():
        raise ValueError("Retain previous stop-reference comparison audit")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"passed": True, "audit_sha256": sha(args.output)}, sort_keys=True))


if __name__ == "__main__":
    main()
