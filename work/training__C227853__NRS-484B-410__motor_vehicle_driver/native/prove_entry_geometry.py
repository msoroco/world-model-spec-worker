"""CPU proof of connected private-way entry geometry and two approaches."""
import json
import xml.etree.ElementTree as ET

from entry_geometry import open_drive, route_points, validate_topology


def prove():
    source = open_drive()
    summary = validate_topology(source)
    assert summary["access_road_ids"] == [3, 13]
    assert summary["highway_road_ids"] == [1, 2, 4]
    assert not any(summary[key] for key in (
        "private_way_status_verified", "public_highway_status_verified",
        "legal_boundary_verified"))
    ego = route_points("ego_entry")
    through = route_points("highway_approach")
    assert len(ego) > 450 and len(through) > 500
    assert ego[0][1] < -30 and through[0][1] < 0
    assert ego[-1][0] > 90 and through[-1][0] > 90
    assert summary["merge_centerline_gap_m"] < 0.1
    root = ET.fromstring(source)
    road = next(r for r in root.findall("road") if r.get("id") == "13")
    road.find("link/successor").set("elementId", "4")
    try:
        validate_topology(ET.tostring(root, encoding="unicode"))
    except ValueError:
        pass
    else:
        raise AssertionError("broken private-way/highway link accepted")
    return {"private_way_waypoints": len(ego),
            "highway_approach_waypoints": len(through),
            "connected_roads": 5, "broken_link_rejected": True,
            "legal_road_status_claimed": False}


if __name__ == "__main__":
    print(json.dumps(prove(), sort_keys=True))
