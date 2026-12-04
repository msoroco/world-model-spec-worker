"""Bind the C111586 turn source to the reviewed supplemental assignment."""
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET


PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
LAW = "NRS-484B-307-9b"
ACTOR = "motorcycle_or_moped_operator"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect_map(data: bytes) -> dict:
    root = ET.fromstring(data)
    connector = root.find("road[@id='15']")
    link = root.find("junction/connection[@incomingRoad='1'][@connectingRoad='15']/laneLink")
    entry = root.find("road[@id='1']/signals/signal[@id='602']")
    exit_road = root.find("road[@id='2']/planView/geometry")
    if connector is None or link is None or entry is None or exit_road is None:
        raise ValueError("Turn source lacks connector, signal or exit")
    if link.attrib != {"from": "-1", "to": "-1"} or entry.get("name") != "ego-green-left-arrow":
        raise ValueError("Turn source changes lane or governing arrow")
    geometry = connector.find("planView/geometry")
    if geometry is None or geometry.find("arc") is None:
        raise ValueError("Turn source arc absent")
    radius = -1 / float(geometry.find("arc").get("curvature"))
    length = float(geometry.get("length"))
    heading = float(geometry.get("hdg"))
    end_heading = heading - length / radius
    x = float(geometry.get("x")) + radius * (math.sin(heading) - math.sin(end_heading))
    y = float(geometry.get("y")) + radius * (math.cos(end_heading) - math.cos(heading))
    if (not math.isclose(radius, 7, abs_tol=1e-6)
            or not math.isclose(length, 7 * math.pi / 2, abs_tol=1e-6)
            or not math.isclose(end_heading, 0, abs_tol=1e-6)
            or not math.isclose(x, float(exit_road.get("x")), abs_tol=1e-6)
            or not math.isclose(y, float(exit_road.get("y")), abs_tol=1e-6)):
        raise ValueError("Turn source does not reach the right exit")
    return {"radius_m": radius, "length_m": length, "end_m": [x, y], "turn": "right"}


def prove() -> dict:
    assignment_bytes = (PACKAGE / "assignment.json").read_bytes()
    assignment = json.loads(assignment_bytes)
    catalog_bytes = (ROOT / "inputs/coverage/candidate-cells.json").read_bytes()
    catalog = json.loads(catalog_bytes)
    cell = next(c for c in catalog["cells"] if c["cell_id"] == "C111586")
    if (assignment["assignment_id"] != PACKAGE.name or assignment["law_id"] != LAW
            or assignment["actor"] != ACTOR or assignment["role"] != "training"
            or assignment["cell"] != cell or cell["maneuver"] != "turn"
            or cell["control"] != "inoperative_signal"
            or LAW not in cell["grounding_by_party"][ACTOR]
            or cell["allocated_sets"]):
        raise ValueError("Supplemental turn binding differs from catalog")
    source = (PACKAGE / "native/authored-right-turn.xodr").read_bytes()
    geometry = inspect_map(source)
    rejected = {}
    for name, old, new in (
        ("wrong_arc", b'curvature="-0.14285714285714285"', b'curvature="0.14285714285714285"'),
        ("wrong_lane", b'connectingRoad="15" contactPoint="start"><laneLink from="-1" to="-1"',
         b'connectingRoad="15" contactPoint="start"><laneLink from="-1" to="1"'),
        ("wrong_arrow", b'ego-green-left-arrow', b'wrong-arrow'),
    ):
        if old not in source:
            raise ValueError("Expected mutation target absent: " + name)
        try:
            inspect_map(source.replace(old, new, 1))
        except ValueError as exc:
            rejected[name] = str(exc)
        else:
            raise AssertionError("Damaged turn source accepted: " + name)
    return {"format": "c111586-turn-source-proof-v1", "assignment_id": PACKAGE.name,
            "assignment_sha256": sha(assignment_bytes), "catalog_sha256": sha(catalog_bytes),
            "road_sha256": sha(source), "geometry": geometry,
            "negative_mutations_rejected": rejected, "selected_capture_proved": False,
            "original_native_observed": False, "physical_completion_claimed": False}


if __name__ == "__main__":
    receipt = prove()
    (PACKAGE / "native/turn-source-proof.json").write_text(
        json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    print(json.dumps(receipt, sort_keys=True))
