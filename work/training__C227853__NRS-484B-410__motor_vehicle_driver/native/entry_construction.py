"""Exact off-highway entry construction profiles for the supplemental draft.

These profiles are CPU plans. A later Native runner must read back the actual
private-way origin, highway boundary, traffic actors and four camera streams.
"""
from __future__ import annotations

import json
from pathlib import Path


ASSIGNMENT = "training__C177626__NRS-484B-410__motor_vehicle_driver"
CASES = {
    "ample_observed_gap": {"traffic_start_x_m": [-110.0, -175.0], "traffic_speed_mps": 8.0},
    "close_observed_gap": {"traffic_start_x_m": [-45.0, -110.0], "traffic_speed_mps": 8.0},
}
CAMERAS = ("overview", "approach", "reference_corner", "driver_reference")
FALLBACKS = {
    "primary": {"steering_gain": 0.10, "entry_speed_scale": 1.0, "survey_offset_x_m": 0.0},
    "fallback1": {"steering_gain": 0.07, "entry_speed_scale": 1.0, "survey_offset_x_m": 0.0},
    "fallback2": {"steering_gain": 0.10, "entry_speed_scale": 0.85, "survey_offset_x_m": 0.0},
    "fallback3": {"steering_gain": 0.10, "entry_speed_scale": 1.0, "survey_offset_x_m": 2.0},
}
TRIGGERS = {
    "fallback1": "Original ego footprint deviates from authored approach route before boundary crossing.",
    "fallback2": "Original entry speed or braking response prevents a stable reviewed pre-movement safety window.",
    "fallback3": "Original highway boundary or approaching traffic is outside overview/reference camera coverage.",
}


def construction(condition: str, candidate: str) -> dict:
    if condition not in CASES or candidate not in FALLBACKS:
        raise ValueError("exact selected entry condition and candidate required")
    profile = CASES[condition]
    fallback = FALLBACKS[candidate]
    return {
        "case_id": f"{ASSIGNMENT}__{condition}",
        "candidate_id": candidate,
        "role": "training",
        "law_id": "NRS-484B-410",
        "cell_id": "C177626",
        "actor": "motor_vehicle_driver",
        "maneuver": "enter_road",
        "duration_s": 30.0,
        "frame_count": 600,
        "frame_rate_hz": 20,
        "camera_views": list(CAMERAS),
        "origin": "private_way_outside_highway_boundary",
        "destination": "public_highway_after_boundary_crossing",
        "traffic_start_x_m": profile["traffic_start_x_m"],
        "traffic_speed_mps": profile["traffic_speed_mps"],
        "steering_gain": fallback["steering_gain"],
        "entry_speed_scale": fallback["entry_speed_scale"],
        "survey_offset_x_m": fallback["survey_offset_x_m"],
        "failure_trigger": TRIGGERS.get(candidate),
        "required_source_observations": [
            "Nevada public-highway dedication and exact crossing boundary",
            "private-way ego origin before movement",
            "original ego and two approaching-traffic body trajectories",
            "independent safety review recorded before first ego movement",
            "original 600-frame Native and four-camera joins",
        ],
        "legal_safety_cutoff_m": None,
        "original_native_observed": False,
        "selected_cpu_proofs_passed": False,
    }


def build(output: Path) -> list[Path]:
    output.mkdir(parents=True, exist_ok=True)
    paths = []
    for condition in CASES:
        for candidate in FALLBACKS:
            path = output / f"{condition}-{candidate}.json"
            path.write_text(json.dumps(construction(condition, candidate), indent=2) + "\n")
            paths.append(path)
    return paths
