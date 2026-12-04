"""Exercise the saved finalizer with synthetic two-case original-shaped rows."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from finalize_turn import finalize, provenance
from prove_saved_turn import SCRATCH, fixture, probe, write_json, write_rows
from saved_turn import sha


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def seed(attempt, short):
    attempt.mkdir()
    _, rows, _ = fixture(attempt, short)
    write_json(attempt / "acquisition-provenance.json", {"diagnostic_fixture": True})
    write_rows(attempt / "trace.jsonl", [
        {"frame": row["native_frame"], "time_s": row["time_s"],
         "position_m": [row["x_m"], row["y_m"], row["z_m"]]}
        for row in rows])


def synthetic_seal(attempt):
    (attempt / "capture").mkdir()
    write_json(attempt / "capture/manifest.json", {"diagnostic_fixture": False})
    write_json(attempt / "construction.json", {"synthetic_test_only": True})
    (attempt / "runner.py").write_text("# synthetic source binding test\n")
    (attempt / "acquisition-provenance.json").unlink()
    names = ["config.json", "native_raw_readback.jsonl", "video_frames.jsonl",
             "trace.jsonl", "map-import-survey.json", "capture/manifest.json",
             "overview.mkv", "approach.mkv", "reference_corner.mkv", "driver_reference.mkv"]
    revision = {"construction_sha256": sha(attempt / "construction.json"),
                "runner_sha256": sha(attempt / "runner.py")}
    seal = {"format": "worker-sealed-capture", "provenance_kind": "native",
            "diagnostic_fixture": False, "frames": 600,
            "restoration": {"restored": True},
            "events": ["capture_finished", "encoders_closed", "restoration_verified"],
            "encoder_exit_codes": {name: 0 for name in
                ("overview", "approach", "reference_corner", "driver_reference")},
            "native_revision": revision,
            "sources": {name: sha(attempt / name) for name in names}}
    write_json(attempt / "capture-seal.json", seal)
    write_json(attempt / "native-exit.json", {"event": "native_exit",
        "capture_seal_sha256": sha(attempt / "capture-seal.json"),
        "native_revision": revision})


def prove():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    if not os.environ.get("SCENARIO_PIPELINE_OUTPUT_ROOT"):
        raise RuntimeError("Export SCENARIO_PIPELINE_OUTPUT_ROOT before runtime validation")
    sys.path.insert(0, str(ROOT / "runtime/scenario_pipeline"))
    from worker_exchange.native_output import validate_result
    from worker_exchange.measurement_contract import validate, verify_report
    plan = json.loads((HERE.parent / "case-plan.json").read_text())
    analysis_code = (HERE / "finalize_turn.py").read_text()
    positives, negatives = {}, {}
    with tempfile.TemporaryDirectory(prefix="finalize-turn-", dir=SCRATCH) as dirname:
        folder = Path(dirname)
        for short, cycles in (("opposite_turn_after_two_cycles", 2),
                              ("opposite_turn_after_one_cycle", 1)):
            attempt = folder / short
            seed(attempt, short)
            report = finalize(attempt, attempt / "analysis-report.json", probe)
            result = json.loads((attempt / "result.json").read_text())
            validate_result(result)
            contract = json.loads((HERE.parent / f"cases/{short}/measurement-contract.json").read_text())
            validate(contract, plan["requirement_dispositions"], analysis_code,
                     result["case_id"])
            verified = verify_report(contract, report, attempt)
            if (report["measurements"]["complete_cycles_before_turn"]["value"] != cycles
                    or result["target_checks"][0]["matched"] is not True
                    or len(report["derived_channels"]) != 5
                    or result["provenance_kind"] != "diagnostic_fixture"
                    or verified["complete_cycles_before_turn"]["value"] != cycles):
                raise AssertionError("Saved turn finalizer case differs")
            if len((attempt / "channels/ego_body_pose.jsonl").read_text().splitlines()) != 600:
                raise AssertionError("Saved derived channel is not frame complete")
            positives[short] = {"measured_cycles": cycles, "channels": 5,
                                "provenance_kind": "diagnostic_fixture"}
        base = folder / "base"
        seed(base, "opposite_turn_after_two_cycles")
        def reject(name, mutate):
            attempt = folder / name
            shutil.copytree(base, attempt)
            mutate(attempt)
            try:
                finalize(attempt, attempt / "analysis-report.json", probe)
            except ValueError as exc:
                negatives[name] = str(exc)
            else:
                raise AssertionError("Damaged finalization accepted: " + name)
        reject("missing_provenance", lambda attempt: (
            attempt / "acquisition-provenance.json").unlink())
        reject("fixture_claims_native_seal", lambda attempt: (
            attempt / "capture-seal.json").write_text("{}\n"))
        reject("missing_trace", lambda attempt: (attempt / "trace.jsonl").unlink())
        reject("wrong_cycle_case", lambda attempt: write_json(attempt / "config.json",
            {**json.loads((attempt / "config.json").read_text()), "target_cycles": 1}))
        reject("existing_result", lambda attempt: write_json(attempt / "result.json", {}))
        reject("missing_camera", lambda attempt: (attempt / "overview.mkv").unlink())
        reject("wrong_frame_map", lambda attempt: (attempt / "video_frames.jsonl").write_text(
            (attempt / "video_frames.jsonl").read_text().replace('"video_frame": 100',
                                                               '"video_frame": 999', 1)))
        sealed = folder / "synthetic_closure"
        shutil.copytree(base, sealed)
        synthetic_seal(sealed)
        if provenance(sealed)["kind"] != "sealed_native":
            raise AssertionError("Synthetic closure-shape branch did not execute")
        (sealed / "native-exit.json").unlink()
        try:
            provenance(sealed)
        except ValueError as exc:
            negatives["missing_native_exit"] = str(exc)
        else:
            raise AssertionError("Missing Native exit accepted")
    return {"format": "c111586-saved-finalizer-cpu-v1", "cases": positives,
            "negative_mutations_rejected": negatives,
            "synthetic_native_closure_shape_exercised": True,
            "provenance_kind": "synthetic_native_shaped_diagnostic",
            "real_camera_decoded": False, "original_native_observed": False,
            "physical_completion_claimed": False}


if __name__ == "__main__":
    receipt = prove()
    target = HERE / "saved-finalizer-proof.json"
    target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"cases": len(receipt["cases"]),
                      "negative_mutations_rejected": len(receipt["negative_mutations_rejected"]),
                      "receipt_sha256": hashlib.sha256(target.read_bytes()).hexdigest()},
                     sort_keys=True))
