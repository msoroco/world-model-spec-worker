"""Independently bind a selected import-path refresh to prior source bytes."""

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / ".runtime-work"


def sha(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def read(path):
    return json.loads(path.read_text())


def audit(proof_path, prior, current):
    proof_path, prior, current = [Path(p).resolve()
                                  for p in (proof_path, prior, current)]
    if proof_path.parent != HERE or SCRATCH not in prior.parents or SCRATCH not in current.parents:
        raise ValueError("Expected returned proof and ignored scratch sources")
    proof = read(proof_path)
    manifest = HERE / "execution-manifest.json"
    entry = next(x for x in read(manifest)["cases"] if x["case_id"] == proof["case_id"])
    candidate = (entry if proof["candidate_id"] == "primary" else
                 next(x for x in entry["candidates"] if x["id"] == proof["candidate_id"]))
    old_selection = read(prior / "positive/candidate-selection.json")
    new_selection = read(current / "positive/candidate-selection.json")
    if (proof["passed"] is not True or proof["changed_import_paths_only"] is not True
            or proof["original_native_observed"] is not False
            or proof["official_fixture_recipe_compatibility_passed"] is not False
            or proof["current_manifest_sha256"] != sha(manifest)
            or proof["current_construction_sha256"] != candidate["construction_sha256"]
            or proof["prior_selection_manifest_sha256"] != old_selection["manifest_sha256"]
            or proof["prior_construction_sha256"] != old_selection["construction_sha256"]
            or new_selection["manifest_sha256"] != proof["current_manifest_sha256"]
            or new_selection["construction_sha256"] != proof["current_construction_sha256"]
            or new_selection["case_id"] != proof["case_id"]
            or new_selection["candidate_id"] != proof["candidate_id"]):
        raise ValueError("Selected source refresh binding differs")
    old_files = {x["path"]: x["content"] for x in read(prior / "positive/construction.json")["files"]}
    new_files = {x["path"]: x["content"] for x in read(HERE / candidate["construction"])["files"]}
    if old_files.keys() != new_files.keys() or any(
            old_files[name] != new_files[name] for name in old_files if name != "runner.py"):
        raise ValueError("Non-runner selected code differs")
    if old_files["runner.py"].replace(
            "runtime/pipeline/scenario_pipeline", "runtime/scenario_pipeline"
    ).replace("runtime/pipeline/python", "runtime/python") != new_files["runner.py"]:
        raise ValueError("Runner differs beyond import paths")
    for name, expected in proof["source_sha256"].items():
        if any(sha(root / branch / name) != expected for root in (prior, current)
               for branch in ("fixture", "positive")):
            raise ValueError("Original synthetic source changed: " + name)
    return {"format": "c150142-source-refresh-audit-v1", "passed": True,
            "case_id": proof["case_id"], "candidate_id": proof["candidate_id"],
            "proof_sha256": sha(proof_path), "current_manifest_sha256": sha(manifest),
            "original_sources_preserved": len(proof["source_sha256"]),
            "changed_import_paths_only": True,
            "official_fixture_recipe_compatibility_passed": False,
            "original_native_observed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--proof", required=True)
    parser.add_argument("--prior", required=True)
    parser.add_argument("--current", required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.proof, args.prior, args.current), sort_keys=True, indent=2))
