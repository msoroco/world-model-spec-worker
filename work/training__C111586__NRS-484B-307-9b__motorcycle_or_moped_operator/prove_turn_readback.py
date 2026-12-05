"""Exercise original-shaped turn readback with two synthetic 600-tick traces."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace

from turn_pair import SOURCE, lane_center, measure
from turn_readback import TurnReadback


HERE = Path(__file__).resolve().parent


class Box:
    def get_world_vertices(self, transform):
        p = transform.location
        return [SimpleNamespace(x=p.x + dx, y=p.y + dy, z=p.z + dz)
                for dx in (-.4, .4) for dy in (-.5, .5) for dz in (-.5, .5)]


class Actor:
    id = 107
    type_id = "vehicle.kawasaki.ninja"
    bounding_box = Box()

    def __init__(self, x, y, heading, speed):
        self.transform = SimpleNamespace(
            location=SimpleNamespace(x=x, y=y, z=1.0),
            rotation=SimpleNamespace(yaw=math.degrees(heading)))
        self.velocity = SimpleNamespace(x=speed * math.cos(heading),
                                        y=speed * math.sin(heading), z=0.0)

    def get_transform(self):
        return self.transform

    def get_velocity(self):
        return self.velocity


def trace(entry, map_bytes):
    reader = TurnReadback(map_bytes)
    rows = []
    length = 7 * math.pi / 2
    for frame in range(600):
        phase = ("green", "yellow", "red")[(frame % 120) // 40]
        if frame < entry:
            x, y, heading = 1.75, -15.0, math.pi / 2
            road, station, speed = 1, 225.0, 1.0 if frame < 20 else 0.0
        elif frame <= entry + 80:
            station = length * (frame - entry) / 80
            x, y, heading = lane_center(station, map_bytes)
            road, speed = 15, 3.0
        else:
            x, y, heading = 7.0 + .15 * (frame - entry - 80), -1.75, 0.0
            road, station, speed = 2, .15 * (frame - entry - 80), 3.0
        row = reader.row(frame, 4200 + frame, 500 + frame / 20,
                         Actor(x, y, heading, speed),
                         SimpleNamespace(road_id=road, lane_id=-1, s=station),
                         {"red": "red", "arrow": "green", "cross": phase}, [],
                         {"source_device_id": "504", "request_present": True,
                          "request_serviced": False})
        rows.append(row)
    return rows


def prove():
    map_bytes = SOURCE.read_bytes()
    two = trace(250, map_bytes)
    one = trace(130, map_bytes)
    positives = {"two_cycles": measure(two, 2, map_bytes),
                 "one_cycle": measure(one, 1, map_bytes)}
    negatives = {}
    actor = Actor(1.75, -15, math.pi / 2, 0.0)
    lane = SimpleNamespace(road_id=1, lane_id=-1, s=225.0)
    signals = {"red": "red", "arrow": "green", "cross": "green"}
    detector = {"source_device_id": "504", "request_present": True,
                "request_serviced": False}
    args = (0, 4200, 500.0, actor, lane, signals, [], detector)
    def reject(name, changed):
        values = list(args)
        for index, replacement in changed.items():
            values[index] = replacement
        try:
            TurnReadback(map_bytes).row(*values)
        except ValueError as exc:
            negatives[name] = str(exc)
        else:
            raise AssertionError("Damaged original-shaped readback accepted: " + name)
    reject("wrong_blueprint", {3: type("Car", (Actor,), {"type_id": "vehicle.audi.tt"})(1.75, -15, math.pi / 2, 0)})
    reject("wrong_lane", {4: SimpleNamespace(road_id=1, lane_id=1, s=225.0)})
    reject("wrong_signal", {5: {"red": "green", "arrow": "green", "cross": "green"}})
    reject("serviced_detector", {7: {**detector, "request_serviced": True}})
    reject("wrong_detector_id", {7: {**detector, "source_device_id": "999"}})
    reject("missing_body", {3: type("NoBody", (Actor,), {"bounding_box":
            type("Empty", (), {"get_world_vertices": lambda self, transform: []})()})(1.75, -15, math.pi / 2, 0)})
    reject("missing_participant_body", {6: [{"actor_id": 701,
            "type_id": "walker.pedestrian.0001", "body_vertices_m": []}]})
    reject("duplicate_participant", {6: [{"actor_id": 701,
            "type_id": "walker.pedestrian.0001", "body_vertices_m": [[0, -10, 1]] * 8}] * 2})
    try:
        TurnReadback(b"wrong map")
    except ValueError as exc:
        negatives["wrong_map"] = str(exc)
    else:
        raise AssertionError("Wrong map accepted")
    occupied = TurnReadback(map_bytes).row(0, 4200, 500.0, actor, lane, signals,
        [{"actor_id": 701, "type_id": "walker.pedestrian.0001",
          "body_vertices_m": [[dx, -10 + dy, 1] for dx in (-.3, .3)
                              for dy in (-.3, .3) for _ in range(2)]}], detector)
    if occupied["conflict_body_occupied"] is not True:
        raise AssertionError("Original pedestrian body occupancy missed")
    return {"format": "c111586-turn-readback-cpu-v1",
            "source_sha256": hashlib.sha256(map_bytes).hexdigest(),
            "two_case_600_frame_measurements": positives,
            "negative_mutations_rejected": negatives,
            "occupied_pedestrian_body_detected": True,
            "provenance_kind": "synthetic_native_shaped_diagnostic",
            "original_native_observed": False, "physical_completion_claimed": False}


if __name__ == "__main__":
    receipt = prove()
    path = HERE / "turn-readback-proof.json"
    path.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"cases": len(receipt["two_case_600_frame_measurements"]),
                      "negative_mutations_rejected": len(receipt["negative_mutations_rejected"]),
                      "receipt_sha256": hashlib.sha256(path.read_bytes()).hexdigest()},
                     sort_keys=True))
