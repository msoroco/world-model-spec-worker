"""CPU proof of the source-gated entry controller across all draft candidates."""
import json

from entry_construction import CASES, FALLBACKS, construction
from entry_controller import native_request, request


SOURCE = "a" * 64
REVIEW = "b" * 64


def prove():
    positives = 0
    negatives = 0
    native_checks = 0
    for condition in CASES:
        for candidate in FALLBACKS:
            config = construction(condition, candidate)
            hold = request(config, 0, 0.0, None, SOURCE, SOURCE)
            assert hold["brake"] == 1 and not hold["movement_authorized"]
            review = {"case_id": config["case_id"], "frame": 0,
                      "boundary_sha256": SOURCE, "traffic_source_sha256": SOURCE,
                      "review_sha256": REVIEW, "reviewed_before_movement": True,
                      "permits_movement": True}
            move = request(config, 0, 0.0, review, SOURCE, SOURCE)
            assert move["movement_authorized"] and move["brake"] == 0
            assert move["speed_scale"] == config["entry_speed_scale"]
            denied = request(config, 0, 0.0,
                             dict(review, permits_movement=False), SOURCE, SOURCE)
            assert denied["brake"] == 1 and not denied["movement_authorized"]
            close = [{"distance_to_entry_m": 5.0, "speed_mps": 8.0},
                     {"distance_to_entry_m": 80.0, "speed_mps": 8.0}]
            clear = [{"distance_to_entry_m": 80.0, "speed_mps": 8.0},
                     {"distance_to_entry_m": 120.0, "speed_mps": 8.0}]
            hold_native = native_request(config, True, close)
            move_native = native_request(config, True, clear)
            assert hold_native["brake"] == 1 and hold_native["yield_request"]
            assert move_native["brake"] == 0 and not move_native["yield_request"]
            assert move_native["throttle"] == 0.35 * config["entry_speed_scale"]
            assert hold_native["legal_safety_conclusion"] is None
            assert move_native["legal_safety_conclusion"] is None
            native_checks += 1
            positives += 1
            for damaged in (dict(review, frame=1),
                            dict(review, boundary_sha256="c" * 64),
                            dict(review, reviewed_before_movement=False),
                            dict(review, review_sha256="not-a-hash"),
                            dict(review, permits_movement="yes")):
                try:
                    request(config, 0, 0.0, damaged, SOURCE, SOURCE)
                except ValueError:
                    negatives += 1
                else:
                    raise AssertionError("damaged pre-movement review accepted")
    return {"candidate_positive_checks": positives,
            "damaged_review_rejections": negatives,
            "native_hold_and_clear_checks": native_checks,
            "legal_gap_cutoff_used": False,
            "physical_entry_claimed": False}


if __name__ == "__main__":
    print(json.dumps(prove(), sort_keys=True))
