"""Bind eight passing public diagnostic compatibility receipts to draft candidates."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1]
MANIFEST = PACKAGE / "draft-offline-manifest.json"
CHECKS = {"selected_measurements", "negative_case_source", "lean_decoder",
          "final_decode", "native_validation", "actual_analysis"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def seal():
    manifest = json.loads(MANIFEST.read_text())
    records = []
    for case in manifest["cases"]:
        short = case["case_id"].rsplit("__", 1)[-1]
        case["acquisition"] = {
            name: {"entrypoint": "live_capture.py", "method": method,
                   "evidence": evidence}
            for name, method, evidence in (
                ("ego_body_pose", "capture", "native_raw_readback.jsonl"),
                ("signal_phase_readback", "signal_readback", "native_raw_readback.jsonl"),
                ("detector_request", "signal_readback", "native_raw_readback.jsonl"),
                ("participant_body_pose", "participant_bodies", "native_raw_readback.jsonl"),
                ("frame_join", "camera_join", "video_frames.jsonl"))}
        case["negative"] = {
            "log": f"cases/{short}/primary-negative-analysis.log"}
        recipe = PACKAGE / "cases" / short / "fixture-recipe.json"
        contract = PACKAGE / "cases" / short / "measurement-contract.json"
        for candidate in [case] + case["candidates"]:
            ident = candidate["id"]
            base = PACKAGE / "cases" / short
            receipt_path = base / f"{ident}-compatibility.json"
            log_path = base / f"{ident}-compatibility-analysis.log"
            negative_path = base / f"{ident}-negative-analysis.log"
            receipt = json.loads(receipt_path.read_text())
            if (receipt.get("format") != "worker-package-compatibility"
                    or receipt.get("passed") is not True
                    or receipt.get("case_id") != case["case_id"]
                    or receipt.get("candidate_id") != ident
                    or receipt.get("construction_sha256") != candidate["construction_sha256"]
                    or receipt.get("fixture_recipe_sha256") != sha(recipe)
                    or receipt.get("measurement_contract_sha256") != sha(contract)
                    or not CHECKS <= set(receipt.get("checks", []))
                    or receipt.get("log_sha256") != sha(log_path)
                    or receipt.get("negative_log_sha256") != sha(negative_path)):
                raise ValueError("Public compatibility receipt incomplete or stale: " + short + "/" + ident)
            candidate["compatibility"] = {
                "receipt": str(receipt_path.relative_to(PACKAGE)),
                "sha256": sha(receipt_path),
                "log": str(log_path.relative_to(PACKAGE)),
                "negative_log": str(negative_path.relative_to(PACKAGE))}
            records.append({"case_id": case["case_id"], "candidate_id": ident,
                            "construction_sha256": candidate["construction_sha256"],
                            "compatibility_sha256": sha(receipt_path)})
    write(MANIFEST, manifest)
    offline = PACKAGE / "draft-offline-proof.json"
    offline_receipt = json.loads(offline.read_text())
    offline_receipt["manifest_sha256"] = sha(MANIFEST)
    offline_receipt["public_compatibility_passed"] = True
    write(offline, offline_receipt)
    proof = {"format": "c111586-draft-public-compatibility-v1",
             "entries": records, "passed": len(records) == 8,
             "diagnostic_only": True, "original_native_observed": False,
             "manifest_sha256": sha(MANIFEST),
             "offline_proof_sha256": sha(offline)}
    target = PACKAGE / "draft-compatibility-proof.json"
    write(target, proof)
    return {"receipts": len(records), "manifest_sha256": sha(MANIFEST),
            "proof_sha256": sha(target)}


if __name__ == "__main__":
    print(json.dumps(seal(), sort_keys=True))
