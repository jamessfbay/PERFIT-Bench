"""Development-only, offline full-path localization on the pinned Go panel."""
import hashlib
import json
from pathlib import Path
import re
import sys

import duckdb

if __name__ == "__main__":
    # Isolated Python omits the script directory.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import transfer_swe as swe


SOURCE = swe.DATA / "go.parquet"
PIN = "76d2b5dff0f3fac8303d30fa85495539e487d25974ad7c21cd21a545cb4756e2"
ARMS = ("lexical", "hybrid", "structure", "rrf", "anchor")


def tasks_for(db):
    rows = db.execute(f"""
        WITH eligible AS ({swe.ELIGIBLE})
        SELECT e.instance_id, e.repo, e.problem_statement, g.base_commit
        FROM eligible e JOIN read_parquet(?) g USING (instance_id)
        ORDER BY e.instance_id
    """, [str(SOURCE), str(SOURCE)]).fetchall()
    if len(rows) != 136 or len({row[0] for row in rows}) != 136:
        raise ValueError("unexpected Go panel")
    return [dict(id=iid, repo=repo, language="go", question=issue, base=base)
            for iid, repo, issue, base in rows]


def validate(predictions, tasks):
    if not isinstance(predictions, list) or len(predictions) != len(tasks):
        raise ValueError("expected complete Go panel")
    for pred, task in zip(predictions, tasks, strict=True):
        if (not isinstance(pred, dict) or pred.keys() != {"id", "paths"}
                or pred["id"] != task["id"]):
            raise ValueError("expected predictions in task order")
        paths = pred["paths"]
        if not isinstance(paths, dict) or paths.keys() != set(ARMS):
            raise ValueError("expected all five arms")
        for names in paths.values():
            if not isinstance(names, list) or len(names) > 5:
                raise ValueError("expected at most five paths")
            for path in names:
                if (not isinstance(path, str) or not path.strip()
                        or re.search(r"^[A-Za-z]:|[\\\x00-\x1f\x7f]", path)
                        or any(part in ("", ".", "..") for part in path.split("/"))):
                    raise ValueError("invalid repository-relative path")
            if len(set(names)) != len(names):
                raise ValueError("duplicate path")


def grade_row(task, pred, patch):
    paths = re.findall(r"^\+\+\+ b/([^\t\r\n]+)", patch, re.M)
    labels = {path for path in paths if path.endswith(".go")}
    hits = {arm: int(not labels.isdisjoint(pred["paths"][arm])) for arm in ARMS}
    return dict(id=task["id"], group=task["repo"], scorable=bool(labels), hits=hits)


def score(db, tasks, predictions):
    validate(predictions, tasks)
    canonical = json.dumps(predictions, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    submission = hashlib.sha256(canonical.encode()).hexdigest()
    patches = dict(db.execute("""
        SELECT instance_id, patch FROM read_parquet(?) WHERE instance_id IN (SELECT unnest(?))
    """, [str(SOURCE), [task["id"] for task in tasks]]).fetchall())
    if len(patches) != len(tasks):
        raise ValueError("incomplete Go labels")
    rows = [grade_row(task, pred, patches[task["id"]])
            for task, pred in zip(tasks, predictions, strict=True)]
    return dict(submission=submission, rows=rows)


def run(request):
    preparing = request == {"op": "prepare"}
    if not preparing and (not isinstance(request, dict) or request.keys() != {"op", "predictions"}
                          or request["op"] != "score"):
        raise ValueError("invalid request")
    with SOURCE.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != PIN:
            raise ValueError("source pin mismatch: go.parquet")
    with duckdb.connect(":memory:") as db:
        tasks = tasks_for(db)
        if preparing:
            return dict(tasks=tasks, pin=PIN)
        return score(db, tasks, request["predictions"])


if __name__ == "__main__":
    try:
        response = run(json.load(sys.stdin, object_pairs_hook=swe.unique_object))
    except (ValueError, OSError, duckdb.Error, RecursionError) as exc:
        print(json.dumps({"error": str(exc) if type(exc) is ValueError else "invalid JSON or local data"}))
        sys.exit(1)
    print(json.dumps(response, separators=(",", ":")))
