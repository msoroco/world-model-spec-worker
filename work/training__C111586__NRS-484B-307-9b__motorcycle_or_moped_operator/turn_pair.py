"""Measure the supplemental turn pair from source-shaped saved Native rows.

The diagnostic fixture is synthetic. An original capture must supply these rows
before any physical or legal conclusion can be made.
"""
from __future__ import annotations

import math
from pathlib import Path
import xml.etree.ElementTree as ET

from prove_turn_source import inspect_map


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "authored-right-turn.xodr"
FRAMES = 600
RATE_HZ = 20
PHASES = ("cross_green", "cross_yellow", "cross_red")


def lane_center(s: float, map_bytes: bytes) -> tuple[float, float, float]:
    inspect_map(map_bytes)
    root = ET.fromstring(map_bytes)
    arc = root.find("road[@id='15']/planView/geometry")
    assert arc is not None
    length = float(arc.get("length"))
    if not isinstance(s, (int, float)) or not math.isfinite(s) or not 0 <= s <= length:
        raise ValueError("Connector station outside sourced turn")
    k = float(arc.find("arc").get("curvature"))
    h0 = float(arc.get("hdg"))
    h = h0 + k * s
    x = float(arc.get("x")) + (math.sin(h) - math.sin(h0)) / k
    y = float(arc.get("y")) - (math.cos(h) - math.cos(h0)) / k
    width = float(root.find("road[@id='15']/lanes/laneSection/right/lane[@id='-1']/width").get("a"))
    if not math.isclose(width, 3.5):
        raise ValueError("Turn lane width differs")
    return x + width / 2 * math.sin(h), y - width / 2 * math.cos(h), h


def measure(rows: list[dict], target_cycles: int, map_bytes: bytes) -> dict:
    """Check exact timing, detector failure, yield and connector body route."""
    geometry = inspect_map(map_bytes)
    if target_cycles not in (1, 2) or len(rows) != FRAMES:
        raise ValueError("Expected one of two exact 600-frame turn cases")
    first_native = rows[0].get("native_frame")
    first_time = rows[0].get("time_s")
    if (type(first_native) is not int or not isinstance(first_time, (int, float))
            or not math.isfinite(first_time)):
        raise ValueError("Original Native frame and time origin absent")
    phase_at_stop = None
    prior_phase = None
    visited = set()
    cycle_ends = []
    entry = None
    stop_start = None
    road_stage = 0
    last_station = -1.0
    connector_count = 0
    for index, row in enumerate(rows):
        elapsed = row.get("time_s")
        if (row.get("frame") != index or row.get("native_frame") != first_native + index
                or not isinstance(elapsed, (int, float)) or not math.isfinite(elapsed)
                or not math.isclose(elapsed, first_time + index / RATE_HZ, abs_tol=1e-4)
                or row.get("ego_face") != "circular_red_green_left_arrow"
                or row.get("cross_phase") not in PHASES
                or row.get("detector_request_present") is not True
                or row.get("detector_request_serviced") is not False):
            raise ValueError("Saved frame, time, signal or failed detector differs")
        road = row.get("road_id")
        lane = row.get("lane_id")
        if lane != -1 or road not in (1, 15, 2):
            raise ValueError("Saved motorcycle route or lane differs")
        stage = {1: 0, 15: 1, 2: 2}[road]
        if stage < road_stage or stage > road_stage + 1:
            raise ValueError("Turn road sequence differs")
        road_stage = stage
        speed = row.get("speed_mps")
        distance = row.get("front_to_stop_reference_m")
        if not isinstance(speed, (int, float)) or not math.isfinite(speed) or speed < 0:
            raise ValueError("Original body speed absent")
        if not isinstance(distance, (int, float)) or not math.isfinite(distance):
            raise ValueError("Source stop-reference distance absent")
        vertices = row.get("body_vertices_m")
        if (not isinstance(vertices, list) or len(vertices) != 8
                or any(not isinstance(vertex, list) or len(vertex) != 3
                       or any(not isinstance(v, (int, float)) or not math.isfinite(v)
                              for v in vertex) for vertex in vertices)):
            raise ValueError("Original full body vertices absent")
        center_x = sum(v[0] for v in vertices) / 8
        center_y = sum(v[1] for v in vertices) / 8
        x_reported, y_reported = row.get("x_m"), row.get("y_m")
        if (not isinstance(x_reported, (int, float)) or not isinstance(y_reported, (int, float))
                or not math.isfinite(x_reported) or not math.isfinite(y_reported)
                or not math.isclose(center_x, x_reported, abs_tol=.1)
                or not math.isclose(center_y, y_reported, abs_tol=.1)):
            raise ValueError("Saved center differs from original full body")
        if index >= 20 and speed <= .05 and road == 1 and 0 <= distance <= 1.5 and stop_start is None:
            stop_start = index
            phase_at_stop = row["cross_phase"]
            prior_phase = phase_at_stop
        if stop_start is not None and entry is None and index > stop_start:
            phase = row["cross_phase"]
            if phase != prior_phase:
                if phase == phase_at_stop and visited == set(PHASES) - {phase_at_stop}:
                    cycle_ends.append(index)
                    visited.clear()
                elif phase != phase_at_stop:
                    visited.add(phase)
                else:
                    visited.clear()
            prior_phase = phase
        if road == 15:
            if row.get("conflict_body_occupied") is not False:
                raise ValueError("Conflicting body occupied the junction during turn")
            if entry is None:
                entry = index
                if speed <= .05 or row.get("conflict_body_occupied") is not False:
                    raise ValueError("Turn entry lacks moving clear-yield body source")
            station = row.get("connector_s_m")
            x, y, heading = lane_center(station, map_bytes)
            if (station <= last_station or not math.isclose(row.get("x_m", math.nan), x, abs_tol=.5)
                    or not math.isclose(row.get("y_m", math.nan), y, abs_tol=.5)
                    or not math.isclose(row.get("heading_rad", math.nan), heading, abs_tol=.2)):
                raise ValueError("Turn body misses source lane or regresses")
            last_station = station
            connector_count += 1
        if road == 2 and (entry is None or last_station < geometry["length_m"] - .01):
            raise ValueError("Turn exits before connector end")
    if stop_start is None or entry is None or road_stage != 2 or connector_count < 3:
        raise ValueError("Complete stop and physical turn sequence absent")
    if any(rows[i]["speed_mps"] > .05 or
           not 0 <= rows[i]["front_to_stop_reference_m"] <= 1.5
           for i in range(stop_start, stop_start + 10)):
        raise ValueError("Ten-frame complete halt absent")
    cycles_before_entry = len([frame for frame in cycle_ends if frame < entry])
    if cycles_before_entry != target_cycles:
        raise ValueError("Measured complete cycles differ from controlled case")
    return {"stop_start_frame": stop_start, "entry_frame": entry,
            "cycle_end_frames": cycle_ends, "cycles_before_entry": cycles_before_entry,
            "connector_frames": connector_count, "turn_exit_reached": True,
            "original_native_observed": False, "physical_completion_claimed": False}
