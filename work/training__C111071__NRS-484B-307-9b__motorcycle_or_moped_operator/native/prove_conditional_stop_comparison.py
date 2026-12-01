"""CPU proof of controlled no-reference versus sign-only comparison."""

import hashlib
import json
from pathlib import Path
import tempfile

from conditional_stop_comparison import compare
from prove_variant_native_bridge import variant
from source_bridge import convert


HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parents[2] / ".runtime-work"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def write_lines(path, values):
    path.write_text("".join(json.dumps(value) + "\n" for value in values))


def rebind(attempt):
    review_path = attempt / "source-review.json"
    review = json.loads(review_path.read_text())
    for name in ("native_raw_readback.jsonl", "video_frames.jsonl"):
        review["source_sha256"][name] = sha(attempt / name)
    write(review_path, review)
    geometry_path = attempt / "road_geometry.json"
    geometry = json.loads(geometry_path.read_text())
    geometry["original_source_sha256"] = review["source_sha256"]
    geometry["review_sha256"] = sha(review_path)
    write(geometry_path, geometry)


def main():
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="c111071-stop-comparison-", dir=SCRATCH) as tmp:
        root = Path(tmp)
        no_reference, no_review, _ = variant(root / "none", "no_reference")
        sign_only, sign_review, _ = variant(root / "sign", "sign_only")
        convert(no_reference, no_review)
        convert(sign_only, sign_review)
        positive = compare(no_reference, sign_only, require_original=False)
        assert positive["stop_boundaries_m"] == [-7.0, -14.0]
        rejected = []
        raw_path = sign_only / "native_raw_readback.jsonl"
        derived_path = sign_only / "native_samples.jsonl"
        raw, derived = lines(raw_path), lines(derived_path)
        for row in raw:
            row["blueprint_id"] = "vehicle.vespa.zx125"
        for row in derived:
            row["actor_class_observed"] = "moped"
        write_lines(raw_path, raw)
        write_lines(derived_path, derived)
        rebind(sign_only)
        try:
            compare(no_reference, sign_only, require_original=False)
        except ValueError as error:
            assert "changed fixed Native source" in str(error)
            rejected.append("changed_actor_with_individually_valid_source")
        else:
            raise AssertionError("Changed fixed rider was accepted")
        for row in raw:
            row["blueprint_id"] = "vehicle.kawasaki.ninja"
        for row in derived:
            row["actor_class_observed"] = "motorcycle"
        write_lines(raw_path, raw)
        write_lines(derived_path, derived)
        rebind(sign_only)
        review_path = sign_only / "source-review.json"
        review = json.loads(review_path.read_text())
        review["lawful_conflict_by_frame"][20]["source_refs"] = ["independent-original-review"]
        write(review_path, review)
        rebind(sign_only)
        try:
            compare(no_reference, sign_only, require_original=False)
        except ValueError as error:
            assert "changed fixed review" in str(error)
            rejected.append("changed_participant_review_with_individually_valid_source")
        else:
            raise AssertionError("Changed fixed participant review was accepted")
        try:
            compare(no_reference, sign_only)
        except ValueError as error:
            assert "original" in str(error).lower() or "Missing stop-variant source" in str(error)
            rejected.append("synthetic_capture_not_original")
        else:
            raise AssertionError("Synthetic comparison passed original-only mode")
    proof = {"format": "c111071-conditional-stop-comparison-cpu-v1",
             "passed": True, "synthetic_source_only": True,
             "original_native_observed": False,
             "physical_acceptance_claimed": False,
             "comparison_sha256": sha(HERE / "conditional_stop_comparison.py"),
             "positive": positive, "negative_rejections": rejected}
    target = HERE.parent / "conditional-stop/variant-comparison-proof.json"
    write(target, proof)
    print(json.dumps({"passed": True, "negatives": len(rejected),
                      "proof_sha256": sha(target)}, sort_keys=True))


if __name__ == "__main__":
    main()
