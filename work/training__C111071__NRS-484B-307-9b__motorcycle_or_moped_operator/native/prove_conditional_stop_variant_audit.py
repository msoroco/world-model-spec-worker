"""Prove the conditional source auditor using source-shaped synthetic inputs."""

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET

from conditional_stop_variant_audit import audit
from prove_variant_native_bridge import variant
from source_bridge import convert


HERE = Path(__file__).resolve().parent
SCRATCH = HERE.parents[2] / ".runtime-work"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def rejection(attempt, branch, label, mutate, expected, require_original=False):
    root = attempt.parent / (attempt.parent.name + "-" + label)
    shutil.copytree(attempt, root / "attempt")
    bad = root / "attempt"
    mutate(bad)
    try:
        audit(bad, branch, require_original=require_original)
    except ValueError as error:
        if expected not in str(error):
            raise AssertionError(label + ": " + str(error)) from error
    else:
        raise AssertionError(label + " was accepted")
    return label


def mutate_json(path, change):
    obj = json.loads(path.read_text())
    change(obj)
    write(path, obj)


def mutate_jsonl(path, change):
    items = [json.loads(line) for line in path.read_text().splitlines()]
    change(items)
    path.write_text("".join(json.dumps(item) + "\n" for item in items))


def mutate_review(attempt, change):
    review = attempt / "source-review.json"
    mutate_json(review, change)
    mutate_json(attempt / "road_geometry.json",
                lambda obj: obj.update(review_sha256=sha(review)))


def mutate_original(attempt, filename, change):
    path = attempt / filename
    mutate_jsonl(path, change)
    review_path = attempt / "source-review.json"
    mutate_json(review_path,
                lambda obj: obj["source_sha256"].update({filename: sha(path)}))
    mutate_json(attempt / "road_geometry.json", lambda obj: obj.update(
        original_source_sha256=json.loads(review_path.read_text())["source_sha256"],
        review_sha256=sha(review_path)))


def mutate_map(attempt, branch):
    map_path = attempt / "road.xodr"
    tree = ET.parse(map_path)
    approach = tree.getroot().find("road[@id='1']")
    signals = approach.find("signals")
    if branch == "no_reference":
        ET.SubElement(signals, "signal", {"id": "505", "name": "stop-reference-proposal",
                                          "s": "226"})
    else:
        signals.remove(signals.find("signal[@id='505']"))
    map_path.write_text(ET.tostring(tree.getroot(), encoding="unicode") + "\n")
    survey_path = attempt / "map-import-survey.json"
    mutate_json(survey_path, lambda obj: (
        obj.update(map_sha256=sha(map_path)),
        obj["road_reference"].update(map_sha256=sha(map_path))))
    review_path = attempt / "source-review.json"
    mutate_json(review_path, lambda obj: (
        obj["source_sha256"].update({"map-import-survey.json": sha(survey_path)}),
        (obj["stop_reference_source_refs"] if branch == "no_reference" else
         obj["stop_reference_sign_review"]["source_refs"])[0].update(
             sha256=sha(map_path))))
    mutate_json(attempt / "road_geometry.json", lambda obj: obj.update(
        original_source_sha256=json.loads(review_path.read_text())["source_sha256"],
        review_sha256=sha(review_path)))


def main():
    positives = {}
    negatives = []
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="c111071-conditional-audit-", dir=SCRATCH) as tmp:
        root = Path(tmp)
        for branch in ("no_reference", "sign_only"):
            attempt, review_path, _ = variant(root / branch, branch)
            convert(attempt, review_path)
            result = audit(attempt, branch, require_original=False)
            assert result["entry_frame"] == 250
            positives[branch] = {"map_sha256": result["road_sha256"],
                                 "review_sha256": result["review_sha256"],
                                 "measured_halt_frames": result["measured_halt_frames"]}
            negatives.append(rejection(attempt, branch, "missing-original",
                lambda bad: None, "Missing stop-variant source: manifest.json", True))
            negatives.append(rejection(attempt, branch, "stale-review",
                lambda bad: mutate_json(bad / "source-review.json",
                    lambda obj: obj["source_sha256"].update({"native_raw_readback.jsonl": "0" * 64})),
                "review is stale"))
            negatives.append(rejection(attempt, branch, "wrong-map",
                lambda bad: (bad / "road.xodr").write_text("wrong map\n"),
                "imported map or hierarchy differs"))
            negatives.append(rejection(attempt, branch, "missing-frame",
                lambda bad: mutate_jsonl(bad / "native_samples.jsonl",
                    lambda rows: rows.pop(40)), "600-frame source required"))
            negatives.append(rejection(attempt, branch, "time-gap",
                lambda bad: mutate_original(bad, "native_raw_readback.jsonl",
                    lambda rows: rows[40].update(time_s=rows[40]["time_s"] + .01)),
                "20 Hz frame join differs"))
            negatives.append(rejection(attempt, branch, "forged-cycle",
                lambda bad: mutate_jsonl(bad / "native_samples.jsonl",
                    lambda rows: rows[241].update(controller_cycle_count=0)),
                "controller cycles differ"))
            negatives.append(rejection(attempt, branch, "forged-halt",
                lambda bad: mutate_jsonl(bad / "native_samples.jsonl",
                    lambda rows: rows[20].update(speed_mps=2)),
                "speed differs from original"))
            negatives.append(rejection(attempt, branch, "changed-stop-source",
                lambda bad: mutate_review(bad,
                    lambda obj: (obj["stop_reference_source_refs"] if branch == "no_reference"
                                 else obj["stop_reference_sign_review"]["source_refs"])[0].update(
                                     sha256="0" * 64)),
                "reviewed source missing or changed"))
            negatives.append(rejection(attempt, branch, "changed-map-reference",
                lambda bad: mutate_map(bad, branch),
                "absence review required" if branch == "no_reference" else
                "applicability review required"))
            if branch == "no_reference":
                negatives.append(rejection(attempt, branch, "missing-absence-review",
                    lambda bad: mutate_review(bad,
                        lambda obj: obj.update(no_crosswalk_sign_or_marking_reviewed=False)),
                    "absence review required"))
            else:
                negatives.append(rejection(attempt, branch, "missing-sign-review",
                    lambda bad: mutate_review(bad,
                        lambda obj: obj["stop_reference_sign_review"].update(
                            indicates_stop_location=False)),
                    "applicability review required"))
    proof = {"format": "c111071-conditional-stop-audit-cpu-proof-v1",
             "passed": True, "synthetic_source_only": True,
             "original_native_observed": False, "physical_acceptance_claimed": False,
             "auditor_sha256": sha(HERE / "conditional_stop_variant_audit.py"),
             "positive_branches": positives, "negative_rejections": negatives}
    target = HERE.parent / "conditional-stop/variant-source-audit-proof.json"
    write(target, proof)
    print(json.dumps({"branches": list(positives), "negative_rejections": len(negatives),
                      "proof_sha256": sha(target)}, sort_keys=True))


if __name__ == "__main__":
    main()
