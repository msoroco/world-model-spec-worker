"""Exercise real actor API calls through a small CPU fake Native world."""
import json
from types import SimpleNamespace

from entry_construction import CASES, FALLBACKS, construction
from entry_native_core import _body, step


class Actor:
    def __init__(self, identity, x, y):
        self.id = identity
        self.type_id = "vehicle.lincoln.mkz_2020"
        self.location = SimpleNamespace(x=x, y=y)
        self.rotation = SimpleNamespace(yaw=0.0)
        self.bounding_box = SimpleNamespace(extent=SimpleNamespace(x=2.0, y=0.9))
        self.velocity = SimpleNamespace(x=8.0 if identity != 1 else 0.0, y=0.0)
        self.control = None
        self.target = None

    def get_transform(self):
        return SimpleNamespace(location=self.location, rotation=self.rotation)

    def get_velocity(self):
        return self.velocity

    def apply_control(self, control):
        self.control = control

    def set_target_velocity(self, vector):
        self.target = vector


class World:
    def __init__(self):
        self.frame = 1000

    def get_map(self):
        return self

    def get_waypoint(self, location, project_to_road=False):
        assert project_to_road is False
        return SimpleNamespace(road_id=3 if location.y < -20 else 1)

    def tick(self):
        self.frame += 1
        return self.frame


def prove():
    checks = 0
    spawn_speed_checks = 0
    offset_actor = Actor(7, 10, 20)
    offset_actor.rotation.yaw = 90.0
    offset_actor.bounding_box.location = SimpleNamespace(x=1.5, y=-0.4)
    offset_body = _body(offset_actor)
    assert abs(offset_body["center_xy_m"][0] - 10.4) < 1e-9
    assert abs(offset_body["center_xy_m"][1] - 21.5) < 1e-9
    assert len({tuple(point) for point in offset_body["body_xy_m"]}) == 4
    footprint = [(8.4, 19.5), (12.4, 19.5), (12.4, 21.3), (8.4, 21.3)]
    offset_actor.bounding_box.get_world_vertices = lambda pose: [
        SimpleNamespace(x=x, y=y) for x, y in footprint for _ in (0, 1)]
    native_body = _body(offset_actor)
    assert native_body["center_xy_m"] == [10.4, 20.4]
    assert {tuple(point) for point in native_body["body_xy_m"]} == set(footprint)
    for condition in CASES:
        for candidate in FALLBACKS:
            config = construction(condition, candidate)
            world = World()
            ego = Actor(1, -100, -30)
            near = Actor(2, -5, -1.75)
            far = Actor(3, -120, -1.75)
            traffic = {"approach_1": near, "approach_2": far}
            make = lambda **kw: SimpleNamespace(**kw)
            hold, held = step(world, ego, traffic, config, 0, make, make)
            assert held["yield_request"] and ego.control.brake == 1.0
            assert near.target.x == config["traffic_speed_mps"]
            assert hold["native_frame"] == 1001 and hold["video_frame"] == 0
            assert set(hold["actors"]) == {"ego", "approach_1", "approach_2"}
            assert len(hold["actors"]["ego"]["body_xy_m"]) == 4
            assert hold["controller_legal_safety_conclusion"] is None
            near.location.x = -80
            clear, requested = step(world, ego, traffic, config, 1, make, make)
            assert not requested["yield_request"] and ego.control.brake == 0
            assert ego.control.throttle == 0.35 * config["entry_speed_scale"]
            assert clear["native_frame"] == 1002 and clear["time_s"] == 0.05
            checks += 1
            first = World()
            ego = Actor(1, -100, -30)
            near = Actor(2, config["traffic_start_x_m"][0], -1.75)
            far = Actor(3, config["traffic_start_x_m"][1], -1.75)
            near.velocity.x = far.velocity.x = 0.0
            _, initial = step(first, ego,
                              {"approach_1": near, "approach_2": far},
                              config, 0, make, make)
            if condition == "close_observed_gap":
                assert initial["yield_request"] and ego.control.brake == 1.0
            else:
                assert not initial["yield_request"]
            spawn_speed_checks += 1
    return {"candidate_actor_call_sequences": checks,
            "zero_spawn_speed_gap_checks": spawn_speed_checks,
            "bounding_box_offset_checked": True,
            "original_carla_vertices_preferred": True,
            "native_actor_bodies_and_frame_joins": True,
            "legal_safety_claimed": False, "physical_entry_claimed": False}


if __name__ == "__main__":
    print(json.dumps(prove(), sort_keys=True))
