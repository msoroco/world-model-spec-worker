"""Stage a synthetic long source after the runner import-root refresh.

Only the pinned runtime import paths may differ between the retained source
construction and the current offline materialization. This is diagnostic source
reuse, not a Native recording or an official fixture recipe.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil


SOURCE_FILES = (
    "acquisition-provenance.json", "native-map-readback.json",
    "native-passenger-actors.jsonl", "native-raw-actors.jsonl", "road.xodr",
    "statutory-context.json", "trace.jsonl", "video_frames.jsonl",
    "overview.mkv", "approach.mkv", "reference_corner.mkv",
    "driver_reference.mkv",
)
OLD_IMPORT = "runtime/pipeline/"
NEW_IMPORT = "runtime/"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run(old, current):
    old, current = old.resolve(), current.resolve()
    repo = Path(__file__).resolve().parents[2]
    scratch = repo / ".runtime-work"
    if scratch not in old.parents or scratch not in current.parents:
        raise ValueError("Sources and destination must stay in ignored scratch")
    old_selection = json.loads((old / "candidate-selection.json").read_text())
    selection = json.loads((current / "candidate-selection.json").read_text())
    if old_selection["case_id"] != selection["case_id"] or old_selection["candidate_id"] != selection["candidate_id"]:
        raise ValueError("Exact case/candidate selection differs")
    if (old_selection["candidate_id"] != "fallback1"
            or not old_selection["case_id"].endswith("__tour_bus_above")):
        raise ValueError("This source reuse is limited to tour_bus_above fallback1")
    manifest = json.loads((repo / "work" / selection["case_id"].rsplit("__", 1)[0] / "execution-manifest.json").read_text())
    entry = next(e for e in manifest["cases"] if e["case_id"] == selection["case_id"])
    candidate = next(c for c in entry["candidates"] if c["id"] == selection["candidate_id"])
    if selection["construction_sha256"] != candidate["construction_sha256"]:
        raise ValueError("Current materialization differs from selected construction")
    construction = json.loads((repo / "work" / selection["case_id"].rsplit("__", 1)[0] / candidate["construction"]).read_text())
    for file in construction["files"]:
        rel = file["path"]
        previous, now = old / rel, current / rel
        if not previous.is_file() or not now.is_file():
            raise ValueError("Construction file missing: " + rel)
        if rel == "runner.py":
            before, after = previous.read_text(), now.read_text()
            if before.count(OLD_IMPORT) != 2 or before.replace(OLD_IMPORT, NEW_IMPORT) != after:
                raise ValueError("Runner differs beyond the two runtime import paths")
        elif previous.read_bytes() != now.read_bytes():
            raise ValueError("Source construction changed: " + rel)
    if (old / "config.json").read_bytes() != (current / "config.json").read_bytes():
        raise ValueError("Capture configuration changed")
    for rel in SOURCE_FILES:
        source, dest = old / rel, current / rel
        if not source.is_file() or dest.exists():
            raise ValueError("Source missing or destination exists: " + rel)
        os.link(source, dest)
        if sha(source) != sha(dest):
            raise ValueError("Copied source bytes differ: " + rel)
    source_capture, dest_capture = old / "capture", current / "capture"
    if not source_capture.is_dir() or dest_capture.exists():
        raise ValueError("Capture inventory missing or destination exists")
    shutil.copytree(source_capture, dest_capture, copy_function=os.link)
    for rel in ("capture/evidence.jsonl", "capture/native/frames.jsonl"):
        if (old / rel).is_file() and sha(old / rel) != sha(current / rel):
            raise ValueError("Copied capture index differs: " + rel)
    return {
        "format": "c150142-synthetic-source-import-refresh-v1",
        "case_id": selection["case_id"],
        "candidate_id": selection["candidate_id"],
        "old_construction_sha256": old_selection["construction_sha256"],
        "current_construction_sha256": selection["construction_sha256"],
        "old_runner_sha256": sha(old / "runner.py"),
        "current_runner_sha256": sha(current / "runner.py"),
        "unchanged_config_sha256": sha(current / "config.json"),
        "source_reused": True,
        "original_native_observed": False,
        "official_fixture_recipe_compatibility_passed": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--old", type=Path, required=True)
    parser.add_argument("--current", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.old, args.current), indent=2, sort_keys=True))
