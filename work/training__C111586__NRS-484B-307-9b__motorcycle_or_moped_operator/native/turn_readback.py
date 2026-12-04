"""Extract original Native turn, signal and participant rows after each tick."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from prove_turn_source import inspect_map


SOURCE = Path(__file__).resolve().parent / "authored-right-turn.xodr"


def require(condition, message):
    if not condition:
        raise ValueError(message)


class TurnReadback:
    def __init__(self, map_bytes: bytes):
        require(map_bytes == SOURCE.read_bytes(), "Turn readback binds another source map")
        inspect_map(map_bytes)
        root = ET.fromstring(map_bytes)
        approach = root.find("road[@id='1']")
        geometry = approach.find("planView/geometry")
        objects = {item.get("id"): item for item in approach.findall("objects/object")}
        require(set(("501", "502", "504")) <= set(objects), "Turn stop and detector source absent")
        origin_y = float(geometry.get("y"))
        self.stop_y = origin_y + float(objects["502"].get("s"))
        self.crosswalk_y = origin_y + float(objects["501"].get("s"))
        self.junction_y = origin_y + float(approach.get("length"))
        self.map_sha256 = hashlib.sha256(map_bytes).hexdigest()
        self.first_frame = None
        self.first_time = None

    def row(self, index, native_frame, native_time_s, actor, waypoint,
            signal_states, participants, detector):
        if (type(index) is not int or not 0 <= index < 600 or type(native_frame) is not int
                or not isinstance(native_time_s, (int, float)) or not math.isfinite(native_time_s)):
            raise ValueError("Original Native frame or timestamp absent")
        if self.first_frame is None:
            self.first_frame, self.first_time = native_frame, native_time_s
        require(native_frame == self.first_frame + index and
                abs(native_time_s - self.first_time - index / 20) <= 1e-4,
                "Original Native frame/time sequence differs")
        blueprint = str(getattr(actor, "type_id", "")).lower()
        require(blueprint.startswith("vehicle.") and
                any(token in blueprint for token in ("harley", "kawasaki", "yamaha", "vespa")),
                "Original motorcycle or moped type absent")
        require(type(getattr(actor, "id", None)) is int and waypoint is not None and
                waypoint.road_id in (1, 15, 2) and waypoint.lane_id == -1,
                "Original actor or turn waypoint differs")
        require(isinstance(signal_states, dict) and
                signal_states.get("red") == "red" and signal_states.get("arrow") == "green" and
                signal_states.get("cross") in ("green", "yellow", "red"),
                "Governing original signal state absent")
        require(isinstance(detector, dict) and detector.get("source_device_id") == "504" and
                detector.get("request_present") is True and detector.get("request_serviced") is False,
                "Original failed detector request readback absent")
        transform = actor.get_transform()
        velocity = actor.get_velocity()
        vertices = actor.bounding_box.get_world_vertices(transform)
        require(len(vertices) == 8, "Original full motorcycle body absent")
        body = [[float(v.x), float(v.y), float(v.z)] for v in vertices]
        require(all(math.isfinite(value) for vertex in body for value in vertex),
                "Original motorcycle body coordinate invalid")
        center = transform.location
        speed = math.sqrt(velocity.x**2 + velocity.y**2 + velocity.z**2)
        heading = math.radians(transform.rotation.yaw)
        require(all(math.isfinite(value) for value in (center.x, center.y, center.z, speed, heading)),
                "Original motorcycle motion invalid")
        require(abs(sum(v[0] for v in body) / 8 - center.x) <= .1 and
                abs(sum(v[1] for v in body) / 8 - center.y) <= .1,
                "Original body and reported center differ")
        require(isinstance(participants, list), "Original participant inventory absent")
        occupied = False
        identities = set()
        for part in participants:
            require(isinstance(part, dict) and type(part.get("actor_id")) is int and
                    part["actor_id"] not in identities and
                    str(part.get("type_id", "")).startswith(("walker.pedestrian.", "vehicle.")),
                    "Original participant identity or type differs")
            identities.add(part["actor_id"])
            points = part.get("body_vertices_m")
            require(isinstance(points, list) and len(points) == 8 and
                    all(isinstance(v, list) and len(v) == 3 and
                        all(isinstance(x, (int, float)) and math.isfinite(x) for x in v)
                        for v in points), "Original participant full body absent")
            xs, ys = [v[0] for v in points], [v[1] for v in points]
            if part["type_id"].startswith("walker.pedestrian."):
                occupied |= max(xs) >= -3.5 and min(xs) <= 3.5 and \
                    max(ys) >= self.crosswalk_y - 1 and min(ys) <= self.crosswalk_y + 1
            else:
                occupied |= max(xs) >= -7 and min(xs) <= 7 and max(ys) >= self.junction_y and min(ys) <= 7
        return {"frame": index, "native_frame": native_frame, "time_s": native_time_s,
                "source_kind": "native_observation", "actor_id": actor.id,
                "blueprint_id": blueprint, "road_id": waypoint.road_id,
                "lane_id": waypoint.lane_id, "connector_s_m": waypoint.s if waypoint.road_id == 15 else None,
                "x_m": float(center.x), "y_m": float(center.y), "z_m": float(center.z),
                "heading_rad": heading, "speed_mps": speed,
                "body_vertices_m": body,
                "front_to_stop_reference_m": self.stop_y - max(v[1] for v in body),
                "ego_face": "circular_red_green_left_arrow",
                "cross_phase": "cross_" + signal_states["cross"],
                "signal_states": dict(signal_states), "detector_readback": dict(detector),
                "detector_request_present": True, "detector_request_serviced": False,
                "conflict_body_occupied": bool(occupied),
                "participant_actor_ids": sorted(identities),
                "source_map_sha256": self.map_sha256,
                "physical_completion_claimed": False}
