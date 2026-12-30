"""Development-only full Git path localization on the pinned SWE splits."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

import duckdb

if __name__ == "__main__":
    # Isolated Python omits the script directory. Load the local v2 reader only.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import transfer_swe as swe


ARMS = ("explicit", "frequency", "lexical", "structure", "hybrid")


def prepare(db, data):
    sources = [str(swe.DATA / f"{lang}.parquet") for lang in swe.EXTENSIONS]
    bases = dict(db.execute(
        "SELECT instance_id, base_commit FROM read_parquet(?)", [sources]
    ).fetchall())
    files = swe.files_for(db, data["train"])
    frequency = {lang: Counter() for lang in swe.EXTENSIONS}
    tasks = []
    for split, rows in (("pilot", data["train"]), ("holdout", data["holdout"])):
        for row in rows:
            iid, lang = row["id"], row["language"]
            tasks.append(dict(id=iid, repo=row["repo"], language=lang, base=bases[iid],
                              question=row["question"], split=split))
            if split == "pilot":
                frequency[lang].update({p.rsplit("/", 1)[-1] for p in files[iid]})
    return dict(tasks=tasks, frequency={k: dict(sorted(v.items())) for k, v in frequency.items()})


def validate(predictions, holdout):
    if not isinstance(predictions, list) or not predictions:
        raise ValueError("expected a nonempty holdout subset")
    remaining = set(holdout)
    for pred in predictions:
        if (not isinstance(pred, dict) or pred.keys() != {"id", "paths"}
                or not isinstance(pred["id"], str) or pred["id"] not in remaining):
            raise ValueError("invalid or duplicate holdout prediction")
        remaining.remove(pred["id"])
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


def score(db, tasks, predictions):
    holdout = {task["id"]: task for task in tasks}
    validate(predictions, holdout)
    files = swe.files_for(db, [holdout[p["id"]] for p in predictions])
    rows = []
    for pred in predictions:
        iid = pred["id"]
        labels = set(files[iid])
        hits = {arm: int(not labels.isdisjoint(pred["paths"][arm])) for arm in ARMS}
        rows.append(dict(id=iid, group=holdout[iid]["repo"], hits=hits, scorable=bool(labels)))
    canonical = json.dumps(predictions, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return dict(submission=hashlib.sha256(canonical.encode()).hexdigest(), rows=rows)


def run(request):
    preparing = request == {"op": "prepare"}
    if not preparing and (not isinstance(request, dict) or request.keys() != {"op", "predictions"}
                          or request["op"] != "score"):
        raise ValueError("invalid request")
    swe.check_pins()
    with duckdb.connect(":memory:") as db:
        data = swe.splits(db)
        if preparing:
            return prepare(db, data)
        return score(db, data["holdout"], request["predictions"])


if __name__ == "__main__":
    try:
        response = run(json.load(sys.stdin, object_pairs_hook=swe.unique_object))
    except (ValueError, OSError, duckdb.Error, RecursionError) as exc:
        print(json.dumps({"error": str(exc) if type(exc) is ValueError else "invalid JSON or local data"}))
        sys.exit(1)
    print(json.dumps(response, separators=(",", ":")))
