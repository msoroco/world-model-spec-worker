"""Post-tick motorcycle turn requests from measured Native readback rows."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

from prove_turn_source import inspect_map
from turn_pair import lane_center


SOURCE = Path(__file__).resolve().parent / "authored-right-turn.xodr"


def wrap(angle):
    return (angle + math.pi) % (2 * math.pi) - math.pi


class TurnDrive:
    def __init__(self, map_bytes: bytes, target_cycles: int):
        if map_bytes != SOURCE.read_bytes() or target_cycles not in (1, 2):
            raise ValueError("Turn controller source map or cycle target differs")
        self.geometry = inspect_map(map_bytes)
        self.map_bytes = map_bytes
        self.map_sha256 = hashlib.sha256(map_bytes).hexdigest()
        self.target_cycles = target_cycles
        self.prior_frame = -1
        self.prior_phase = None
        self.initial_phase = None
        self.visited = set()
        self.stop_count = 0
        self.halt_verified = False
        self.cycles = 0
        self.road_stage = 0
        self.prior_station = None

    def step(self, row: dict) -> dict:
        frame = row.get("frame")
        phase = row.get("cross_phase")
        road = row.get("road_id")
        speed = row.get("speed_mps")
        distance = row.get("front_to_stop_reference_m")
        if (type(frame) is not int or frame != self.prior_frame + 1
                or row.get("source_map_sha256") != self.map_sha256
                or row.get("source_kind") != "native_observation"
                or row.get("ego_face") != "circular_red_green_left_arrow"
                or phase not in ("cross_green", "cross_yellow", "cross_red")
                or row.get("detector_request_present") is not True
                or row.get("detector_request_serviced") is not False
                or road not in (1, 15, 2) or row.get("lane_id") != -1
                or not isinstance(speed, (int, float)) or not math.isfinite(speed) or speed < 0
                or not isinstance(distance, (int, float)) or not math.isfinite(distance)):
            raise ValueError("Measured turn control source absent")
        stage = {1: 0, 15: 1, 2: 2}[road]
        if stage < self.road_stage or stage > self.road_stage + 1:
            raise ValueError("Turn route order differs")
        self.road_stage = stage
        if road == 1 and not self.halt_verified:
            self.stop_count = self.stop_count + 1 if speed <= .05 and 0 <= distance <= 1.5 else 0
            if self.stop_count >= 10:
                self.halt_verified = True
                self.initial_phase = phase
                self.prior_phase = phase
        elif self.halt_verified and phase != self.prior_phase:
            expected = {"cross_green": "cross_yellow", "cross_yellow": "cross_red",
                        "cross_red": "cross_green"}[self.prior_phase]
            if phase != expected:
                raise ValueError("Original cross phase skipped a transition")
            if phase == self.initial_phase:
                if self.visited != set(("cross_green", "cross_yellow", "cross_red")) - {phase}:
                    raise ValueError("Incomplete original cross phase cycle")
                self.cycles += 1
                self.visited.clear()
            else:
                self.visited.add(phase)
            self.prior_phase = phase
        occupied = row.get("conflict_body_occupied")
        if type(occupied) is not bool:
            raise ValueError("Original conflict body occupancy absent")
        if road in (15, 2) and (not self.halt_verified or self.cycles < self.target_cycles
                               or occupied):
            raise ValueError("Turn entered before stop, observed cycles or clear yield")
        station = row.get("connector_s_m")
        steer = 0.0
        if road == 15:
            if (not isinstance(station, (int, float)) or not math.isfinite(station)
                    or not 0 <= station <= self.geometry["length_m"]
                    or (self.prior_station is not None and station <= self.prior_station)):
                raise ValueError("Original connector station absent or regressed")
            expected = lane_center(station, self.map_bytes)
            x, y, heading = row.get("x_m"), row.get("y_m"), row.get("heading_rad")
            if (not all(isinstance(v, (int, float)) and math.isfinite(v)
                        for v in (x, y, heading))
                    or math.hypot(x - expected[0], y - expected[1]) > .75
                    or abs(wrap(heading - expected[2])) > .2):
                raise ValueError("Original motorcycle body left turn lane")
            ahead = lane_center(min(station + 2, self.geometry["length_m"]), self.map_bytes)
            if station < self.geometry["length_m"]:
                desired = math.atan2(ahead[1] - y, ahead[0] - x)
                steer = max(-.55, min(.55, .85 * wrap(desired - heading)))
            self.prior_station = station
        if road == 2 and (self.prior_station is None or
                          self.prior_station < self.geometry["length_m"] - .01):
            raise ValueError("Turn exit precedes connector completion")
        hold = not self.halt_verified or self.cycles < self.target_cycles or occupied
        if road == 1 and not hold and distance < 5:
            x, y, heading = row.get("x_m"), row.get("y_m"), row.get("heading_rad")
            if not all(isinstance(v, (int, float)) and math.isfinite(v)
                       for v in (x, y, heading)):
                raise ValueError("Original approach heading for turn preview absent")
            preview = lane_center(3.5, self.map_bytes)
            desired = math.atan2(preview[1] - y, preview[0] - x)
            steer = max(-.55, min(.55, .85 * wrap(desired - heading)))
        if hold:
            throttle, brake = (0.0, 1.0) if distance <= max(1.0, speed * speed / 8 + 1) else (.2, 0.0)
        else:
            throttle, brake = .3, 0.0
        self.prior_frame = frame
        return {"throttle": throttle, "brake": brake, "steer": steer,
                "measured_halt_verified": self.halt_verified,
                "observed_cycles": self.cycles, "yield_hold": occupied,
                "post_tick_request_only": True, "physical_completion_claimed": False}

    def apply(self, actor, carla, row: dict) -> dict:
        request = self.step(row)
        actor.apply_control(carla.VehicleControl(
            throttle=request["throttle"], brake=request["brake"], steer=request["steer"]))
        return request
