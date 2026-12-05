"""CPU check of all Native entry candidate plans without connecting to CARLA."""
import json
import os
from pathlib import Path
import tempfile

from entry_construction import CASES, FALLBACKS, construction
from entry_native_runner import _under_scratch, cameras, check, stage_source_contract


def prove():
    count = 0
    for condition in CASES:
        for candidate in FALLBACKS:
            result = check(condition, candidate)
            config = construction(condition, candidate)
            assert result["case_id"] == config["case_id"]
            assert result["frame_count"] == 600 and result["frame_rate_hz"] == 20
            assert result["camera_views"] == config["camera_views"]
            assert not result["native_original_observed"]
            assert not result["legal_safety_claimed"]
            specs = cameras(config)
            assert specs[0]["xyz"][0] == config["survey_offset_x_m"]
            assert specs[2]["xyz"][0] == -5 + config["survey_offset_x_m"]
            count += 1
    for bad in (("unknown", "primary"),
                ("ample_observed_gap", "fallback4")):
        try:
            check(*bad)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid Native candidate accepted")
    try:
        _under_scratch(Path(__file__).resolve().parent)
    except ValueError:
        pass
    else:
        raise AssertionError("returned work path accepted as Native scratch")
    with tempfile.TemporaryDirectory(prefix="entry-native-contract-",
                                     dir=Path(os.environ["TMPDIR"]).resolve()) as name:
        output = Path(name)
        config = construction("ample_observed_gap", "primary")
        provenance = stage_source_contract(output, config)
        assert json.loads((output / "config.json").read_text()) == config
        assert json.loads((output / "construction.json").read_text()) == config
        assert (output / "runner.py").read_bytes() == Path(
            __file__).with_name("entry_native_runner.py").read_bytes()
        assert json.loads((output / "acquisition-provenance.json").read_text()) == provenance
        assert provenance["provenance_kind"] == "native"
        assert provenance["diagnostic_fixture"] is False
        try:
            stage_source_contract(output, config)
        except ValueError:
            pass
        else:
            raise AssertionError("overwriting Native source contract accepted")
    return {"exact_native_candidate_checks": count,
            "invalid_candidates_rejected": 2,
            "work_path_rejected_for_native_scratch": True,
            "sealer_source_contract_staged": True,
            "source_overwrite_rejected": True,
            "carla_connection_attempted": False}


if __name__ == "__main__":
    print(json.dumps(prove(), sort_keys=True))
