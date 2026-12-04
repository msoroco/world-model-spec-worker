"""Bind eight passing exact offline logs to their candidate draft entries."""
import hashlib
import json
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
MANIFEST = PACKAGE / "draft-offline-manifest.json"
SCRATCH = ROOT / ".runtime-work/c111586-dec04"
PYTHON = ROOT / ".venv-cpu/bin/python"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seal():
    manifest = json.loads(MANIFEST.read_text())
    records = []
    for entry in manifest["cases"]:
        short = "two_cycles" if entry["case_id"].endswith("two_cycles") else "one_cycle"
        for candidate in [entry] + entry["candidates"]:
            ident = candidate["id"]
            source = SCRATCH / f"offline-v10-{short}-{ident}/offline.log"
            raw = source.read_text()
            if "OK\n" not in raw or "FAILED" in raw or "Ran 8 tests" not in raw:
                raise ValueError("Exact offline bundle did not pass eight tests: " + str(source))
            retained = PACKAGE / Path(candidate["construction"]).parent / f"{ident}-offline.log"
            retained.write_text(raw.rstrip("\n") + "\n")
            if any(line.rstrip(" \t") != line for line in retained.read_text().splitlines()):
                raise ValueError("Offline log has trailing whitespace")
            command = (f".venv-cpu/bin/python -B runtime.py offline --manifest "
                       f"work/{PACKAGE.name}/draft-offline-manifest.json --case {entry['case_id']} "
                       f"--output .runtime-work/c111586-dec04/offline-v10-{short}-{ident} "
                       f"--python {PYTHON} --candidate {ident}")
            candidate["offline"] = {"case_id": entry["case_id"], "candidate_id": ident,
                                    "construction_sha256": candidate["construction_sha256"],
                                    "command": command, "exit_code": 0,
                                    "log": str(retained.relative_to(PACKAGE)),
                                    "log_sha256": sha(retained)}
            records.append({"case_id": entry["case_id"], "candidate_id": ident,
                            "construction_sha256": candidate["construction_sha256"],
                            "offline_log_sha256": sha(retained)})
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    receipt = {"format": "c111586-offline-draft-v1", "entries": records,
               "manifest_sha256": sha(MANIFEST), "exact_offline_passed": True,
               "public_compatibility_passed": False,
               "live_capture_implemented": True,
               "selected_delivery_proved": False}
    path = PACKAGE / "draft-offline-proof.json"
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return {"offline_passed": len(records), "manifest_sha256": sha(MANIFEST),
            "proof_sha256": sha(path)}


if __name__ == "__main__":
    print(json.dumps(seal(), sort_keys=True))
