"""Exercise two controlled saved turn cases and damaging source mutations."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from turn_pair import FRAMES, SOURCE, lane_center, measure


HERE = Path(__file__).resolve().parent


def fixture(entry: int, map_bytes: bytes) -> list[dict]:
    rows = []
    length = 7 * 3.141592653589793 / 2
    for frame in range(FRAMES):
        phase = ("cross_green", "cross_yellow", "cross_red")[(frame % 120) // 40]
        row = {"frame": frame, "native_frame": 1000 + frame,
               "time_s": frame / 20, "ego_face": "circular_red_green_left_arrow",
               "cross_phase": phase, "detector_request_present": True,
               "detector_request_serviced": False, "conflict_body_occupied": False,
               "lane_id": -1, "speed_mps": 1.0 if frame < 20 else 0.0,
               "front_to_stop_reference_m": .5 if frame < entry else -1.0}
        if frame < entry:
            row.update(road_id=1, x_m=1.75, y_m=-15.0,
                       heading_rad=3.141592653589793 / 2)
        elif frame <= entry + 80:
            s = length * (frame - entry) / 80
            x, y, h = lane_center(s, map_bytes)
            row.update(road_id=15, speed_mps=3.0, connector_s_m=s,
                       x_m=x, y_m=y, heading_rad=h)
        else:
            row.update(road_id=2, speed_mps=3.0, x_m=7.0 + .15 * (frame - entry - 80),
                       y_m=-1.75, heading_rad=0.0)
        row["body_vertices_m"] = [[row["x_m"] + dx, row["y_m"] + dy, z]
                                  for dx in (-.4, .4) for dy in (-.5, .5) for z in (.5, 1.5)]
        rows.append(row)
    return rows


def prove() -> dict:
    source = SOURCE.read_bytes()
    cases = {"opposite_turn_after_two_cycles": (250, 2),
             "opposite_turn_after_one_cycle": (130, 1)}
    positives = {}
    for name, (entry, target) in cases.items():
        rows = fixture(entry, source)
        result = measure(rows, target, source)
        if result["entry_frame"] != entry or result["cycles_before_entry"] != target:
            raise AssertionError("Turn pair positive differs")
        positives[name] = result
    base = fixture(250, source)
    negatives = {}
    for name, frame, change in (
        ("wrong_cycle_count", 0, {"target": 1}),
        ("serviced_detector", 100, {"detector_request_serviced": True}),
        ("signal_not_red", 100, {"ego_face": "circular_green"}),
        ("occupied_conflict", 250, {"conflict_body_occupied": True}),
        ("wrong_turn_lane", 270, {"lane_id": 1}),
        ("off_path", 270, {"x_m": base[270]["x_m"] + 1}),
        ("regressing_station", 270, {"connector_s_m": base[269]["connector_s_m"]}),
        ("short_exit", 330, {"road_id": 2}),
        ("missing_native_frame", 100, {"native_frame": 0}),
        ("missing_halt", 25, {"speed_mps": 1.0}),
        ("far_halt", 25, {"front_to_stop_reference_m": 10.0}),
        ("missing_body", 25, {"body_vertices_m": []}),
        ("occupied_turn", 270, {"conflict_body_occupied": True}),
    ):
        damaged = copy.deepcopy(base)
        target = change.pop("target", 2) if "target" in change else 2
        damaged[frame].update(change)
        try:
            measure(damaged, target, source)
        except ValueError as exc:
            negatives[name] = str(exc)
        else:
            raise AssertionError("Damaged saved turn accepted: " + name)
    return {"format": "c111586-turn-pair-saved-cpu-v1",
            "map_sha256": hashlib.sha256(source).hexdigest(),
            "cases": positives, "negative_mutations_rejected": negatives,
            "provenance_kind": "synthetic_native_shaped_diagnostic",
            "original_native_observed": False, "physical_completion_claimed": False,
            "selected_delivery_proved": False}


if __name__ == "__main__":
    receipt = prove()
    target = HERE / "turn-pair-proof.json"
    target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"cases": len(receipt["cases"]),
                      "negative_mutations_rejected": len(receipt["negative_mutations_rejected"]),
                      "receipt_sha256": hashlib.sha256(target.read_bytes()).hexdigest()}, sort_keys=True))
