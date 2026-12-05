"""Compare two independently reviewed original C111586 Native attempts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from turn_comparison import ONE, TWO, compare, read_rows
from turn_pair import SOURCE


ROOT = Path(__file__).resolve().parent.parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def original(attempt, audit_path, case):
    attempt = Path(attempt).resolve()
    audit = read(audit_path)
    if (audit.get("case_id") != case or audit.get("candidate_id") not in
            ("primary", "fallback1", "fallback2", "fallback3")
            or audit.get("passed") is not True
            or audit.get("original_native_verified") is not True
            or audit.get("diagnostic_only") is not False
            or not all(audit.get("checks", {}).values())):
        raise ValueError("Original independently reviewed turn audit required")
    seal_path = attempt / "capture-seal.json"
    exit_path = attempt / "native-exit.json"
    if not seal_path.is_file() or not exit_path.is_file():
        raise ValueError("Original Native closure absent")
    seal, exit_record = read(seal_path), read(exit_path)
    if (seal.get("provenance_kind") != "native"
            or seal.get("diagnostic_fixture") is not False
            or exit_record.get("event") != "native_exit"
            or exit_record.get("capture_seal_sha256") != sha(seal_path)):
        raise ValueError("Original Native closure differs")
    raw = attempt / "native_raw_readback.jsonl"
    map_path = attempt / "authored-right-turn.xodr"
    if (not raw.is_file() or not map_path.is_file()
            or sha(raw) != audit.get("source_sha256", {}).get("native_raw_readback.jsonl")
            or sha(map_path) != sha(SOURCE)):
        raise ValueError("Original motion or authored map source changed")
    return read_rows(raw), {"case_id": case,
                            "capture_id": sha(seal_path),
                            "camera_plan_sha256": sha(ROOT / "camera-plan.json")}


def run(two_attempt, one_attempt, two_audit, one_audit, output):
    two_rows, two_meta = original(two_attempt, two_audit, TWO)
    one_rows, one_meta = original(one_attempt, one_audit, ONE)
    if Path(two_attempt).resolve() == Path(one_attempt).resolve():
        raise ValueError("Comparison requires distinct original attempts")
    result = compare(two_rows, one_rows, two_meta, one_meta, SOURCE.read_bytes())
    result["original_native_verified"] = True
    result["independent_audit_sha256"] = {"two": sha(two_audit), "one": sha(one_audit)}
    output = Path(output)
    if output.exists():
        raise ValueError("Retain prior original comparison audit")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("two-attempt", "one-attempt", "two-audit", "one-audit", "output"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    result = run(args.two_attempt, args.one_attempt, args.two_audit, args.one_audit, args.output)
    print(json.dumps({"comparison_id": result["comparison_id"],
                      "original_native_verified": True}, sort_keys=True))
