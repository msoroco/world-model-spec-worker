"""Exercise Native turn-readback construction and CARLA control invocation."""

import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace

from conditional_opposite_turn import construct
from conditional_turn_controller import arc_source, lane_center
from conditional_turn_drive import TurnDrive
from conditional_turn_readback import TurnReadback


HERE = Path(__file__).resolve().parent


class Box:
    def get_world_vertices(self, transform):
        x, y, z = transform.location.x, transform.location.y, transform.location.z
        return [SimpleNamespace(x=x + dx, y=y + dy, z=z + dz)
                for dx in (-.4, .4) for dy in (-.5, .5) for dz in (-.5, .5)]


class Actor:
    id = 107
    type_id = "vehicle.kawasaki.ninja"
    bounding_box = Box()

    def __init__(self, x=1.75, y=-15, yaw=90, speed=0):
        self.transform = SimpleNamespace(location=SimpleNamespace(x=x, y=y, z=1),
                                         rotation=SimpleNamespace(yaw=yaw))
        self.speed = speed
        self.controls = []

    def get_transform(self):
        return self.transform

    def get_velocity(self):
        return SimpleNamespace(x=0, y=self.speed, z=0)

    def apply_control(self, control):
        self.controls.append(control)


class FakeCarla:
    class VehicleControl:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)


def body(x, y):
    return [[x + dx, y + dy, z] for dx in (-.4, .4)
            for dy in (-.5, .5) for z in (.5, 1.5)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prove():
    road, _ = construct()
    reader = TurnReadback(road)
    actor = Actor()
    lane = SimpleNamespace(road_id=1, lane_id=-1, s=225.0)
    lights = {"red": "red", "arrow": "green", "cross": "green"}
    row = reader.row(0, 100, 0.0, actor, lane, lights, [], True, False)
    assert row["front_to_stop_reference_m"] == .5
    assert row["entered_intersection_by_body"] is False
    assert row["source_map_sha256"] == sha(HERE / "../conditional-turn/authored-right-turn.xodr")
    request = TurnDrive(road).apply(actor, FakeCarla, row)
    assert len(actor.controls) == 1 and actor.controls[0].brake == 1.0
    assert request["measured_halt_verified"] is False
    walker = {"actor_id": 701, "type_id": "walker.pedestrian.0001",
              "body_vertices_m": body(1, reader.crosswalk_y)}
    occupied = TurnReadback(road).row(0, 100, 0.0, Actor(), lane, lights,
                                    [walker], True, False)
    assert occupied["conflict_body_occupied"] is True
    source = arc_source(road)
    sequence_reader = TurnReadback(road)
    sequence_drive = TurnDrive(road)
    controls = []
    for frame in range(600):
        phase = ("green", "yellow", "red")[(frame % 120) // 40]
        if frame < 250:
            x, y, heading = 1.75, -15.0, math.pi / 2
            road_id, station, speed = 1, 225.0, 0.0
        elif frame <= 324:
            station = source["length_m"] * (frame - 250) / 74
            x, y, heading = lane_center(source, station)
            road_id, speed = 15, source["length_m"] / 3.7
        else:
            x, y, heading = 7.0 + .15 * (frame - 324), -1.75, 0.0
            road_id, station, speed = 2, .15 * (frame - 324), 3.0
        subject = Actor(x, y, math.degrees(heading), speed)
        waypoint = SimpleNamespace(road_id=road_id, lane_id=-1, s=station)
        observed = sequence_reader.row(frame, 100 + frame, frame / 20, subject,
            waypoint, {"red": "red", "arrow": "green", "cross": phase}, [], True, False)
        control = sequence_drive.apply(subject, FakeCarla, observed)
        assert len(subject.controls) == 1
        controls.append(control)
    assert controls[250]["observed_cycles"] == 2
    assert controls[250]["brake"] == 0.0
    assert controls[-1]["measured_halt_verified"] is True
    negatives = {}

    def reject(label, *, new_map=None, new_actor=None, new_lane=None,
               new_lights=None, new_people=None, present=True, serviced=False,
               index=0, native_frame=100, time=0.0):
        try:
            TurnReadback(road if new_map is None else new_map).row(
                index, native_frame, time, Actor() if new_actor is None else new_actor,
                lane if new_lane is None else new_lane,
                lights if new_lights is None else new_lights,
                [] if new_people is None else new_people, present, serviced)
        except ValueError as error:
            negatives[label] = str(error)
        else:
            raise AssertionError("Turn readback mutation accepted: " + label)

    reject("wrong_map", new_map=b"wrong map")
    reject("wrong_lane", new_lane=SimpleNamespace(road_id=1, lane_id=1, s=225.0))
    reject("wrong_road", new_lane=SimpleNamespace(road_id=13, lane_id=-1, s=0.0))
    reject("missing_detector", present=False)
    reject("serviced_detector", serviced=True)
    reject("wrong_signal", new_lights={"red": "green", "arrow": "green", "cross": "green"})
    reject("wrong_blueprint", new_actor=type("Car", (Actor,), {"type_id": "vehicle.audi.tt"})())
    reject("wrong_time", time=.2)
    reject("missing_body", new_actor=type("Missing", (Actor,), {"bounding_box":
           type("BadBox", (), {"get_world_vertices": lambda self, transform: []})()})())
    reject("unknown_participant", new_people=[{"actor_id": 702, "type_id": "static.prop",
                                               "body_vertices_m": body(1, -10)}])
    reject("duplicate_participant", new_people=[walker, walker])
    reject("missing_participant_body", new_people=[{"actor_id": 702,
            "type_id": "vehicle.audi.tt", "body_vertices_m": []}])
    return {"format": "c111071-conditional-turn-readback-cpu-v1",
            "passed": True, "synthetic_native_only": True,
            "original_native_observed": False,
            "map_sha256": hashlib.sha256(road).hexdigest(),
            "adapter_sha256": sha(HERE / "conditional_turn_readback.py"),
            "turn_drive_sha256": sha(HERE / "conditional_turn_drive.py"),
            "control_request": {"brake": request["brake"],
                                "throttle": request["throttle"],
                                "steer": request["steer"]},
            "readback_to_control_frames": len(controls),
            "first_turn_entry_frame": 250,
            "occupied_pedestrian_readback": True,
            "negative_rejections": negatives,
            "physical_completion_claimed": False}


if __name__ == "__main__":
    receipt = prove()
    path = HERE.parent / "conditional-turn/readback-proof.json"
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"passed": True,
                      "negative_rejections": len(receipt["negative_rejections"]),
                      "proof_sha256": sha(path)}, sort_keys=True))
