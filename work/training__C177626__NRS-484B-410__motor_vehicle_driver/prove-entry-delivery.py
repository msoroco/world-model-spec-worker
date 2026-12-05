"""Prove independent entry audit positives and altered-event negatives."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / ".runtime-work/c177626-dec04"
MANIFEST = HERE / "draft-execution-manifest.json"
SCRIPT = HERE / "native/delivery_audit.py"


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def run(command: list[str], log: Path) -> int:
    completed = subprocess.run(command, cwd=REPO, text=True, capture_output=True,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    log.write_text((completed.stdout + completed.stderr).rstrip() + "\n")
    return completed.returncode


def main() -> None:
    manifest = json.loads(MANIFEST.read_text())
    for entry in manifest["cases"]:
        case = entry["case_id"]
        condition = case.rsplit("__", 1)[-1]
        root = SCRATCH / ("compat-" + condition + "-primary")
        report = root / "analysis-report.json"
        if not report.is_file():
            raise ValueError("Public compatibility attempt missing: " + condition)
        command = [sys.executable, "-B", str(SCRIPT), "--case", case,
                   "--attempt", str(root), "--analysis-report", str(report)]
        proofs = HERE / "proofs" / condition
        proofs.mkdir(exist_ok=True)
        positive = proofs / "delivery-positive.log"
        if run(command, positive) != 0:
            raise ValueError("Positive entry delivery audit failed: " + condition)
        altered = json.loads(report.read_text())
        altered["measurements"]["entry_boundary_event"]["value"]["first_highway_frame"] += 1
        negative_report = SCRATCH / ("delivery-altered-" + condition + ".json")
        negative_report.write_text(json.dumps(altered, indent=2) + "\n")
        negative_command = command[:-1] + [str(negative_report)]
        negative = proofs / "delivery-negative.log"
        negative_exit = run(negative_command, negative)
        expected = "Entry audit measured event differs"
        if negative_exit == 0 or expected not in negative.read_text():
            raise ValueError("Changed entry event was accepted: " + condition)
        entry["delivery_acceptance"] = {
            "case_id": case, "sets": ["full-train"],
            "checks": ["native_source", "all_participants", "time_join",
                       "full_video_decode", "actual_pixels", "physical_completion"],
            "script": str(SCRIPT.relative_to(HERE)), "script_sha256": digest(SCRIPT),
            "command": " ".join(command), "test_exit_code": 0,
            "test_log": str(positive.relative_to(HERE)), "test_log_sha256": digest(positive),
            "negative_command": " ".join(negative_command),
            "negative_exit_code": negative_exit, "negative_expected_error": expected,
            "negative_log": str(negative.relative_to(HERE)),
            "negative_log_sha256": digest(negative)}
        print(condition, "independent delivery audit passed", flush=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
