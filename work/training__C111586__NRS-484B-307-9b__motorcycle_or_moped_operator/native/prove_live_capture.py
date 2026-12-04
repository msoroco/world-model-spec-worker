"""CPU exercise of the source-bound Native acquisition bridge."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import queue
from types import SimpleNamespace

import live_capture as bridge


HERE = Path(__file__).resolve().parent


def reject(name, action, records):
    try:
        action()
    except (ValueError, RuntimeError) as exc:
        records[name] = str(exc)
    else:
        raise AssertionError("Damaged live bridge accepted: " + name)


def light(identity, role, state):
    return SimpleNamespace(id=identity, type_id="traffic.traffic_light",
        get_opendrive_id=lambda: role, get_state=lambda: "TrafficLightState." + state)


def image(frame, width=2, height=2, raw=None):
    return SimpleNamespace(frame=frame, width=width, height=height,
                           raw_data=bytes(width * height * 4) if raw is None else raw)


def prove():
    negatives = {}
    heads = bridge.source_heads([light(11, "601", "Red"), light(12, "602", "Green"),
                                 light(13, "603", "Yellow")])
    if bridge.signal_readback(heads) != {"red": "red", "arrow": "green", "cross": "yellow"}:
        raise AssertionError("Source signal readback differs")
    reject("missing_source_head", lambda: bridge.source_heads([
        light(11, "601", "Red"), light(13, "603", "Yellow")]), negatives)
    reject("duplicate_source_head", lambda: bridge.source_heads([
        light(11, "601", "Red"), light(12, "601", "Red"),
        light(13, "603", "Yellow")]), negatives)
    reject("wrong_red_state", lambda: bridge.signal_readback({**heads,
        "red": light(11, "601", "Green")}), negatives)
    reject("wrong_arrow_state", lambda: bridge.signal_readback({**heads,
        "arrow": light(12, "602", "Red")}), negatives)
    if bridge.camera_bytes(image(240), 240, 2, 2) != bytes(16):
        raise AssertionError("Camera bytes differ")
    reject("wrong_camera_frame", lambda: bridge.camera_bytes(image(241), 240, 2, 2), negatives)
    reject("wrong_camera_size", lambda: bridge.camera_bytes(image(240, 3), 240, 2, 2), negatives)
    reject("short_camera_bytes", lambda: bridge.camera_bytes(image(240, raw=b"x"), 240, 2, 2), negatives)
    old = bridge.CAMERAS
    try:
        bridge.CAMERAS = tuple((name, 2, 2) for name, _, _ in old)
        queues = {name: queue.Queue() for name, _, _ in bridge.CAMERAS}
        sinks = {name: SimpleNamespace(stdin=SimpleNamespace(write=lambda raw: len(raw)))
                 for name in queues}
        for item in queues.values():
            item.put(image(239))
            item.put(image(240))
        mapped = bridge.camera_join(queues, sinks, 240)
        if mapped != {name: 240 for name in queues}:
            raise AssertionError("Four-camera native frame join differs")
        queues["overview"].put(image(242))
        for name in queues:
            if name != "overview":
                queues[name].put(image(240))
        reject("future_camera_frame", lambda: bridge.camera_join(queues, sinks, 240), negatives)
    finally:
        bridge.CAMERAS = old
    return {"format": "c111586-native-live-bridge-cpu-v1",
            "source_sha256": hashlib.sha256((HERE / "authored-right-turn.xodr").read_bytes()).hexdigest(),
            "four_camera_join_exercised": True,
            "imported_signal_source_ids": {name: str(actor.get_opendrive_id())
                                           for name, actor in heads.items()},
            "negative_mutations_rejected": negatives,
            "native_server_contacted": False, "physical_completion_claimed": False}


if __name__ == "__main__":
    receipt = prove()
    target = HERE / "live-bridge-proof.json"
    target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"four_camera_join_exercised": True,
                      "negative_mutations_rejected": len(receipt["negative_mutations_rejected"]),
                      "receipt_sha256": hashlib.sha256(target.read_bytes()).hexdigest()},
                     sort_keys=True))
