"""Post-tick Native control proposal for the unallocated opposite turn.

The caller supplies only measured actor, signal and participant readbacks. This
controller can apply a CARLA VehicleControl when an eligible cell is authorized;
it does not modify the selected frozen straight capture.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from conditional_opposite_turn import construct
from conditional_turn_controller import arc_source, lane_center


HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent


def wrap(angle: float) -> float:
    return (angle + math.pi) % (2 * math.pi) - math.pi


class TurnDrive:
    def __init__(self, map_bytes: bytes):
        expected, _ = construct()
        if map_bytes != expected:
            raise ValueError("Conditional turn controller binds another source map")
        self.source = arc_source(map_bytes)
        self.prior_frame = None
        self.prior_phase = None
        self.stop_count = 0
        self.halt_verified = False
        self.phase_start = None
        self.visited = set()
        self.cycles = 0
        self.entered = False
        self.prior_road_id = None
        self.prior_station = None
        self.prior_speed = None

    def step(self, row: dict) -> dict:
        frame = row.get("video_frame")
        time_s = row.get("time_s")
        phase = row.get("cross_phase_observed")
        center = row.get("center_m")
        speed = row.get("speed_mps")
        front = row.get("front_to_stop_reference_m")
        heading = row.get("heading_rad")
        road_id = row.get("road_id")
        if (type(frame) is not int or type(time_s) not in (int, float) or
                not math.isfinite(time_s) or abs(time_s - frame / 20) > 1e-4 or
                (self.prior_frame is not None and
                                      frame != self.prior_frame + 1) or
                row.get("source_map_sha256") != self.source["map_sha256"] or
                row.get("ego_face_observed") != "circular_red_green_left_arrow" or
                phase not in ("cross_green", "cross_yellow", "cross_red") or
                row.get("lane_id") != -1 or road_id not in (1, 15, 2) or
                not isinstance(center, list) or len(center) != 3 or
                not all(type(v) in (int, float) and math.isfinite(v) for v in center) or
                not all(type(v) in (int, float) and math.isfinite(v)
                        for v in (speed, front, heading)) or speed < 0 or
                type(row.get("entered_intersection_by_body")) is not bool or
                type(row.get("conflict_body_occupied")) is not bool or
                row.get("detector_request_present") is not True or
                row.get("detector_request_serviced") is not False):
            raise ValueError("Conditional turn measured Native control source absent")
        if self.prior_frame is None and frame != 0:
            raise ValueError("Conditional turn controller must start at frame zero")
        if road_id == 1 and row["entered_intersection_by_body"]:
            raise ValueError("Conditional turn source road differs from body entry")
        if road_id in (15, 2) and not row["entered_intersection_by_body"]:
            raise ValueError("Conditional turn connector or exit precedes body entry")
        if row["entered_intersection_by_body"] and (not self.halt_verified or
                self.cycles < 2 or row["conflict_body_occupied"]):
            raise ValueError("Conditional turn entered before measured stop, cycles or yield")
        if self.entered and not row["entered_intersection_by_body"]:
            raise ValueError("Conditional turn body entry reversed")
        self.entered = self.entered or row["entered_intersection_by_body"]
        if not self.entered and 0 <= front <= 1.5 and speed <= .05:
            self.stop_count += 1
        elif not self.halt_verified:
            self.stop_count = 0
        if self.stop_count >= 10 and not self.halt_verified:
            self.halt_verified = True
            self.phase_start = phase
            self.prior_phase = phase
        elif self.halt_verified and phase != self.prior_phase:
            expected = {"cross_green": "cross_yellow", "cross_yellow": "cross_red",
                        "cross_red": "cross_green"}[self.prior_phase]
            if phase != expected:
                raise ValueError("Conditional turn observed phase sequence differs")
            if phase == self.phase_start:
                if self.visited != ({"cross_green", "cross_yellow", "cross_red"} -
                                    {self.phase_start}):
                    raise ValueError("Conditional turn incomplete observed cycle")
                self.cycles += 1
                self.visited.clear()
            else:
                self.visited.add(phase)
            self.prior_phase = phase
        hold = not self.halt_verified or self.cycles < 2 or row["conflict_body_occupied"]
        if road_id == 15:
            station = row.get("connector_s_m")
            if (type(station) not in (int, float) or not math.isfinite(station) or
                    not 0 <= station <= self.source["length_m"]):
                raise ValueError("Conditional turn connector waypoint station absent")
            if self.prior_road_id == 1:
                if station > .5:
                    raise ValueError("Conditional turn skipped connector entrance")
            elif self.prior_road_id == 15:
                if station < self.prior_station or station - self.prior_station > 2.0:
                    raise ValueError("Conditional turn connector progress differs")
                interval_speed = (station - self.prior_station) * 20
                if (abs(speed - interval_speed) > .25 or
                        abs(self.prior_speed - interval_speed) > .25):
                    raise ValueError("Conditional turn measured speed and connector progress differ")
            else:
                raise ValueError("Conditional turn connector has no approach")
            expected = lane_center(self.source, station)
            if (math.hypot(center[0] - expected[0], center[1] - expected[1]) > .75 or
                    abs(wrap(heading - expected[2])) > .2):
                raise ValueError("Conditional turn original actor leaves source lane")
            target = lane_center(self.source, min(self.source["length_m"], station + 2))
            desired = math.atan2(target[1] - center[1], target[0] - center[0])
            steer = max(-.55, min(.55, .85 * wrap(desired - heading)))
        else:
            steer = 0.0
            if road_id == 1 and self.prior_road_id in (15, 2):
                raise ValueError("Conditional turn returned to approach after body entry")
            if road_id == 2 and (self.prior_road_id != 15 or
                                 self.prior_station < self.source["length_m"] - .5):
                raise ValueError("Conditional turn reached exit before connector completion")
        if hold:
            throttle, brake = (0.0, 1.0) if front <= max(1.0, speed * speed / 8 + 1) else (.2, 0.0)
        else:
            throttle, brake = .3, 0.0
        self.prior_frame = frame
        self.prior_road_id = road_id
        self.prior_station = station if road_id == 15 else None
        self.prior_speed = speed
        return {"throttle": throttle, "brake": brake, "steer": steer,
                "observed_cycles": self.cycles, "measured_halt_verified": self.halt_verified,
                "yield_hold": bool(row["conflict_body_occupied"]),
                "source_map_sha256": self.source["map_sha256"],
                "physical_completion_claimed": False}

    def apply(self, actor, carla, row: dict) -> dict:
        request = self.step(row)
        actor.apply_control(carla.VehicleControl(throttle=request["throttle"],
                                                 brake=request["brake"],
                                                 steer=request["steer"]))
        return request


def prove() -> dict:
    map_bytes, binding = construct()
    source = arc_source(map_bytes)

    class FakeCarla:
        class VehicleControl:
            def __init__(self, **kwargs):
                self.__dict__.update(kwargs)

    class FakeActor:
        def __init__(self):
            self.requests = []

        def apply_control(self, control):
            self.requests.append(control)

    actor = FakeActor()
    drive = TurnDrive(map_bytes)
    rows = []
    for frame in range(325):
        phase = ("cross_green", "cross_yellow", "cross_red")[(frame % 120) // 40]
        turn = frame >= 250
        station = source["length_m"] * (frame - 250) / 74 if turn else None
        x, y, heading = lane_center(source, station) if turn else (1.75, -15.0, math.pi / 2)
        rows.append({"video_frame": frame, "time_s": frame / 20,
                     "source_map_sha256": source["map_sha256"],
                     "ego_face_observed": "circular_red_green_left_arrow",
                     "cross_phase_observed": phase, "road_id": 15 if turn else 1,
                     "lane_id": -1, "center_m": [x, y, .5],
                     "speed_mps": source["length_m"] / 3.7 if turn else 0.0 if frame >= 15 else 3.0,
                     "front_to_stop_reference_m": -1.0 if turn else .5,
                     "heading_rad": heading, "connector_s_m": station,
                     "entered_intersection_by_body": turn,
                     "conflict_body_occupied": False,
                     "detector_request_present": True,
                     "detector_request_serviced": False})
    requests = [drive.apply(actor, FakeCarla, row) for row in rows]
    if (len(actor.requests) != len(rows) or requests[250]["observed_cycles"] != 2 or
            requests[250]["brake"] != 0 or not any(abs(req["steer"]) > .01
                                                       for req in requests[250:324])):
        raise AssertionError("Conditional turn Native control request differs")
    negatives = {}

    def reject(name, frame, change):
        replay = TurnDrive(map_bytes)
        altered = [dict(row) for row in rows[:frame + 1]]
        altered[frame].update(change)
        try:
            for row in altered:
                replay.step(row)
        except ValueError as error:
            negatives[name] = str(error)
        else:
            raise AssertionError("Conditional turn control mutation accepted: " + name)

    reject("wrong_map", 100, {"source_map_sha256": "0" * 64})
    reject("missing_frame", 100, {"video_frame": 102})
    reject("missing_time", 100, {"time_s": None})
    reject("wrong_time", 100, {"time_s": 4.9})
    reject("wrong_signal", 100, {"ego_face_observed": "red_only"})
    reject("detector_serviced", 100, {"detector_request_serviced": True})
    reject("early_entry", 130, {"road_id": 15, "entered_intersection_by_body": True,
                                "connector_s_m": 0.0})
    reject("occupied_entry", 250, {"conflict_body_occupied": True})
    reject("wrong_lane", 270, {"lane_id": 1})
    reject("off_path", 270, {"center_m": [50.0, 50.0, .5]})
    reject("missing_station", 270, {"connector_s_m": None})
    reject("jumped_station", 270, {"connector_s_m": source["length_m"]})
    reject("speed_progress_mismatch", 270, {"speed_mps": 0.0})
    reject("premature_exit", 270, {"road_id": 2})
    return {"format": "c111071-conditional-turn-drive-proof-v1",
            "selected": False, "map_sha256": source["map_sha256"],
            "frozen_binding": binding, "requested_frames": len(requests),
            "turn_requests": 75, "observed_cycles_at_entry": requests[250]["observed_cycles"],
            "controlled_negatives_rejected": negatives,
            "original_native_observed": False,
            "actor_eligible_binding_verified": False,
            "physical_completion_claimed": False}


if __name__ == "__main__":
    receipt = prove()
    target = PACKAGE / "conditional-turn" / "drive-proof.json"
    target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"requested_frames": receipt["requested_frames"],
                      "turn_requests": receipt["turn_requests"],
                      "negative_count": len(receipt["controlled_negatives_rejected"])}))
