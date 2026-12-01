"""Independently check one selected long synthetic Core proof and its sources."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRATCH = REPO / ".runtime-work"
CHECKS = {"acquisition_unchanged", "actual_analysis", "derived_outputs_rebuilt",
          "final_decode", "four_camera_sources", "lean_decoder",
          "mandatory_observations", "native_validation", "render"}


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read(path):
    return json.loads(path.read_text())


def audit(proof_path, output):
    proof_path, output = proof_path.resolve(), output.resolve()
    if proof_path.parent != HERE or SCRATCH not in output.parents:
        raise ValueError("Expected a returned proof and ignored direct output")
    proof = read(proof_path)
    manifest_path = HERE / "execution-manifest.json"
    entry = next(item for item in read(manifest_path)["cases"]
                 if item["case_id"] == proof["case_id"])
    candidate_id = proof["candidate_id"]
    expected_construction = (entry["construction_sha256"] if candidate_id == "primary"
                             else next(item["construction_sha256"] for item in entry["candidates"]
                                       if item["id"] == candidate_id))
    if (proof["passed"] is not True or proof["manifest_sha256"] != sha(manifest_path)
            or proof["construction_sha256"] != expected_construction
            or proof["measurement_keys"] != ["signed_curb_observation"]
            or not CHECKS <= set(proof["core_checks"])
            or proof["scope"] != "direct synthetic compatibility core; no pinned recipe receipt"
            or any(proof[key] is not False for key in
                   ("original_native_observed", "physical_acceptance_claimed", "legal_acceptance_claimed"))):
        raise ValueError("Proof differs from selected long candidate or scope")
    positive = output / "positive"
    selected = read(positive / "candidate-selection.json")
    if selected["case_id"] != proof["case_id"] or selected["candidate_id"] != candidate_id:
        raise ValueError("Positive package selected another case or candidate")
    if selected["construction_sha256"] != expected_construction:
        raise ValueError("Positive construction differs")
    if sha(positive / "finalize_selected.py") != proof["positive_analysis_sha256"]:
        raise ValueError("Positive analyzer differs")
    for relative, expected in proof.get("source_sha256", {}).items():
        if sha(positive / relative) != expected or sha(output / "fixture" / relative) != expected:
            raise ValueError("Original synthetic source differs: " + relative)
    if "json_frame_index_sha256" in proof and sha(positive / "capture/native/frames.jsonl") != proof["json_frame_index_sha256"]:
        raise ValueError("Projected frame index differs")
    if "json_graph_sequence_sha256" in proof:
        graphs = hashlib.sha256()
        graph_root = positive / "capture/native/graphs/base"
        for frame in range(proof["frames"]):
            graphs.update((graph_root / f"{frame:08d}.adapter.json").read_bytes())
        if graphs.hexdigest() != proof["json_graph_sequence_sha256"]:
            raise ValueError("Projected graph sequence differs")
    frames = proof["frames"]
    if frames not in (36120, 36121, 36122):
        raise ValueError("Unexpected long frame count")
    if any(read(positive / name)["frames"] != frames or
           read(positive / name)["passed"] is not True
           for name in ["final-decode.json"] + [f"source-{i}.json" for i in range(4)]):
        raise ValueError("Full source or final video decode missing")
    removed = proof["negative_removed"]
    negative_log = output / "negative-analysis.log"
    if ((output / "negative" / removed).exists() or sha(negative_log) != proof["negative_log_sha256"]
            or proof["negative_error_contains"] not in negative_log.read_text()):
        raise ValueError("Missing-source negative did not reject")
    return {"format": "c150142-long-direct-candidate-audit-v1", "passed": True,
            "case_id": proof["case_id"], "candidate_id": candidate_id, "frames": frames,
            "proof_sha256": sha(proof_path), "manifest_sha256": proof["manifest_sha256"],
            "construction_sha256": expected_construction,
            "source_selection_manifest_sha256": proof["source_selection_manifest_sha256"],
            "final_decode_sha256": sha(positive / "final-decode.json"),
            "negative_log_sha256": proof["negative_log_sha256"],
            "official_fixture_recipe_compatibility_passed": False,
            "original_native_observed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.proof, args.output), sort_keys=True, indent=2))
