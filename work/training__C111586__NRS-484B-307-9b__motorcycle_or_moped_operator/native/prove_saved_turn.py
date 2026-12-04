"""Synthetic original-shaped saved turn audit with damaging mutations."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import tempfile

from prove_turn_readback import trace
from saved_turn import audit, CAMERAS
from turn_pair import SOURCE


HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
ROOT = PACKAGE.parents[1]
SCRATCH = ROOT / ".runtime-work/c111586-dec04"


def write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True) + "\n")


def write_rows(path, values):
    path.write_text("".join(json.dumps(value, sort_keys=True) + "\n" for value in values))


def config_for(short):
    construction = json.loads((PACKAGE / f"cases/{short}/primary-construction.json").read_text())
    return json.loads(next(item["content"] for item in construction["files"]
                           if item["path"] == "config.json"))


def fixture(attempt, short):
    config = config_for(short)
    write_json(attempt / "config.json", config)
    survey = {"authored_map_sha256": config["map_sha256"],
              "source_signal_actor_ids": {"red": 11, "arrow": 12, "cross": 13},
              "source_detector_id": "504"}
    write_json(attempt / "map-import-survey.json", survey)
    rows = trace(250 if config["target_cycles"] == 2 else 130, SOURCE.read_bytes())
    names = [name for name, _, _ in CAMERAS]
    mapping = []
    for i, row in enumerate(rows):
        frame = row["native_frame"]
        row["camera_native_frames"] = {name: frame for name in names}
        mapping.append({"video_frame": i, "native_frame": frame,
                        "carla_frame": frame, "time_s": row["time_s"],
                        "camera_native_frames": {name: frame for name in names}})
    write_rows(attempt / "native_raw_readback.jsonl", rows)
    write_rows(attempt / "video_frames.jsonl", mapping)
    for name in names:
        (attempt / (name + ".mkv")).write_bytes((name + "-synthetic-not-video").encode())
    return survey, rows, mapping


def probe(path):
    dims = {name: (width, height) for name, width, height in CAMERAS}
    width, height = dims[path.stem]
    return {"codec_name": "ffv1", "width": width, "height": height,
            "r_frame_rate": "20/1", "nb_read_frames": "600"}


def prove():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    positives = {}
    negatives = {}
    with tempfile.TemporaryDirectory(prefix="saved-turn-", dir=SCRATCH) as dirname:
        attempt = Path(dirname)
        for short in ("opposite_turn_after_two_cycles", "opposite_turn_after_one_cycle"):
            survey, rows, mapping = fixture(attempt, short)
            receipt = audit(attempt, probe)
            if receipt["measured_turn"]["cycles_before_entry"] != (2 if "two" in short else 1):
                raise AssertionError("Saved source cycle difference absent")
            positives[short] = {"cycles": receipt["measured_turn"]["cycles_before_entry"],
                                "camera_count": len(receipt["videos"])}
        fixture(attempt, "opposite_turn_after_two_cycles")
        def reject(name, action, repair):
            action()
            try:
                audit(attempt, probe)
            except ValueError as exc:
                negatives[name] = str(exc)
            else:
                raise AssertionError("Damaged saved turn accepted: " + name)
            finally:
                repair()
        survey_path = attempt / "map-import-survey.json"
        map_path = attempt / "video_frames.jsonl"
        raw_path = attempt / "native_raw_readback.jsonl"
        def altered_survey(change):
            value = copy.deepcopy(survey)
            change(value)
            write_json(survey_path, value)
        reject("wrong_source_map", lambda: altered_survey(
            lambda value: value.update(authored_map_sha256="0" * 64)),
            lambda: write_json(survey_path, survey))
        reject("duplicate_signal_actor", lambda: altered_survey(
            lambda value: value["source_signal_actor_ids"].update(arrow=11)),
            lambda: write_json(survey_path, survey))
        def altered_mapping(index, key, value):
            changed = copy.deepcopy(mapping)
            changed[index][key] = value
            write_rows(map_path, changed)
        reject("wrong_native_frame_join", lambda: altered_mapping(100, "native_frame", 1),
               lambda: write_rows(map_path, mapping))
        reject("wrong_time_join", lambda: altered_mapping(100, "time_s", 999),
               lambda: write_rows(map_path, mapping))
        reject("missing_camera_frame", lambda: altered_mapping(100, "camera_native_frames", {}),
               lambda: write_rows(map_path, mapping))
        changed = copy.deepcopy(rows)
        changed[250]["conflict_body_occupied"] = True
        reject("occupied_turn", lambda: write_rows(raw_path, changed),
               lambda: write_rows(raw_path, rows))
        video = attempt / "overview.mkv"
        reject("missing_video", video.unlink,
               lambda: video.write_bytes(b"overview-synthetic-not-video"))
        def wrong_probe(path):
            info = probe(path)
            if path.stem == "overview":
                info["nb_read_frames"] = "599"
            return info
        try:
            audit(attempt, wrong_probe)
        except ValueError as exc:
            negatives["short_video"] = str(exc)
        else:
            raise AssertionError("Short saved camera accepted")
    return {"format": "c111586-saved-turn-cpu-v1", "cases": positives,
            "negative_mutations_rejected": negatives,
            "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            "provenance_kind": "synthetic_native_shaped_diagnostic",
            "real_camera_decoded": False, "original_native_observed": False,
            "physical_completion_claimed": False}


if __name__ == "__main__":
    result = prove()
    target = HERE / "saved-turn-proof.json"
    target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"cases": len(result["cases"]),
                      "negative_mutations_rejected": len(result["negative_mutations_rejected"]),
                      "receipt_sha256": hashlib.sha256(target.read_bytes()).hexdigest()},
                     sort_keys=True))
