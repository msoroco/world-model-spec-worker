"""Source-shaped CPU proof for the unselected turn delivery audit."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from conditional_turn_delivery_audit import audit
from conditional_turn_saved import measure_attempt
from prove_conditional_turn_saved import fixture, refresh_review, write

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
SCRATCH = PACKAGE.parents[1] / ".runtime-work"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_videos(attempt: Path) -> None:
    colors = {"overview": "black", "approach": "red",
              "reference_corner": "blue", "driver_reference": "green"}
    for name, color in colors.items():
        command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                   "-f", "lavfi", "-i", f"color=c={color}:s=160x90:r=20:d=30",
                   "-frames:v", "600", "-c:v", "ffv1", str(attempt / (name + ".mkv"))]
        run = subprocess.run(command, text=True, capture_output=True, check=False)
        if run.returncode:
            raise RuntimeError("Synthetic camera generation failed: " + run.stderr)
    refresh_review(attempt)


def prove() -> dict:
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="c111071-turn-delivery-", dir=SCRATCH) as tmp:
        root = Path(tmp)
        attempt = root / "positive"
        fixture(attempt)
        make_videos(attempt)
        receipt_path = root / "saved-receipt.json"
        write(receipt_path, measure_attempt(attempt, diagnostic=True))
        positive = audit(attempt, receipt_path, diagnostic=True)
        if set(positive["camera_decode"]) != {"overview", "approach", "reference_corner", "driver_reference"}:
            raise AssertionError("Four camera decodes absent")
        rejected = {}

        def reject(name: str, mutate, diagnostic: bool = True) -> None:
            target = root / name
            shutil.copytree(attempt, target)
            target_receipt = root / (name + "-receipt.json")
            shutil.copy2(receipt_path, target_receipt)
            mutate(target, target_receipt)
            try:
                audit(target, target_receipt, diagnostic=diagnostic)
            except ValueError as error:
                rejected[name] = str(error)
            else:
                raise AssertionError("Conditional turn mutated delivery accepted: " + name)

        reject("synthetic_original_mode", lambda p, r: None, diagnostic=False)
        reject("missing_receipt", lambda p, r: r.unlink())
        reject("stale_saved_receipt", lambda p, r: write(r, {"changed": True}))
        reject("missing_camera", lambda p, r: (p / "overview.mkv").unlink())
        reject("changed_camera", lambda p, r: (p / "overview.mkv").write_bytes(b"changed"))
        def short_video(path: Path, receipt: Path) -> None:
            command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                       "-f", "lavfi", "-i", "color=c=yellow:s=160x90:r=20:d=29.95",
                       "-frames:v", "599", "-c:v", "ffv1", str(path / "approach.mkv")]
            subprocess.run(command, text=True, capture_output=True, check=True)
            refresh_review(path)
            write(receipt, measure_attempt(path, diagnostic=True))
        reject("short_camera", short_video)
        def stretched_timestamps(path: Path, receipt: Path) -> None:
            command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                       "-f", "lavfi", "-i", "color=c=yellow:s=160x90:r=20:d=30",
                       "-vf", "setpts=PTS+0.02/TB*sin(2*PI*N/100)", "-fps_mode", "passthrough",
                       "-frames:v", "600", "-c:v", "ffv1", str(path / "approach.mkv")]
            subprocess.run(command, text=True, capture_output=True, check=True)
            refresh_review(path)
            write(receipt, measure_attempt(path, diagnostic=True))
        reject("stretched_camera_timestamps", stretched_timestamps)
        def stale_source(path: Path, receipt: Path) -> None:
            review_path = path / "source-review.json"
            review = json.loads(review_path.read_text())
            review["source_sha256"]["native_raw_readback.jsonl"] = "0" * 64
            write(review_path, review)
        reject("stale_source_review", stale_source)
        def blank_reviewer(path: Path, receipt: Path) -> None:
            review_path = path / "source-review.json"
            review = json.loads(review_path.read_text())
            review["reviewer"] = ""
            write(review_path, review)
        reject("missing_reviewer", blank_reviewer)
        return {"format": "c111071-conditional-turn-delivery-audit-proof-v1",
                "selected": False, "diagnostic_only": True,
                "four_camera_decodes": {key: value["frames"] for key, value in positive["camera_decode"].items()},
                "negative_sources_rejected": rejected,
                "audit_script_sha256": sha(HERE / "conditional_turn_delivery_audit.py"),
                "saved_measurement_script_sha256": sha(HERE / "conditional_turn_saved.py"),
                "original_native_observed": False,
                "camera_pixels_reviewed": False,
                "actor_eligible_binding_verified": False,
                "physical_completion_claimed": False}


if __name__ == "__main__":
    proof = prove()
    path = PACKAGE / "conditional-turn" / "delivery-audit-proof.json"
    path.write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"camera_frames": proof["four_camera_decodes"],
                      "negative_count": len(proof["negative_sources_rejected"])}))
