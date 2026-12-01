"""Source-derived 20 Hz motion audit for the unselected opposite turn.

This checks a proposed Native sample contract. The CPU proof uses synthetic
samples and does not establish an eligible cell or physical realization.
"""
from __future__ import annotations

from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path

from conditional_opposite_turn import construct
from conditional_turn_controller import arc_source, lane_center, validate_turn
from prove_cycles import fixture


HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent


def audit(timeline: list, source: dict, rows: list[dict]) -> dict:
    if not rows or len(rows) < 3:
        raise ValueError("Measured turn rows absent")
    path = validate_turn(timeline, source, rows)
    first = rows[0]["frame"]
    previous = None
    for index, row in enumerate(rows):
        frame = row["frame"]
        time_s = row.get("time_s")
        speed = row.get("speed_mps")
        yaw_rate = row.get("yaw_rate_radps")
        if (frame != first + index or type(time_s) not in (int, float)
                or type(speed) not in (int, float) or type(yaw_rate) not in (int, float)
                or not all(math.isfinite(value) for value in (time_s, speed, yaw_rate))
                or speed < 0):
            raise ValueError("Turn original frame, time or motion source absent")
        if previous is not None:
            dt = time_s - previous["time_s"]
            ds = row["connector_s_m"] - previous["connector_s_m"]
            dh = row["heading_rad"] - previous["heading_rad"]
            if abs(dt - .05) > 1e-4 or ds <= 0:
                raise ValueError("Turn Native 20 Hz time or progress differs")
            # These are consistency tolerances for saved samples, not legal or
            # physical speed limits. Both ends of each interval are observed.
            interval_speed = ds / dt
            interval_yaw = dh / dt
            if (abs(speed - interval_speed) > .25
                    or abs(previous["speed_mps"] - interval_speed) > .25
                    or abs(yaw_rate - interval_yaw) > .05
                    or abs(previous["yaw_rate_radps"] - interval_yaw) > .05
                    or abs(interval_yaw - source["curvature_per_m"] * interval_speed) > .05):
                raise ValueError("Turn speed, heading and arc source disagree")
        previous = row
    return {"format": "c111071-conditional-right-turn-motion-v1",
            "source_map_sha256": source["map_sha256"],
            "first_entry_frame": path["first_entry_frame"],
            "last_sample_frame": path["last_sample_frame"],
            "sample_count": len(rows), "sample_rate_hz": 20,
            "original_native_observed": False,
            "actor_eligible_binding_verified": False,
            "physical_completion_claimed": False, "legal_verdict_claimed": False}


def prove() -> dict:
    map_bytes, binding = construct()
    source = arc_source(map_bytes)
    timeline = fixture(250)
    # 74 intervals at 20 Hz traverse the source arc at roughly 2.97 m/s.
    intervals = 74
    speed = source["length_m"] / (intervals * .05)
    rows = []
    for index in range(intervals + 1):
        s = source["length_m"] * index / intervals
        x, y, heading = lane_center(source, s)
        rows.append({"frame": 250 + index, "road_id": 15, "lane_id": -1,
                     "connector_s_m": s, "x_m": x, "y_m": y,
                     "heading_rad": heading, "time_s": (250 + index) * .05,
                     "speed_mps": speed,
                     "yaw_rate_radps": source["curvature_per_m"] * speed})
    positive = audit(timeline, source, rows)
    negatives = {}

    def reject(name: str, altered: list[dict]) -> None:
        try:
            audit(timeline, source, altered)
        except ValueError:
            negatives[name] = True
        else:
            raise AssertionError("Mutated measured turn accepted: " + name)

    for name, index, key, value in (
        ("missing_time", 20, "time_s", None),
        ("time_skip", 20, "time_s", rows[20]["time_s"] + .05),
        ("speed_readback", 20, "speed_mps", 0.0),
        ("yaw_readback", 20, "yaw_rate_radps", 0.0),
        ("speed_nonfinite", 20, "speed_mps", float("nan")),
        ("path_teleport", 20, "connector_s_m", rows[20]["connector_s_m"] + 1.0),
        ("wrong_road", 20, "road_id", 13),
    ):
        altered = [dict(row) for row in rows]
        altered[index][key] = value
        reject(name, altered)
    reject("missing_sample", rows[:20] + rows[21:])
    return {"format": "c111071-conditional-right-turn-motion-proof-v1",
            "selected": False, "source_binding": binding,
            "map_sha256": hashlib.sha256(map_bytes).hexdigest(),
            "positive": positive, "controlled_negatives_rejected": negatives,
            "source_kind": "synthetic_native_sample",
            "original_native_observed": False,
            "actor_eligible_binding_verified": False,
            "physical_completion_claimed": False}


if __name__ == "__main__":
    receipt = prove()
    path = PACKAGE / "conditional-turn/motion-proof.json"
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"sample_count": receipt["positive"]["sample_count"],
                      "negative_count": len(receipt["controlled_negatives_rejected"])},
                     sort_keys=True))
