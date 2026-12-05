"""Exact C177626 candidate entrypoint."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent / "native"))
from entry_native_runner import check, execute

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    config = json.loads(Path("config.json").read_text())
    condition = config["case_id"].rsplit("__", 1)[-1]
    candidate = config["candidate_id"]
    if args.check:
        print(json.dumps(check(condition, candidate), allow_nan=False))
    else:
        if args.output_dir is None or args.host is None or args.port is None:
            raise ValueError("explicit owned Native endpoint and output required")
        execute(condition, candidate, args.output_dir, args.host, args.port)

if __name__ == "__main__":
    main()
