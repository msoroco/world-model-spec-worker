"""Source-gated off-highway entry controller for the C177626 draft.

The independent review decides whether the observed traffic permits movement.
This controller has no numeric legal gap cutoff and does not make that review.
"""
from __future__ import annotations

import math


def _sha(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        character in "0123456789abcdef" for character in value)


def request(config: dict, frame: int, ego_speed_mps: float,
            review: dict | None, boundary_sha256: str,
            traffic_source_sha256: str) -> dict:
    if config.get("cell_id") != "C177626" or config.get("maneuver") != "enter_road":
        raise ValueError("exact off-highway entry construction required")
    if type(frame) is not int or frame < 0 or frame >= config.get("frame_count", -1):
        raise ValueError("entry frame outside selected capture")
    if not isinstance(ego_speed_mps, (int, float)) or not math.isfinite(ego_speed_mps) or ego_speed_mps < 0:
        raise ValueError("original ego speed missing")
    if not _sha(boundary_sha256) or not _sha(traffic_source_sha256):
        raise ValueError("road-boundary and traffic sources required")
    if review is None:
        return {"throttle": 0.0, "brake": 1.0, "speed_scale": 0.0,
                "movement_authorized": False, "reason": "pre_movement_review_missing"}
    if (review.get("case_id") != config["case_id"] or
            review.get("frame") != frame or
            review.get("boundary_sha256") != boundary_sha256 or
            review.get("traffic_source_sha256") != traffic_source_sha256 or
            not _sha(review.get("review_sha256")) or
            review.get("reviewed_before_movement") is not True or
            type(review.get("permits_movement")) is not bool):
        raise ValueError("independent source-bound pre-movement review differs")
    if not review["permits_movement"]:
        return {"throttle": 0.0, "brake": 1.0, "speed_scale": 0.0,
                "movement_authorized": False, "reason": "review_denied"}
    scale = config["entry_speed_scale"]
    if not isinstance(scale, (int, float)) or not math.isfinite(scale) or not 0 < scale <= 1:
        raise ValueError("entry speed scale invalid")
    return {"throttle": 0.35 * scale, "brake": 0.0, "speed_scale": scale,
            "movement_authorized": True, "reason": "source_bound_review_permits"}


def native_request(config: dict, ego_on_private_way: bool,
                   traffic: list[dict]) -> dict:
    """Engineering collision avoidance request; never a legal safety finding.

    The clearance window is an engineering margin for the authored simulator.
    Original traffic and legal safety are measured and reviewed after capture.
    """
    if config.get("cell_id") != "C177626" or config.get("maneuver") != "enter_road":
        raise ValueError("exact off-highway entry construction required")
    if type(ego_on_private_way) is not bool or len(traffic) < 2:
        raise ValueError("private-way state and two approaching vehicles required")
    for item in traffic:
        if not isinstance(item, dict) or any(
            not isinstance(item.get(key), (int, float)) or
            not math.isfinite(item[key]) for key in ("distance_to_entry_m", "speed_mps")
        ) or item["speed_mps"] < 0:
            raise ValueError("original approaching-traffic geometry missing")
    # This 6 s plus 4 m controller margin is for collision avoidance only.
    approaching = any(
        item["distance_to_entry_m"] > 0 and item["speed_mps"] > 0.1 and
        item["distance_to_entry_m"] < 6.0 * item["speed_mps"] + 4.0
        for item in traffic)
    if ego_on_private_way and approaching:
        return {"throttle": 0.0, "brake": 1.0,
                "yield_request": True, "legal_safety_conclusion": None}
    scale = config["entry_speed_scale"]
    if not isinstance(scale, (int, float)) or not math.isfinite(scale) or not 0 < scale <= 1:
        raise ValueError("entry speed scale invalid")
    return {"throttle": 0.35 * scale, "brake": 0.0,
            "yield_request": False, "legal_safety_conclusion": None}
