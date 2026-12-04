"""CPU positive and negative tests of independent saved turn comparison."""
import copy
import hashlib
import json
from pathlib import Path

from prove_turn_readback import trace
from turn_comparison import ONE, TWO, compare
from turn_pair import SOURCE


HERE = Path(__file__).resolve().parent


def prove():
    source = SOURCE.read_bytes()
    two = trace(250, source)
    one = trace(130, source)
    camera = hashlib.sha256(b"synchronized-four-view-30-second-C111586").hexdigest()
    two_meta = {"case_id": TWO, "capture_id": "synthetic-two", "camera_plan_sha256": camera}
    one_meta = {"case_id": ONE, "capture_id": "synthetic-one", "camera_plan_sha256": camera}
    positive = compare(two, one, two_meta, one_meta, source)
    negatives = {}

    def reject(name, *, two_change=None, one_change=None, two_meta_change=None,
               one_meta_change=None, swap=False):
        a, b = copy.deepcopy(two), copy.deepcopy(one)
        am, bm = dict(two_meta), dict(one_meta)
        if two_change:
            index, values = two_change
            a[index].update(values)
        if one_change:
            index, values = one_change
            b[index].update(values)
        am.update(two_meta_change or {})
        bm.update(one_meta_change or {})
        if swap:
            a, b = b, a
        try:
            compare(a, b, am, bm, source)
        except ValueError as exc:
            negatives[name] = str(exc)
        else:
            raise AssertionError("Damaged comparison accepted: " + name)
    reject("map_changed", two_change=(100, {"source_map_sha256": "0" * 64}))
    reject("actor_changed", one_change=(100, {"blueprint_id": "vehicle.audi.tt"}))
    reject("detector_changed", one_change=(100, {"detector_readback": {"source_device_id": "999"}}))
    reject("signal_changed", one_change=(100, {"signal_states": {"red": "green", "arrow": "green"}}))
    reject("camera_changed", one_meta_change={"camera_plan_sha256": "0" * 64})
    reject("duplicate_capture", one_meta_change={"capture_id": "synthetic-two"})
    reject("wrong_case", one_meta_change={"case_id": TWO})
    reject("missing_frame", one_change=(100, {"native_frame": 0}))
    reject("wrong_cycle_contrast", swap=True)
    reject("occupied_junction", two_change=(270, {"conflict_body_occupied": True}))
    return {"format": "c111586-turn-comparison-cpu-proof-v1",
            "positive": positive, "negative_mutations_rejected": negatives,
            "provenance_kind": "synthetic_native_shaped_diagnostic",
            "original_native_observed": False, "physical_completion_claimed": False,
            "selected_delivery_proved": False}


if __name__ == "__main__":
    result = prove()
    path = HERE / "turn-comparison-proof.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"positive": result["positive"]["software_comparison_passed"],
                      "negative_mutations_rejected": len(result["negative_mutations_rejected"]),
                      "receipt_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}, sort_keys=True))
