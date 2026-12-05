"""CPU exercise of post-tick control for both supplemental turn cases."""
import hashlib
import json
from pathlib import Path

from prove_turn_readback import trace
from turn_drive import TurnDrive
from turn_pair import SOURCE


HERE = Path(__file__).resolve().parent


class FakeCarla:
    class VehicleControl:
        def __init__(self, **values):
            self.__dict__.update(values)


class FakeActor:
    def __init__(self):
        self.controls = []

    def apply_control(self, control):
        self.controls.append(control)


def prove():
    source = SOURCE.read_bytes()
    positives = {}
    for name, entry, cycles in (("two_cycles", 250, 2), ("one_cycle", 130, 1)):
        rows = trace(entry, source)
        drive = TurnDrive(source, cycles)
        actor = FakeActor()
        requests = [drive.apply(actor, FakeCarla, row) for row in rows]
        if (len(actor.controls) != 600 or requests[entry]["observed_cycles"] != cycles
                or requests[entry]["brake"] != 0.0
                or not any(abs(req["steer"]) > .01 for req in requests[entry:entry + 80])):
            raise AssertionError("Post-tick turn control differs")
        positives[name] = {"control_requests": len(requests),
                           "entry_frame": entry, "observed_cycles_at_entry": cycles,
                           "steering_during_turn": True}
    base = trace(250, source)
    negatives = {}
    def reject(name, frame, change, target=2):
        drive = TurnDrive(source, target)
        altered = [dict(row) for row in base[:frame + 1]]
        altered[frame].update(change)
        try:
            for row in altered:
                drive.step(row)
        except ValueError as exc:
            negatives[name] = str(exc)
        else:
            raise AssertionError("Damaged control source accepted: " + name)
    reject("one_cycle_early_entry", 130, {"road_id": 15, "connector_s_m": 0.0})
    reject("occupied_entry", 250, {"conflict_body_occupied": True})
    reject("serviced_detector", 100, {"detector_request_serviced": True})
    reject("wrong_signal", 100, {"ego_face": "circular_red"})
    reject("wrong_map", 100, {"source_map_sha256": "0" * 64})
    reject("missing_frame", 100, {"frame": 102})
    reject("wrong_lane", 270, {"lane_id": 1})
    reject("off_path", 270, {"x_m": 50.0})
    reject("regressed_station", 270, {"connector_s_m": base[269]["connector_s_m"]})
    reject("premature_exit", 270, {"road_id": 2})
    return {"format": "c111586-turn-drive-cpu-v1", "cases": positives,
            "negative_mutations_rejected": negatives,
            "source_sha256": hashlib.sha256(source).hexdigest(),
            "provenance_kind": "synthetic_native_shaped_diagnostic",
            "original_native_observed": False, "physical_completion_claimed": False}


if __name__ == "__main__":
    result = prove()
    target = HERE / "turn-drive-proof.json"
    target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"cases": len(result["cases"]),
                      "negative_mutations_rejected": len(result["negative_mutations_rejected"]),
                      "receipt_sha256": hashlib.sha256(target.read_bytes()).hexdigest()},
                     sort_keys=True))
