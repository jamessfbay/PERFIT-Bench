"""Offline six-arm Go source grading with an isolated JSON CLI."""
import hashlib
import json
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import go_paths as go
import transfer_swe as swe


ARMS = ("lexical", "hybrid", "anchor", "semantic", "graph", "routed")


def validate(predictions, tasks):
    if (len(tasks) != 136 or not isinstance(predictions, list)
            or len(predictions) != 136):
        raise ValueError("expected complete Go panel")
    for pred, task in zip(predictions, tasks, strict=True):
        if (not isinstance(pred, dict) or pred.keys() != {"id", "paths"}
                or not isinstance(pred["id"], str) or pred["id"] != task["id"]):
            raise ValueError("expected predictions in task order")
        paths = pred["paths"]
        if not isinstance(paths, dict) or paths.keys() != set(ARMS):
            raise ValueError("expected all six arms")
        for names in paths.values():
            if not isinstance(names, list) or len(names) > 5:
                raise ValueError("expected at most five paths")
            for path in names:
                if (not isinstance(path, str) or not path.endswith(".go")
                        or re.search(r"^[A-Za-z]:|[\\\x00-\x1f\x7f]", path)
                        or any(part in ("", ".", "..") for part in path.split("/"))):
                    raise ValueError("invalid repository-relative .go path")
            if len(set(names)) != len(names):
                raise ValueError("duplicate path")


def grade_row(task, pred, patch):
    labels = {path for path in re.findall(r"^\+\+\+ b/([^\t\r\n]+)", patch, re.M)
              if path.endswith(".go")}
    ranks = {arm: next((i for i, path in enumerate(pred["paths"][arm], 1)
                        if path in labels), 0) for arm in ARMS}
    row = dict(id=task["id"], group=task["repo"], scorable=bool(labels),
               hits={arm: int(rank > 0) for arm, rank in ranks.items()})
    return row, ranks


def score(db, tasks, predictions):
    validate(predictions, tasks)
    canonical = json.dumps(predictions, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=True)
    records = db.execute("""
        SELECT instance_id, patch FROM read_parquet(?)
        WHERE instance_id IN (SELECT unnest(?))
    """, [str(go.SOURCE), [task["id"] for task in tasks]]).fetchall()
    patches = dict(records)
    if (len(records) != len(tasks) or set(patches) != {task["id"] for task in tasks}
            or any(not isinstance(value, str) for value in patches.values())):
        raise ValueError("incomplete Go labels")
    rows, ranks = [], []
    for task, pred in zip(tasks, predictions, strict=True):
        row, rank = grade_row(task, pred, patches[task["id"]])
        rows.append(row)
        ranks.append(rank)
    return dict(submission=hashlib.sha256(canonical.encode("ascii")).hexdigest(),
                rows=rows, ranks=ranks)


def run(request):
    if not isinstance(request, dict) or request.keys() != {"predictions"}:
        raise ValueError("expected predictions request")
    with go.SOURCE.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != go.PIN:
            raise ValueError("source pin mismatch: go.parquet")
    with go.duckdb.connect(":memory:") as db:
        return score(db, go.tasks_for(db), request["predictions"])


def reject_constant(value):
    raise ValueError("invalid JSON constant")


def main():
    try:
        request = json.load(sys.stdin, object_pairs_hook=swe.unique_object,
                            parse_constant=reject_constant)
        response = run(request)
    except (ValueError, OSError, go.duckdb.Error, RecursionError):
        print('{"error":"invalid request or local data"}')
        return 1
    print(json.dumps(response, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
