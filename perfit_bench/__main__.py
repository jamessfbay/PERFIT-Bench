"""Read local JSON Lines; never run or import the model being evaluated."""
import argparse
import hashlib
import json
from pathlib import Path

from . import evaluate


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def read(path, pins):
    raw = path.read_bytes()
    pins.append(hashlib.sha256(raw).hexdigest())
    for number, line in enumerate(raw.splitlines(), 1):
        try:
            yield json.loads(line, object_pairs_hook=unique_fields)
        except ValueError as error:
            raise ValueError(f"{path}:{number}: {error}") from error


def main():
    parser = argparse.ArgumentParser(description="Compare evidence coverage on a frozen case set.")
    for name in ("cases", "baseline", "candidate"):
        parser.add_argument(name, type=Path, help=f"{name} JSONL file")
    parser.add_argument("--check", action="store_true", help="exit 1 for a held candidate")
    args = parser.parse_args()
    inputs = {"cases": args.cases, "baseline": args.baseline, "candidate": args.candidate}
    pins = []
    try:
        report = evaluate(*(read(path, pins) for path in inputs.values()))
    except (ValueError, OSError) as error:
        parser.error(str(error))
    report["input_sha256"] = dict(zip(inputs, pins, strict=True))
    print(json.dumps(report, sort_keys=True, indent=2))
    return int(args.check and bool(report["blockers"]))


if __name__ == "__main__":
    raise SystemExit(main())
