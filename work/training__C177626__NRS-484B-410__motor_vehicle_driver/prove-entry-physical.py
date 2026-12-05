"""Exercise entry motion outcomes and Native ownership closure on CPU fixtures."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "runtime/scenario_pipeline"))
from worker_exchange.native_output import assess_physical, seal_capture
from worker_exchange.saved_processing import record_native_exit, acknowledge_owner_release


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def build(condition: str) -> dict:
    case_id = HERE.name + "__" + condition
    construction_path = HERE / "draft-exact" / condition / "primary/construction.json"
    construction = json.loads(construction_path.read_text())
    config = json.loads(next(file["content"] for file in construction["files"]
                             if file["path"] == "config.json"))
    source = HERE / "diagnostic-source" / condition
    destination = HERE / "proofs" / condition
    destination.mkdir(parents=True, exist_ok=True)
    fixtures = []
    with tempfile.TemporaryDirectory(dir=REPO / ".runtime-work",
                                     prefix="c177626-physical-") as temporary:
        root = Path(temporary)
        write(root / "config.json", config)
        (root / "video_frames.jsonl").write_bytes((source / "video_frames.jsonl").read_bytes())
        original = [json.loads(line) for line in (source / "trace.jsonl").read_text().splitlines()]
        for kind in ("complete_motion", "incomplete_motion", "missing_evidence"):
            trace_path = root / "trace.jsonl"
            if kind == "missing_evidence":
                trace_path.unlink(missing_ok=True)
            else:
                trace = json.loads(json.dumps(original))
                for index, row in enumerate(trace):
                    y = (-4 + max(0, index - 150) * 0.1) if kind == "complete_motion" else -4
                    row["position_m"] = [0, y, 1]
                    row["position"]["y"] = y
                trace_path.write_text("".join(json.dumps(row, separators=(",", ":")) + "\n"
                                              for row in trace))
            assessment = assess_physical(root, config)
            expected = {"complete_motion": "met", "incomplete_motion": "not_met",
                        "missing_evidence": "unverified"}[kind]
            observed = assessment["physical_checks"]["maneuver"]["status"]
            if observed != expected:
                raise ValueError(kind + " measured " + observed + ", expected " + expected)
            result = {"case_id": case_id,
                      "physical_checks": assessment["physical_checks"],
                      "maneuver_completed": observed == "met",
                      "realized_observables": assessment["realized_observables"]
                      if observed == "met" else {},
                      "provenance_kind": "synthetic_fixture",
                      "diagnostic_fixture": True,
                      "physical_acceptance_claimed": False,
                      "legal_verdict_claimed": False}
            result_path = destination / ("physical-" + kind + "-result.json")
            log_path = destination / ("physical-" + kind + ".log")
            write(result_path, result)
            write(log_path, {"kind": kind, "expected": expected,
                             "observed": observed,
                             "source_present": trace_path.is_file()})
            fixtures.append({"kind": kind, "command": "prove-entry-physical.py --case " + case_id,
                             "exit_code": 0,
                             "log": str(log_path.relative_to(HERE)),
                             "log_sha256": digest(log_path),
                             "result": str(result_path.relative_to(HERE)),
                             "result_sha256": digest(result_path)})
        lifecycle = root / "lifecycle"
        lifecycle.mkdir()
        for name, value in (("config.json", json.dumps(config)),
                            ("runner.py", "synthetic runner"),
                            ("trace.jsonl", (source / "trace.jsonl").read_text()),
                            ("video_frames.jsonl", (source / "video_frames.jsonl").read_text()),
                            ("construction.json", json.dumps(construction))):
            (lifecycle / name).write_text(value)
        write(lifecycle / "acquisition-provenance.json", {"provenance_kind": "synthetic_fixture",
                                                       "diagnostic_fixture": True})
        seal = seal_capture(lifecycle, frames=600, restoration={"restored": True},
                            errors=[], encoder_exit_codes={"overview": 0})
        native_exit = record_native_exit(lifecycle)
        owner = acknowledge_owner_release(lifecycle, root / "owner-release.json", True)
        events = seal["events"] + [native_exit["event"], owner["event"],
                                   "saved_processing_started"]
        required_events = ["capture_finished", "encoders_closed", "restoration_verified",
                           "native_exit", "owner_released", "saved_processing_started"]
        if events != required_events:
            raise ValueError("Native closure order differs")
        lifecycle_log = destination / "physical-lifecycle.log"
        write(lifecycle_log, {"events": events,
                              "seal_sha256": digest(lifecycle / "capture-seal.json"),
                              "native_exit_sha256": digest(lifecycle / "native-exit.json"),
                              "owner_release_sha256": digest(root / "owner-release.json")})
    receipt = destination / "physical-preparation.json"
    write(receipt, {"format": "c177626-entry-physical-preparation-cpu-proof-v1",
                    "case_id": case_id, "construction_sha256": digest(construction_path),
                    "fixtures": fixtures,
                    "lifecycle": {"events": required_events, "exit_code": 0,
                                  "log": str(lifecycle_log.relative_to(HERE)),
                                  "log_sha256": digest(lifecycle_log)},
                    "original_native_executed": False})
    return {"case_id": case_id, "receipt": str(receipt.relative_to(HERE)),
            "sha256": digest(receipt)}


if __name__ == "__main__":
    print(json.dumps({"proofs": [build(condition) for condition in
                                 ("ample_observed_gap", "close_observed_gap")]}, indent=2))
