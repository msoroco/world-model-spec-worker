"""Exercise the signed-right-turn pair and reject changed fixed sign context."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from comparison import assess_pair


ROOT = Path(__file__).resolve().parent


def load(number):
    case = "controlled_" + str(number)
    source = ROOT / "diagnostic" / case
    construction = json.loads((ROOT / "cases" / case / "primary-construction.json").read_text())
    config = json.loads(next(item["content"] for item in construction["files"]
                             if item["path"] == "config.json"))
    native = [json.loads(line) for line in (source / "native_samples.jsonl").read_text().splitlines()]
    survey = json.loads((source / "sign-survey.json").read_text())
    return native, config, survey


def main():
    obey, obey_config, obey_survey = load(1)
    turn, turn_config, turn_survey = load(2)
    positive = assess_pair(obey, turn, obey_config, turn_config, obey_survey, turn_survey)
    if not positive["passed"] or positive["fixed_approach_frames"] != 220:
        raise ValueError("Signed-turn pair was not measured")
    changed = copy.deepcopy(turn_survey)
    changed["landmark_id"] = "changed-sign"
    try:
        assess_pair(obey, turn, obey_config, turn_config, obey_survey, changed)
    except ValueError as error:
        if "fixed condition" not in str(error) and "survey differs" not in str(error):
            raise
    else:
        raise ValueError("Changed sign survey was accepted")
    print(json.dumps({"format": "c103714-comparison-cpu-proof-v1",
                      "passed": True, "positive_destinations": [
                          positive["observed_obey"]["destination_road_id"],
                          positive["observed_turn"]["destination_road_id"]],
                      "negative_changed_sign_rejected": True,
                      "physical_acceptance_claimed": False}, sort_keys=True))


if __name__ == "__main__":
    main()
