"""Add a diagnostic-only branch while preserving original-source capture checks."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "execution-manifest.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Expected exact source segment not found")
    return text.replace(old, new)


def patch(construction):
    files = {row["path"]: row for row in construction["files"]}
    config = json.loads(files["config.json"]["content"])
    construction["recording_description"] = config["recording_description"]
    saved = files["saved_native.py"]["content"]
    if "signed-turn-diagnostic-v1" in saved:
        return construction
    saved = replace_once(saved,
        "raise ValueError('Missing staged Native source: ' + path.name)",
        "raise ValueError('Missing required source: ' + path.name)")
    saved = replace_once(saved,
        "    if manifest.get('frames') != FRAMES or manifest.get('extraction_confirmed') is not True or \\\n            manifest.get('acquisition') != 'original_live_run':\n        raise ValueError('Staged original capture seal missing')\n    check_capture_seal(root)",
        "    diagnostic_path = root / 'diagnostic-fixture.json'\n"
        "    diagnostic = diagnostic_path.is_file()\n"
        "    if diagnostic:\n"
        "        marker = json.loads(diagnostic_path.read_text())\n"
        "        if marker.get('format') != 'signed-turn-diagnostic-v1' or marker.get('case_id') != config['case_id'] or marker.get('physical_acceptance_claimed') is not False or manifest.get('acquisition') != 'synthetic_diagnostic':\n"
        "            raise ValueError('Diagnostic source declaration differs')\n"
        "    elif manifest.get('acquisition') != 'original_live_run':\n"
        "        raise ValueError('Staged original capture acquisition differs')\n"
        "    if manifest.get('frames') != FRAMES or manifest.get('extraction_confirmed') is not True:\n"
        "        raise ValueError('Staged original capture frame inventory differs')\n"
        "    if not diagnostic:\n"
        "        check_capture_seal(root)")
    saved = replace_once(saved,
        "'source_kind': 'original_live_run', 'passed': True, 'accepted': False,",
        "'source_kind': 'synthetic_diagnostic' if diagnostic else 'original_live_run', 'passed': True, 'accepted': False,")
    files["saved_native.py"]["content"] = saved
    finalizer = files["finalize.py"]["content"]
    finalizer = replace_once(finalizer,
        "'case_id': config['case_id'], 'source_kind': 'original_live_run',",
        "'case_id': config['case_id'], 'source_kind': review.get('source_kind', 'original_live_run'),")
    finalizer = replace_once(finalizer,
        "'realized_observables': {'signed_turn_geometry': geometry},",
        "'realized_observables': {},")
    files["finalize.py"]["content"] = finalizer
    return construction


def main():
    manifest = json.loads(MANIFEST.read_text())
    for entry in manifest["cases"]:
        for candidate in [entry] + entry["candidates"]:
            path = ROOT / candidate["construction"]
            construction = patch(json.loads(path.read_text()))
            save(path, construction)
            candidate["construction_sha256"] = sha(path)
        case = entry["case_id"].rsplit("__", 1)[-1]
        entry["measurement_contract"] = f"diagnostic/{case}-contract.json"
        entry["fixture_recipe"] = f"work/{ROOT.name}/diagnostic/{case}-recipe.json"
        entry["measurement_procedure"] = {"entrypoint": "finalize.py", "method": "measure_signed_turn"}
    save(MANIFEST, manifest)


if __name__ == "__main__":
    main()
