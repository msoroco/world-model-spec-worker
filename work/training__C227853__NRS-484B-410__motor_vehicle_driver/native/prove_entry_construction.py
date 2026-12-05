"""Rebuild and test all supplemental off-highway entry draft constructions."""
import json
from pathlib import Path

from entry_construction import CAMERAS, CASES, FALLBACKS, build, construction


def prove():
    paths = build(Path(__file__).resolve().parent.parent / "entry-construction-draft")
    assert len(paths) == 8
    for condition in CASES:
        rows = [construction(condition, candidate) for candidate in FALLBACKS]
        assert len({(r["steering_gain"], r["entry_speed_scale"],
                     r["survey_offset_x_m"]) for r in rows}) == 4
        fixed = {"case_id", "law_id", "cell_id", "actor", "origin",
                 "destination", "frame_count", "frame_rate_hz"}
        assert len({tuple(r[k] for k in sorted(fixed)) for r in rows}) == 1
        assert all(r["legal_safety_cutoff_m"] is None and
                   r["camera_views"] == list(CAMERAS) for r in rows)
        assert all(r["failure_trigger"] for r in rows[1:])
    for condition, candidate in (("unknown", "primary"),
                                 ("ample_observed_gap", "fallback4")):
        try:
            construction(condition, candidate)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid candidate accepted")
    return {"cases": 2, "candidates_per_case": 4,
            "draft_constructions": len(paths), "negative_mutations_rejected": 2,
            "selected_cpu_proofs_passed": False}


if __name__ == "__main__":
    print(json.dumps(prove(), sort_keys=True))
