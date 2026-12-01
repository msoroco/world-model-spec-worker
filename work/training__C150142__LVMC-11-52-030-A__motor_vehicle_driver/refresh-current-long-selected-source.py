"""Refresh a retained synthetic long source after an import-path-only runner update.

This produces a scratch diagnostic package. It does not create an official
fixture-recipe compatibility receipt or claim original Native acquisition.
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / ".runtime-work"
SOURCE_NAMES = (
    "capture/evidence.jsonl", "native-raw-actors.jsonl", "trace.jsonl",
    "video_frames.jsonl", "overview.mkv", "approach.mkv",
    "reference_corner.mkv", "driver_reference.mkv",
)


def sha(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def read(path):
    return json.loads(path.read_text())


def stage(prior, output):
    prior, output = Path(prior).resolve(), Path(output).resolve()
    if (SCRATCH not in prior.parents or SCRATCH not in output.parents
            or output.exists()):
        raise ValueError("Use a fresh ignored scratch destination")
    old_positive, old_fixture = prior / "positive", prior / "fixture"
    old_selection = read(old_positive / "candidate-selection.json")
    manifest_path = HERE / "execution-manifest.json"
    manifest = read(manifest_path)
    entry = next(item for item in manifest["cases"]
                 if item["case_id"] == old_selection["case_id"])
    candidate = (entry if old_selection["candidate_id"] == "primary" else
                 next(item for item in entry["candidates"]
                      if item["id"] == old_selection["candidate_id"]))
    old_construction = read(old_positive / "construction.json")
    new_construction_path = HERE / candidate["construction"]
    new_construction = read(new_construction_path)
    old_files = {item["path"]: item["content"] for item in old_construction["files"]}
    new_files = {item["path"]: item["content"] for item in new_construction["files"]}
    if old_files.keys() != new_files.keys():
        raise ValueError("Selected file inventory changed")
    changed = [name for name in old_files if old_files[name] != new_files[name]]
    if changed != ["runner.py"]:
        raise ValueError("More than the runner import paths changed")
    old_runner = old_files["runner.py"]
    expected_runner = old_runner.replace(
        "runtime/pipeline/scenario_pipeline", "runtime/scenario_pipeline"
    ).replace("runtime/pipeline/python", "runtime/python")
    if expected_runner != new_files["runner.py"]:
        raise ValueError("Runner changed beyond pinned import paths")
    if old_selection["construction_sha256"] == candidate["construction_sha256"]:
        raise ValueError("No selected construction refresh needed")
    original_sources = {}
    for name in SOURCE_NAMES:
        left, right = old_fixture / name, old_positive / name
        if not left.is_file() or not right.is_file() or sha(left) != sha(right):
            raise ValueError("Original synthetic source differs: " + name)
        original_sources[name] = sha(left)
    if any(not read(old_positive / f"source-{i}.json").get("passed")
           for i in range(4)):
        raise ValueError("Prior full camera decodes missing")
    output.mkdir(parents=True)
    shutil.copytree(old_fixture, output / "fixture", symlinks=True)
    shutil.copytree(old_positive, output / "positive", symlinks=True,
                    ignore=shutil.ignore_patterns("converted", "traffic_spec"))
    positive = output / "positive"
    shutil.copyfile(new_construction_path, positive / "construction.json")
    (positive / "runner.py").write_text(new_files["runner.py"])
    selection = dict(old_selection)
    selection["construction_sha256"] = candidate["construction_sha256"]
    selection["manifest_sha256"] = sha(manifest_path)
    (positive / "candidate-selection.json").write_text(
        json.dumps(selection, sort_keys=True, indent=2) + "\n")
    if any(sha(output / "fixture" / name) != digest
           or sha(positive / name) != digest
           for name, digest in original_sources.items()):
        raise ValueError("Refresh changed original synthetic acquisition")
    return {
        "format": "c150142-import-path-only-source-refresh-v1",
        "passed": True,
        "case_id": selection["case_id"],
        "candidate_id": selection["candidate_id"],
        "prior_selection_manifest_sha256": old_selection["manifest_sha256"],
        "prior_construction_sha256": old_selection["construction_sha256"],
        "current_manifest_sha256": selection["manifest_sha256"],
        "current_construction_sha256": selection["construction_sha256"],
        "changed_file": "runner.py",
        "changed_import_paths_only": True,
        "source_sha256": original_sources,
        "original_native_observed": False,
        "official_fixture_recipe_compatibility_passed": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prior", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.prior, args.output), sort_keys=True, indent=2))
