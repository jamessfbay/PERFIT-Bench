"""Evaluator-side, bounded submissions. Keep the database and its pin private."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3

from .formats import records
from .protocol import canonical, digest, evaluator_id, grade, prepare, public_rows, submission


def freeze(path, cases, baseline, tasks=None, *, trials=1, max_extra=1):
    spec = prepare(cases, baseline, tasks, trials=trials, max_extra=max_extra)
    encoded = canonical(spec)
    pin = sha256(encoded.encode()).hexdigest()
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    try:
        with _connection(path) as db:
            db.execute("CREATE TABLE suite (id INTEGER PRIMARY KEY CHECK(id=1), spec TEXT NOT NULL)")
            db.execute("INSERT INTO suite VALUES (1, ?)", (encoded,))
            db.execute("""CREATE TABLE trials (
                number INTEGER PRIMARY KEY, candidate TEXT UNIQUE NOT NULL,
                predictions TEXT NOT NULL, report_hash TEXT NOT NULL)""")
    except Exception:
        Path(path).unlink(missing_ok=True)
        raise
    return pin


@contextmanager
def _connection(path, *, readonly=False):
    mode = "ro" if readonly else "rw"
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=" + mode,
                         uri=True, timeout=30)
    try:
        with db:
            db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()


def _spec(db, pin):
    row = db.execute("SELECT spec FROM suite WHERE id=1").fetchone()
    if not row:
        raise ValueError("Missing suite")
    # Freeze stores canonical JSON. Check the exact bytes before parsing large rosters.
    if not isinstance(row[0], str) or sha256(row[0].encode()).hexdigest() != pin:
        raise ValueError("Suite pin mismatch")
    spec = json.loads(row[0])
    if spec["evaluator"] != evaluator_id():
        raise ValueError("Suite pin or scoring code mismatch")
    return spec


def export(path, pin):
    with _connection(path, readonly=True) as db:
        return list(public_rows(_spec(db, pin)))


def _receipt(pin, number, key, report):
    return dict(schema="perfit-receipt/v1", trial=number, candidate_sha256=key,
                review_sha256=digest([pin, number, key, report]),
                status=report["status"], production_authorized=False)


def submit(path, pin, rows):
    with _connection(path) as db:
        spec = _spec(db, pin)
        candidate = submission(rows, spec["tasks"] is not None)
        encoded = canonical(candidate)
        key = sha256(encoded.encode()).hexdigest()
        previous = db.execute("SELECT number, report_hash FROM trials WHERE candidate=?",
                              (key,)).fetchone()
        number = previous[0] if previous else db.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 FROM trials").fetchone()[0]
        if number > spec["trials"]:
            raise ValueError("Submission budget exhausted")
        report = grade(spec, candidate)
        receipt = _receipt(pin, number, key, report)
        if previous:
            if previous[1] != receipt["review_sha256"]:
                raise ValueError("Stored review mismatch")
        else:
            db.execute("INSERT INTO trials VALUES (?, ?, ?, ?)",
                       (number, key, encoded, receipt["review_sha256"]))
        return receipt


def audit(path, pin, number):
    with _connection(path, readonly=True) as db:
        spec = _spec(db, pin)
        row = db.execute("SELECT candidate, predictions, report_hash FROM trials WHERE number=?",
                         (number,)).fetchone()
        if not row:
            raise ValueError("Unknown trial")
        if not isinstance(row[1], str) or sha256(row[1].encode()).hexdigest() != row[0]:
            raise ValueError("Stored prediction mismatch")
        candidate = json.loads(row[1])
        report = grade(spec, candidate)
        receipt = _receipt(pin, number, row[0], report)
        if receipt["review_sha256"] != row[2]:
            raise ValueError("Stored review mismatch")
        return dict(receipt=receipt, review=report)


def main(argv):
    parser = argparse.ArgumentParser(prog="perfit-bench suite",
                                     description="Offline evaluator. Keep the database private.")
    commands = parser.add_subparsers(dest="op", required=True)
    setup = commands.add_parser("freeze", help="create a new private evaluation database")
    for field in ("database", "cases", "baseline"):
        setup.add_argument(field, type=Path)
    setup.add_argument("--tasks", type=Path)
    setup.add_argument("--trials", type=int, default=1)
    setup.add_argument("--max-extra", type=int, default=1)
    for name, help_text in (("export","write unlabelled cases to stdout"),
                            ("submit","record predictions and return a limited receipt"),
                            ("audit","recompute a private trial report")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("database", type=Path)
        command.add_argument("--pin", required=True)
        if name == "submit":
            command.add_argument("candidate", type=Path)
            command.add_argument("--check", action="store_true")
        if name == "audit":
            command.add_argument("number", type=int)
    args = parser.parse_args(argv)

    def read(path):
        return records(path.read_bytes(), path)

    try:
        if args.op == "freeze":
            pin = freeze(args.database, read(args.cases), read(args.baseline),
                         read(args.tasks) if args.tasks else None,
                         trials=args.trials, max_extra=args.max_extra)
            print(pin)
            return 0
        if args.op == "export":
            for item in export(args.database, args.pin):
                print(canonical(item))
            return 0
        if args.op == "submit":
            result = submit(args.database, args.pin, read(args.candidate))
        else:
            result = audit(args.database, args.pin, args.number)
        print(json.dumps(result, sort_keys=True, indent=2))
        return int(args.op == "submit" and args.check and result["status"] == "hold")
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.error(str(error))
