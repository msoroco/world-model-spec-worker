"""Resume a selected synthetic long Core proof after JSON graph projection.

The retained source has pickle graphs. Current pinned Core reads JSON adapter
graphs. This project-local diagnostic derives them from source evidence rows;
it does not alter a live recording or create an official recipe receipt.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / ".runtime-work"
output_root = Path(os.environ["SCENARIO_PIPELINE_OUTPUT_ROOT"]).resolve()
if SCRATCH not in output_root.parents:
    raise ValueError("Runtime output must be under .runtime-work")
sys.path.insert(0, str(REPO / "runtime/scenario_pipeline"))
from worker_exchange.common import digest
from worker_exchange.fixture_recipe import fixture_fingerprint
from worker_exchange.measurement_contract import verify_report
from worker_exchange.package_compatibility import materialize_case
from worker_exchange.runtime_cli import execution_env, process, render
from worker_exchange.media import audit as media_audit


def sha(path):
    digest_value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest_value.update(block)
    return digest_value.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def run(root, attempt, validator):
    root, attempt, validator = root.resolve(), attempt.resolve(), validator.resolve()
    if SCRATCH not in root.parents or SCRATCH not in attempt.parents:
        raise ValueError("Use ignored scratch for source and output")
    manifest_path = HERE / "execution-manifest.json"
    manifest = read(manifest_path)
    positive, fixture = root / "positive", root / "fixture"
    if not (positive / "analysis-report.json").is_file() or not (fixture / "capture/evidence.jsonl").is_file():
        raise ValueError("Exact prior positive analysis and fixture required")
    selection = read(positive / "candidate-selection.json")
    case_id, candidate_id = selection["case_id"], selection["candidate_id"]
    entry = next(e for e in manifest["cases"] if e["case_id"] == case_id)
    selected = (entry if candidate_id == "primary" else
                next(c for c in entry["candidates"] if c["id"] == candidate_id))
    if (selection["construction_sha256"] != selected["construction_sha256"]
            or read(attempt / "candidate-selection.json")["case_id"] != case_id):
        raise ValueError("Selected construction or retained source identity differs")
    source_names = ("capture/evidence.jsonl", "native-raw-actors.jsonl", "trace.jsonl",
                    "video_frames.jsonl", "overview.mkv", "approach.mkv",
                    "reference_corner.mkv", "driver_reference.mkv")
    source_hashes = {name: sha(fixture / name) for name in source_names}
    if any(sha(positive / name) != value for name, value in source_hashes.items()):
        raise ValueError("Positive source differs from retained fixture")
    expected_frames = read(positive / "config.json")["capture_frames"]
    if candidate_id != "primary" and not (positive / "four-view-receipt.json").is_file():
        raise ValueError("Pinned four-view composition receipt missing")
    for index in range(4):
        decoded = read(positive / f"source-{index}.json")
        if decoded["passed"] is not True or decoded["frames"] != expected_frames:
            raise ValueError("Pinned full source decode missing")
    module_spec = importlib.util.spec_from_file_location(
        "c150142_graph_projection", HERE / "probe-current-long-graph-reconstruction.py")
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    graph_root = positive / "capture/native/graphs/base"
    frames_path = positive / "capture/native/frames.jsonl"
    graph_digest = hashlib.sha256()
    frame_digest = hashlib.sha256()
    count = 0
    with (positive / "capture/evidence.jsonl").open("rb") as evidence, frames_path.open("wb") as frames:
        for count, raw in enumerate(evidence, start=1):
            row = json.loads(raw)
            if row["original_frame"] != count - 1 or row["replay_frame"] != count - 1:
                raise ValueError("Source frame join differs")
            graph = module.build_graph(row)
            frame = module.build_frame(row)
            (graph_root / f"{count - 1:08d}.adapter.json").write_bytes(graph)
            frames.write(frame)
            graph_digest.update(graph)
            frame_digest.update(frame)
    if count != expected_frames:
        raise ValueError("Projected graph count differs from exact capture")
    if any(sha(positive / name) != value for name, value in source_hashes.items()):
        raise ValueError("Projection changed an original synthetic source")
    converted = positive / "converted"
    if converted.exists():
        shutil.rmtree(converted)
    library = REPO / "runtime/library"
    process(positive, converted, library, validator, diagnostic_fixture=True)
    proposal_case = next(c for c in read(HERE / "proposals/cases.json")["cases"]
                         if c["case_id"] == case_id)
    config = read(positive / "config.json")
    request = {"case": proposal_case, "cell": {"cell_id": config["cell_id"]},
               "actor": config["actor"]}
    final_video = render(positive, converted, request["case"])
    (positive / "final-decode.json").unlink(missing_ok=True)
    final_decode = media_audit(final_video["video"], count,
                               receipt=positive / "final-decode.json")
    contract_path = HERE / entry["measurement_contract"]
    contract = read(contract_path)
    measured = verify_report(contract, read(positive / "analysis-report.json"), fixture)
    negative = root / "negative"
    if negative.exists():
        shutil.rmtree(negative)
    materialize_case(manifest_path, case_id, negative, fixture, candidate_id)
    removed = contract["negative"]["remove"][0]
    (negative / removed).unlink()
    failure = subprocess.run(
        [sys.executable, str(negative / entry["measurement_procedure"]["entrypoint"]),
         "--attempt", str(negative), "--output", str(negative / "analysis-report.json")],
        cwd=negative, env=execution_env(), stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, timeout=300)
    negative_log = root / "negative-analysis.log"
    negative_log.write_text(failure.stdout.rstrip() + "\n")
    expected_error = contract["negative"]["error_contains"]
    if failure.returncode == 0 or expected_error not in failure.stdout:
        raise ValueError("Missing-source negative did not reject selected input")
    source_selection = read(attempt / "candidate-selection.json")
    return {"format": "c150142-projected-long-direct-core-v1", "passed": True,
            "case_id": case_id, "candidate_id": candidate_id, "frames": count,
            "manifest_sha256": sha(manifest_path),
            "construction_sha256": selected["construction_sha256"],
            "source_selection_manifest_sha256": source_selection["manifest_sha256"],
            "positive_analysis_sha256": sha(positive / entry["measurement_procedure"]["entrypoint"]),
            "positive_fixture_sha256": digest(fixture_fingerprint(fixture)),
            "source_sha256": source_hashes,
            "json_graph_sequence_sha256": graph_digest.hexdigest(),
            "json_frame_index_sha256": frame_digest.hexdigest(),
            "core_checks": ["actual_analysis", "native_validation", "mandatory_observations",
                            "four_camera_sources", "lean_decoder", "render", "final_decode",
                            "acquisition_unchanged", "derived_outputs_rebuilt"],
            "final_decode_sha256": sha(positive / "final-decode.json"),
            "measurement_keys": sorted(measured), "negative_removed": removed,
            "negative_error_contains": expected_error,
            "negative_log_sha256": sha(negative_log),
            "scope": "direct synthetic compatibility core; no pinned recipe receipt",
            "official_fixture_recipe_compatibility_passed": False,
            "original_native_observed": False, "physical_acceptance_claimed": False,
            "legal_acceptance_claimed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--validator", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.root, args.attempt, args.validator), sort_keys=True, indent=2))
