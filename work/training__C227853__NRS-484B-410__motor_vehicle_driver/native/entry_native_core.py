"""Native actor step and source row for the C177626 entry draft.

The CARLA adapter supplies constructors and cameras. Every returned pose and
body is read back from original actors after a world tick.
"""
from __future__ import annotations

from math import atan2, cos, hypot, pi, radians, sin

from entry_controller import native_request
from entry_geometry import route_points


def _body(actor) -> dict:
    pose = actor.get_transform()
    velocity = actor.get_velocity()
    width = actor.bounding_box.extent.y
    length = actor.bounding_box.extent.x
    if width <= 0 or length <= 0:
        raise ValueError("original actor body extent missing")
    heading = radians(pose.rotation.yaw)
    forward = (cos(heading), sin(heading))
    lateral = (-sin(heading), cos(heading))
    offset = getattr(actor.bounding_box, "location", None)
    local_x = getattr(offset, "x", 0.0)
    local_y = getattr(offset, "y", 0.0)
    center = [pose.location.x + local_x * forward[0] + local_y * lateral[0],
              pose.location.y + local_x * forward[1] + local_y * lateral[1]]
    vertices = []
    for along, across in ((length, width), (length, -width),
                          (-length, -width), (-length, width)):
        vertices.append([
            center[0] + along * forward[0] + across * lateral[0],
            center[1] + along * forward[1] + across * lateral[1],
        ])
    world_vertices = getattr(actor.bounding_box, "get_world_vertices", None)
    if callable(world_vertices):
        footprint = sorted({(point.x, point.y)
                            for point in world_vertices(pose)})
        if len(footprint) != 4:
            raise ValueError("original CARLA body footprint is not four corners")
        center = [sum(point[axis] for point in footprint) / 4 for axis in (0, 1)]
        vertices = [list(point) for point in sorted(
            footprint, key=lambda point: atan2(point[1] - center[1],
                                               point[0] - center[0]))]
    speed = hypot(velocity.x, velocity.y)
    return {"actor_id": actor.id, "blueprint_id": actor.type_id,
            "center_xy_m": center, "body_xy_m": vertices,
            "velocity_xy_mps": [velocity.x, velocity.y], "speed_mps": speed}


def _steering(actor, gain: float) -> float:
    if not 0 < gain <= 1:
        raise ValueError("entry steering gain invalid")
    route = route_points("ego_entry")
    pose = actor.get_transform()
    x, y = pose.location.x, pose.location.y
    nearest = min(range(len(route)),
                  key=lambda i: hypot(route[i][0] - x, route[i][1] - y))
    target = route[min(nearest + 20, len(route) - 1)]
    desired = atan2(target[1] - y, target[0] - x)
    delta = (desired - radians(pose.rotation.yaw) + pi) % (2 * pi) - pi
    return max(-0.5, min(0.5, gain * delta))


def step(world, ego, traffic: dict, config: dict, video_frame: int,
         control_ctor, vector_ctor) -> tuple[dict, dict]:
    if set(traffic) != {"approach_1", "approach_2"}:
        raise ValueError("two distinct approaching actors required")
    if type(video_frame) is not int or not 0 <= video_frame < config["frame_count"]:
        raise ValueError("video frame outside capture")
    mapping = world.get_map()
    ego_pose = ego.get_transform()
    ego_waypoint = mapping.get_waypoint(ego_pose.location, project_to_road=False)
    if ego_waypoint is None or ego_waypoint.road_id not in {1, 2, 3, 4, 13}:
        raise ValueError("ego left authored entry roads")
    private_way = ego_waypoint.road_id in {3, 13}
    observed = {}
    for label, actor in traffic.items():
        pose = actor.get_transform()
        waypoint = mapping.get_waypoint(pose.location, project_to_road=False)
        if waypoint is None or waypoint.road_id not in {1, 2, 4}:
            raise ValueError("approaching actor left highway route")
        speed = hypot(actor.get_velocity().x, actor.get_velocity().y)
        observed[label] = {"distance_to_entry_m": max(0.0, -pose.location.x),
                           "speed_mps": max(speed, config["traffic_speed_mps"])}
    command = native_request(config, private_way, list(observed.values()))
    ego.apply_control(control_ctor(throttle=command["throttle"],
                                   brake=command["brake"],
                                   steer=_steering(ego, config["steering_gain"])))
    for actor in traffic.values():
        actor.set_target_velocity(vector_ctor(x=config["traffic_speed_mps"]))
    native_frame = world.tick()
    actors = {"ego": _body(ego)}
    actors.update({label: _body(actor) for label, actor in traffic.items()})
    row = {"video_frame": video_frame, "native_frame": native_frame,
           "time_s": video_frame / config["frame_rate_hz"],
           "actors": actors,
           "all_vehicle_bodies": {str(item["actor_id"]): item
                                  for item in actors.values()},
           "controller_yield_request": command["yield_request"],
           "controller_legal_safety_conclusion": None,
           "private_way_status_verified": False,
           "public_highway_status_verified": False}
    return row, command
