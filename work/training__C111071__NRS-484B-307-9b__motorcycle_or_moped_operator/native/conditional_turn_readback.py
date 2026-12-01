"""Build source-bound turn-control rows from post-tick Native actor readback.

This adapter is unselected until a motorcycle/moped turn cell is authorized.
It never substitutes a command, fixture label or review for an observation.
"""

from __future__ import annotations

import hashlib
import math
import xml.etree.ElementTree as ET

from conditional_opposite_turn import construct
from runner import capture_row


def require(ok, message):
    if not ok:
        raise ValueError(message)


class TurnReadback:
    def __init__(self, map_bytes: bytes):
        expected, _ = construct()
        require(map_bytes == expected, "Conditional turn readback binds another map")
        root = ET.fromstring(map_bytes)
        approach = root.find("road[@id='1']")
        geometry = approach.find("planView/geometry")
        objects = {row.get("id"): row for row in approach.findall("objects/object")}
        require(set(("501", "502", "504")).issubset(objects) and
                abs(float(geometry.get("hdg")) - math.pi / 2) <= 1e-6,
                "Conditional turn approach and stop source absent")
        origin_y = float(geometry.get("y"))
        self.stop_y = origin_y + float(objects["502"].get("s"))
        self.crosswalk_y = origin_y + float(objects["501"].get("s"))
        self.junction_y = origin_y + float(approach.get("length"))
        self.map_sha256 = hashlib.sha256(map_bytes).hexdigest()
        self.entered = False
        self.last_frame = None

    def row(self, index, native_frame, elapsed_s, actor, waypoint, signal_state,
            participants, detector_request_present, detector_request_serviced):
        """Return the measured row expected by TurnDrive.step after a world tick."""
        source = capture_row(index, native_frame, elapsed_s, actor, waypoint, signal_state)
        blueprint = str(source.get("blueprint_id", "")).lower()
        require(blueprint.startswith("vehicle.") and
                any(token in blueprint for token in ("harley", "kawasaki", "yamaha", "vespa")),
                "Conditional turn motorcycle or moped blueprint absent")
        require(math.isfinite(source["speed_mps"]) and
                abs(elapsed_s - index / 20) <= 1e-4,
                "Conditional turn original speed or 20 Hz time differs")
        require(self.last_frame is None or native_frame == self.last_frame + 1,
                "Conditional turn original Native frame gap")
        require(source["road_id"] in (1, 15, 2) and source["lane_id"] == -1,
                "Conditional turn original route or lane differs")
        require(detector_request_present is True and detector_request_serviced is False,
                "Conditional turn detector readback absent or serviced")
        require(signal_state.get("red") == "red" and
                signal_state.get("arrow") == "green" and
                signal_state.get("cross") in ("green", "yellow", "red"),
                "Conditional turn governing signal readback absent")
        require(isinstance(participants, list),
                "Conditional turn participant readback absent")
        body = source["body_vertices_m"]
        require(all(len(vertex) == 3 and
                    all(type(value) in (int, float) and math.isfinite(value)
                        for value in vertex) for vertex in body),
                "Conditional turn original full body invalid")
        xs = [vertex[0] for vertex in body]
        ys = [vertex[1] for vertex in body]
        front = max(ys)
        intersects_junction = (max(xs) >= -7 and min(xs) <= 7 and
                               max(ys) >= self.junction_y and min(ys) <= 7)
        self.entered = self.entered or intersects_junction
        if source["road_id"] in (15, 2):
            require(self.entered, "Conditional turn connector precedes body intersection")
        if source["road_id"] == 1:
            require(not self.entered, "Conditional turn approach body entered junction")
        occupied = False
        participant_ids = set()
        for participant in participants:
            require(isinstance(participant, dict) and
                    type(participant.get("actor_id")) is int and
                    participant["actor_id"] not in participant_ids and
                    isinstance(participant.get("type_id"), str) and
                    participant["type_id"].startswith(("walker.pedestrian.", "vehicle.")),
                    "Conditional turn participant identity or type absent")
            participant_ids.add(participant["actor_id"])
            vertices = participant.get("body_vertices_m")
            require(isinstance(vertices, list) and len(vertices) == 8 and
                    all(isinstance(vertex, list) and len(vertex) == 3 and
                        all(type(value) in (int, float) and math.isfinite(value)
                            for value in vertex) for vertex in vertices),
                    "Conditional turn participant original body absent")
            px = [vertex[0] for vertex in vertices]
            py = [vertex[1] for vertex in vertices]
            if participant["type_id"].startswith("walker.pedestrian."):
                occupied |= (max(px) >= -3.5 and min(px) <= 3.5 and
                             max(py) >= self.crosswalk_y - 1 and
                             min(py) <= self.crosswalk_y + 1)
            else:
                occupied |= (max(px) >= -7 and min(px) <= 7 and
                             max(py) >= self.junction_y and min(py) <= 7)
        transform = actor.get_transform()
        heading = math.radians(transform.rotation.yaw)
        require(math.isfinite(heading), "Conditional turn original heading absent")
        station = waypoint.s if source["road_id"] == 15 else None
        if station is not None:
            require(type(station) in (int, float) and math.isfinite(station),
                    "Conditional turn connector station absent")
        self.last_frame = native_frame
        return {**source, "source_map_sha256": self.map_sha256,
                "ego_face_observed": "circular_red_green_left_arrow",
                "cross_phase_observed": "cross_" + signal_state["cross"],
                "front_to_stop_reference_m": self.stop_y - front,
                "heading_rad": heading, "connector_s_m": station,
                "entered_intersection_by_body": self.entered,
                "conflict_body_occupied": occupied,
                "detector_request_present": detector_request_present,
                "detector_request_serviced": detector_request_serviced,
                "participant_actor_ids": sorted(participant_ids),
                "physical_completion_claimed": False}
