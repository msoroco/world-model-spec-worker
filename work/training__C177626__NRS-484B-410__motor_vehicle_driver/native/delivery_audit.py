"""Independent source and saved-report consistency check for highway entry."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path


SOURCES = ("private-entry-actors.jsonl", "entry-camera-frames.jsonl",
           "private-entry-review.json", "entry-boundary-manifest.json",
           "private-origin-source.txt", "public-highway-source.txt",
           "boundary.json", "pre-movement-review.json")
MEASUREMENTS = ("entry_boundary_event", "pre_movement_safety_review",
                "highway_context", "parking_exception_context")


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def audit(root: Path, report: dict) -> dict:
    root = Path(root)
    config = json.loads((root / "config.json").read_text())
    facts = json.loads((root / "saved-entry-facts.json").read_text())
    marker = json.loads((root / "acquisition-provenance.json").read_text())
    case = config["case_id"]
    if report.get("format") != "worker-analysis-report-v1" or report.get("case_id") != case:
        raise ValueError("Entry audit report identity differs")
    if facts.get("source_case_id") != case or facts.get("frame_count") != 600 or not facts.get("passed"):
        raise ValueError("Entry audit source case, frame count or boundary event differs")
    if marker.get("provenance_kind") == "native" and marker.get("diagnostic_fixture") is False:
        from entry_media_audit import audit as audit_media
        audit_media(root, native_required=True)
        source_kind = "original_native"
    else:
        if marker.get("diagnostic_fixture") is not True:
            raise ValueError("Entry audit provenance unclassified")
        source_kind = "synthetic_fixture"
    sources = {name: digest(root / name) for name in SOURCES}
    measurements = report.get("measurements")
    if not isinstance(measurements, dict) or set(measurements) != set(MEASUREMENTS):
        raise ValueError("Entry audit measurements incomplete")
    for name, item in measurements.items():
        if item.get("method") != name or item.get("sources") != sources:
            raise ValueError("Entry audit source hashes differ: " + name)
    event = measurements["entry_boundary_event"]["value"]
    for field in ("first_movement_frame", "first_contact_frame", "first_highway_frame",
                  "source_case_id", "actor_source_sha256"):
        if event.get(field) != facts.get(field):
            raise ValueError("Entry audit measured event differs")
    review = measurements["pre_movement_safety_review"]["value"]
    if (review.get("review_conclusion") != facts.get("review_conclusion") or
            review.get("review_completed_native_frame") != facts.get("review_completed_native_frame") or
            review.get("legal_safety_decision_claimed") is not False):
        raise ValueError("Entry audit independent review differs")
    context = measurements["highway_context"]["value"]
    if (context.get("cited_state") != "Nevada" or
            context.get("cited_boundary_kind") != "private_to_public_highway" or
            context.get("independent_authority_verified") is not False):
        raise ValueError("Entry audit legal authority claim differs")
    return {"format": "c177626-entry-delivery-audit-v1", "case_id": case,
            "passed": True, "source_kind": source_kind,
            "entry_event": event, "legal_or_physical_acceptance_claimed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True)
    parser.add_argument("--attempt", required=True, type=Path)
    parser.add_argument("--analysis-report", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = json.loads((args.attempt / "config.json").read_text())
    if config.get("case_id") != args.case:
        raise ValueError("Entry audit selected another case")
    receipt = audit(args.attempt, json.loads(args.analysis_report.read_text()))
    if args.output:
        if args.output.exists():
            raise ValueError("Use a fresh entry audit output")
        args.output.write_text(json.dumps(receipt, indent=2) + "\n")
    else:
        print(json.dumps(receipt, sort_keys=True))
