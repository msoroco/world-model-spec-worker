"""Bundle-local exact case and map mutation checks."""
import copy
import json
from pathlib import Path
import unittest
from types import SimpleNamespace

from runner import check, spawn_ego


HERE = Path(__file__).resolve().parent.parent


class TestTurnBundle(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((HERE / "config.json").read_text())

    def test_exact_case(self):
        self.assertTrue(check(self.config)["synthetic_saved_pair_passed"])

    def test_wrong_cell_rejected(self):
        bad = copy.deepcopy(self.config)
        bad["cell_id"] = "C111071"
        with self.assertRaises(ValueError):
            check(bad)

    def test_wrong_spawn_rejected(self):
        bad = copy.deepcopy(self.config)
        bad["ego_spawn_y_m"] += 1
        with self.assertRaises(ValueError):
            check(bad)

    def test_wrong_camera_rejected(self):
        bad = copy.deepcopy(self.config)
        bad["cameras"][0]["width"] = 1280
        with self.assertRaises(ValueError):
            check(bad)

    def test_native_style_spawn_applies_candidate_geometry(self):
        calls = []
        class Blueprint:
            id = "vehicle.kawasaki.ninja"
            def set_attribute(self, key, value):
                calls.append((key, value))
        class Library:
            def filter(self, pattern):
                self.pattern = pattern
                return [Blueprint()]
        class World:
            def try_spawn_actor(self, blueprint, transform):
                calls.append((blueprint.id, transform))
                return SimpleNamespace(id=107, type_id=blueprint.id)
        class Carla:
            Location = staticmethod(lambda **kw: SimpleNamespace(**kw))
            Rotation = staticmethod(lambda **kw: SimpleNamespace(**kw))
            Transform = staticmethod(lambda location, rotation: SimpleNamespace(
                location=location, rotation=rotation))
        actor = spawn_ego(World(), Carla, Library(), self.config)
        self.assertEqual(actor.type_id, "vehicle.kawasaki.ninja")
        self.assertEqual(calls[0], ("role_name", "motorcycle_484b_307_9b"))
        self.assertEqual(calls[1][1].location.y, self.config["ego_spawn_y_m"])
        self.assertEqual(calls[1][1].rotation.yaw, 90)


if __name__ == "__main__":
    unittest.main()
