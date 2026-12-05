"""Run the pinned offline harness on all eight exact entry constructions."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MANIFEST = HERE / "draft-execution-manifest.json"
SCRATCH = REPO / ".runtime-work/c177626-dec04"


def main() -> None:
    manifest = json.loads(MANIFEST.read_text())
    env = dict(os.environ)
    env["SCENARIO_PIPELINE_OUTPUT_ROOT"] = str(SCRATCH / "pipeline")
    env["TMPDIR"] = str(SCRATCH / "tmp")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    (SCRATCH / "pipeline").mkdir(parents=True, exist_ok=True)
    (SCRATCH / "tmp").mkdir(parents=True, exist_ok=True)
    for entry in manifest["cases"]:
        condition = entry["case_id"].rsplit("__", 1)[-1]
        for candidate, row in [("primary", entry)] + [
                (item["id"], item) for item in entry["candidates"]]:
            output = SCRATCH / ("offline-" + condition + "-" + candidate)
            index = 1
            while output.exists():
                index += 1
                output = SCRATCH / ("offline-" + condition + "-" + candidate + "-" + str(index))
            subprocess.run([sys.executable, "-B", str(REPO / "runtime.py"),
                            "offline", "--manifest", str(MANIFEST),
                            "--case", entry["case_id"], "--candidate", candidate,
                            "--output", str(output)], cwd=REPO, env=env,
                           check=True, capture_output=True, text=True)
            log = HERE / "proofs" / condition / (candidate + "-offline.log")
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text((output / "offline.log").read_text().rstrip() + "\n")
            row["offline"] = {
                "exit_code": 0, "construction_sha256": row["construction_sha256"],
                "command": "runtime.py offline --case " + entry["case_id"] +
                           " --candidate " + candidate,
                "log": str(log.relative_to(HERE)),
                "log_sha256": sha256(log.read_bytes()).hexdigest(),
            }
            print(condition, candidate, "offline passed", flush=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
