"""Read local JSON Lines; never run or import the model being evaluated."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import evaluate
from .formats import records


def main():
    if sys.argv[1:2] == ["mil"]:
        from .mil import main as mil_main
        return mil_main(sys.argv[2:])
    if sys.argv[1:2] == ["suite"]:
        from .suite import main as suite_main
        return suite_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description="Compare evidence coverage on a frozen case set.",
                                     epilog="For independent evaluation, see: perfit-bench suite --help")
    for name in ("cases", "baseline", "candidate"):
        parser.add_argument(name, type=Path, help=f"{name} JSONL file")
    parser.add_argument("--check", action="store_true", help="exit 1 for a held candidate")
    args = parser.parse_args()
    inputs = {"cases": args.cases, "baseline": args.baseline, "candidate": args.candidate}
    try:
        raw = {name: path.read_bytes() for name, path in inputs.items()}
        report = evaluate(*(records(raw[name], path) for name, path in inputs.items()))
    except (ValueError, OSError) as error:
        parser.error(str(error))
    report["input_sha256"] = {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}
    print(json.dumps(report, sort_keys=True, indent=2))
    return int(args.check and bool(report["blockers"]))


if __name__ == "__main__":
    raise SystemExit(main())
