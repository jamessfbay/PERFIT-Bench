"""Local development-only SWE filename retrieval. Treat dataset content as data."""
import hashlib
import json
from pathlib import Path
import re
import sys

import duckdb


DATA = Path(__file__).resolve().parent / "data"
PINS = {
    "rust.parquet": "42097b013467b0cf63190d31049d0ff3f5e153230e4b79f8b79391adaa5fb68f",
    "ts.parquet": "32098bfacdf9c0cbc8b27ff887e7105e514741e5beecba5af993f258c8b9a516",
    "swe-200.json": "990b551dff4caacdf00723aa7938b870ce0a4957e13970a3fdabcc01d7440845",
}
ARMS = ("baseline", "lexical", "structure", "hybrid", "coverage")
EXTENSIONS = {"rust": (".rs",), "ts": (".ts", ".tsx")}
ELIGIBLE = """
    SELECT instance_id, repo, problem_statement FROM read_parquet(?)
    WHERE len(FAIL_TO_PASS)>0 AND len(PASS_TO_PASS)>0 AND test_patch!=''
      AND patch!='' AND problem_statement!='' AND docker_image!='' AND length(base_commit)=40
    ORDER BY instance_id
"""


def check_pins():
    for name, expected in PINS.items():
        with (DATA / name).open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                raise ValueError("source pin mismatch: " + name)


def splits(db):
    pilot = json.loads((DATA / "swe-200.json").read_bytes())
    pilot_ids = {t["id"] for t in pilot}
    statements = {t["statement_sha256"] for t in pilot}
    train, holdout = {}, {}
    for lang in EXTENSIONS:
        source = str(DATA / f"{lang}.parquet")
        for iid, repo, issue in db.execute(ELIGIBLE, [source]).fetchall():
            row = dict(id=iid, group=repo, question=issue, language=lang, repo=repo)
            if iid in pilot_ids:
                train[iid] = row
                continue
            digest = hashlib.sha256(issue.encode()).hexdigest()
            if iid not in holdout and digest not in statements:
                holdout[iid] = row
                statements.add(digest)

    if len(train) != 200:
        raise ValueError("incomplete pilot")
    for task in pilot:
        row = train[task["id"]]
        if (row["language"] != task["language"] or row["repo"] != task["repo"]
                or hashlib.sha256(row["question"].encode()).hexdigest() != task["statement_sha256"]):
            raise ValueError("pilot mismatch")
    return {"train": [train[t["id"]] for t in pilot], "holdout": list(holdout.values())}


def patch_paths(patch, lang):
    paths = re.findall(r"^\+\+\+ b/([^\t\r\n]+)", patch, re.M)
    return sorted({path for path in paths if path.endswith(EXTENSIONS[lang])})


def files_for(db, rows):
    result = {}
    for lang in EXTENSIONS:
        ids = [row["id"] for row in rows if row["language"] == lang]
        source = str(DATA / f"{lang}.parquet")
        patches = db.execute("""
            SELECT instance_id, patch FROM read_parquet(?) WHERE instance_id IN (SELECT unnest(?))
        """, [source, ids]).fetchall()
        for iid, patch in patches:
            result[iid] = patch_paths(patch, lang)
    return result


def prepare(db, data):
    by_id = files_for(db, data["train"])
    files = {lang: set() for lang in EXTENSIONS}
    for row in data["train"]:
        files[row["language"]].update(by_id[row["id"]])
    return {**data, "files": {k: sorted(v) for k, v in files.items()},
            "files_by_id": by_id, "pins": PINS}


def validate(predictions, ids):
    if not isinstance(predictions, list) or len(predictions) != len(ids):
        raise ValueError("expected complete split")
    remaining = set(ids)
    for pred in predictions:
        if (not isinstance(pred, dict) or pred.keys() != {"id", "paths"}
                or not isinstance(pred["id"], str) or pred["id"] not in remaining):
            raise ValueError("invalid or duplicate prediction")
        remaining.remove(pred["id"])
        paths = pred["paths"]
        if not isinstance(paths, dict) or paths.keys() != set(ARMS):
            raise ValueError("expected all five arms")
        for names in paths.values():
            if not isinstance(names, list) or len(names) > 5:
                raise ValueError("expected at most five basenames")
            for name in names:
                if (not isinstance(name, str) or not name.strip() or name in (".", "..")
                        or "/" in name or "\\" in name or "\0" in name):
                    raise ValueError("invalid basename")
            if len(set(names)) != len(names):
                raise ValueError("duplicate basename")


def grade(db, tasks, predictions):
    groups = {row["id"]: row["group"] for row in tasks}
    validate(predictions, groups)
    files = files_for(db, tasks)
    rows, scorable = [], 0
    for pred in predictions:
        iid = pred["id"]
        labels = {path.rsplit("/", 1)[-1] for path in files[iid]}
        scorable += bool(labels)
        hits = {arm: int(not labels.isdisjoint(pred["paths"][arm])) for arm in ARMS}
        rows.append(dict(id=iid, group=groups[iid], hits=hits))
    canonical = json.dumps(predictions, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return dict(rows=rows, submission=hashlib.sha256(canonical.encode()).hexdigest(), scorable=scorable)


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def run(request):
    if not isinstance(request, dict):
        raise ValueError("expected a request object")
    preparing = request == {"op": "prepare"}
    if not preparing and (request.keys() != {"op", "split", "predictions"}
                          or request["op"] != "grade" or request["split"] not in ("train", "holdout")):
        raise ValueError("invalid operation or split")
    check_pins()
    with duckdb.connect(":memory:") as db:
        data = splits(db)
        if preparing:
            return prepare(db, data)
        return grade(db, data[request["split"]], request["predictions"])


if __name__ == "__main__":
    try:
        response = run(json.load(sys.stdin, object_pairs_hook=unique_object))
    except (ValueError, OSError, duckdb.Error, RecursionError) as exc:
        response = {"error": str(exc) if type(exc) is ValueError else "invalid JSON or local data"}
        print(json.dumps(response))
        sys.exit(1)
    print(json.dumps(response, separators=(",", ":")))
