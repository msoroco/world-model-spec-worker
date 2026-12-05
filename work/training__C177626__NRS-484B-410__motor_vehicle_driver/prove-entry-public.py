"""Run the pinned public compatibility check for eight entry candidates."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MANIFEST = HERE / "draft-execution-manifest.json"
SCRATCH = REPO / ".runtime-work/c177626-dec04"
DECODER = REPO / ".runtime-work/nrs-decoder/.lake/build/bin/adapterCheck"


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> None:
    manifest = json.loads(MANIFEST.read_text())
    if any(not entry.get("measurement_contract") or
           not entry.get("measurement_procedure") or
           not entry.get("fixture_recipe") for entry in manifest["cases"]):
        raise ValueError("Selected measurement contract, saved finalizer and fixture recipe required before public compatibility")
    env = dict(os.environ)
    env["SCENARIO_PIPELINE_OUTPUT_ROOT"] = str(SCRATCH / "pipeline")
    env["TMPDIR"] = str(SCRATCH / "tmp")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for entry in manifest["cases"]:
        condition = entry["case_id"].rsplit("__", 1)[-1]
        for candidate, row in [("primary", entry)] + [
                (item["id"], item) for item in entry["candidates"]]:
            base = "compat-" + condition + "-" + candidate
            output = SCRATCH / base
            index = 1
            while output.exists():
                index += 1
                output = SCRATCH / (base + "-" + str(index))
            completed = subprocess.run([
                sys.executable, "-B", str(REPO / "runtime.py"),
                "compatibility", "--manifest", str(MANIFEST),
                "--case", entry["case_id"], "--candidate", candidate,
                "--output", str(output), "--library", str(REPO / "runtime/library"),
                "--validator", str(DECODER)], cwd=REPO, env=env,
                capture_output=True, text=True)
            if completed.returncode:
                print(completed.stderr[-2500:], flush=True)
                raise RuntimeError(condition + " " + candidate + " compatibility failed")
            proof = HERE / "proofs" / condition
            proof.mkdir(parents=True, exist_ok=True)
            receipt = proof / (candidate + "-compatibility.json")
            log = proof / (candidate + "-compatibility-analysis.log")
            negative = proof / (candidate + "-negative-analysis.log")
            for source, target in ((output / "compatibility.json", receipt),
                                   (output / "compatibility-analysis.log", log),
                                   (output / "negative-analysis.log", negative)):
                shutil.copyfile(source, target)
                target.write_text(target.read_text().rstrip() + "\n")
            row["compatibility"] = {
                "receipt": str(receipt.relative_to(HERE)), "sha256": digest(receipt),
                "log": str(log.relative_to(HERE)),
                "negative_log": str(negative.relative_to(HERE)),
            }
            if candidate == "primary":
                entry["negative"] = {"log": str(negative.relative_to(HERE)),
                                     "log_sha256": digest(negative)}
            MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
            print(condition, candidate, "public compatibility passed", flush=True)


if __name__ == "__main__":
    main()
