"""Development-only file localization. Never run dataset programs or import gold solutions."""
import argparse
import inspect
import json
from pathlib import Path
import re

import duckdb
from perfit_bench.mil import digest, evaluate, require

ROOT = Path(__file__).resolve().parent
LIMIT = 3
RULES = ("literal", "symbols", "paths", "identifiers")


def encode(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":")).encode()


def load():
    data = ROOT / "data"
    frozen = json.loads((data / "swe-200.json").read_bytes())
    tree = json.loads((data / "swe-tree.json").read_bytes())
    tasks, tables = {}, {}
    for lang in ("rust", "ts"):
        path = data / f"{lang}.parquet"
        oid = next(t["lfs"]["oid"] for t in tree if t["path"].startswith(f"data/{lang}-"))
        require(digest(path.read_bytes()) == oid, "source changed")
        tables[lang] = duckdb.read_parquet(str(path))
        issues = dict(tables[lang].select("instance_id,problem_statement").fetchall())
        for t in frozen:
            if t["language"] == lang:
                body = issues[t["id"]]
                require(digest(body.encode()) == t["statement_sha256"], "statement changed")
                tasks[t["id"]] = (t, body)
    require(len(tasks) == 200, "unexpected input count")
    return tasks, tables


def split(tasks):
    # Subset sum over repositories, deterministic and blind to labels.
    options = {0: set()}
    for repo in sorted({t["repo"] for t, _ in tasks.values()}, key=lambda r: digest(r.encode())):
        ids = {k for k, (t, _) in tasks.items() if t["repo"] == repo}
        for n, subset in list(options.items()):
            options.setdefault(n + len(ids), subset | ids)
    return sorted(tasks.keys() - options[100]), sorted(options[100])


def predict(body, lang, rule):
    ext = "rs" if lang == "rust" else "tsx?"
    names = re.findall(rf"\b[\w.-]+\.(?:{ext})\b", body)
    if rule != "literal":
        tokens = {
            "symbols": r"\b([a-zA-Z_]\w+)(?=::|\()",
            "paths": r"[/\\]([\w-]+)(?=[\x60'\x22\s])",
            "identifiers": r"\x60([A-Za-z_]\w{2,})\x60",
        }
        for word in re.findall(tokens[rule], body):
            snake = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", word).lower()
            if lang == "rust":
                names.append(snake + ".rs")
            else:
                names.extend([word + ".ts", snake.replace("_", "-") + ".ts", word + ".tsx"])
    return list(dict.fromkeys(names))[:LIMIT]


def labels(tables, ids):
    gold = {}
    for table in tables.values():
        # Only the evaluator sees changed filenames, never the patch text in a prompt.
        for iid, patch in table.select("instance_id,patch").fetchall():
            if iid in ids:
                gold[iid] = {Path(p).name for p in re.findall(r"^\+\+\+ b/([^\t\n]+)", patch, re.M)}
    return gold


def pilot(directory, pin):
    tasks, tables = load()
    train, test = split(tasks)
    def run(ids, rule):
        return {i: predict(tasks[i][1], tasks[i][0]["language"], rule) for i in ids}

    # Pick on training failure recoveries only. No hints or feedback on transfer.
    truth = labels(tables, set(train))
    hits = {rule: {k for k, guesses in run(train, rule).items() if truth[k].intersection(guesses)}
            for rule in RULES}
    base = hits["literal"]
    fixed = {k: sorted(v - base) for k, v in hits.items() if not (base - v)}
    candidate = max(fixed, key=lambda r: len(fixed[r]))
    def case(i):
        return {"id": i, "group": tasks[i][0]["repo"], "input_sha256": tasks[i][0]["statement_sha256"]}
    policies = {"baseline": "literal", "candidate": candidate}
    manifest = {"schema": "mil.transfer/v1", "mode": "development", "required": ["filename"],
                "training": list(map(case, train)), "cases": list(map(case, test)),
                "conditions_sha256": digest(encode([LIMIT, digest(Path(__file__).read_bytes())])),
                "training_fixes": fixed, "selected": candidate,
                **{arm: digest(encode([rule, inspect.getsource(predict)])) for arm, rule in policies.items()}}
    predictions = {arm: run(test, rule) for arm, rule in policies.items()}
    manifest["predictions_sha256"] = digest(encode(predictions))
    path = directory / "manifest.json"
    if not pin:
        directory.mkdir(exist_ok=False, parents=True)
        path.write_bytes(encode(manifest))
        (directory / "predictions.json").write_bytes(encode(predictions))
        print("Frozen", candidate, "training fixes", len(fixed[candidate]), "PIN", digest(encode(manifest)))
        return
    require(digest(path.read_bytes()) == pin == digest(encode(manifest)), "manifest or code drift")
    require((directory / "predictions.json").read_bytes() == encode(predictions), "predictions changed")
    answers = labels(tables, set(test))
    rows = []
    for t in manifest["cases"]:
        i = t["id"]
        for arm, predictions_by_case in predictions.items():
            hit = int(bool(answers[i].intersection(predictions_by_case[i])))
            rows.append(dict(id=i, arm=arm, input_sha256=t["input_sha256"], policy_sha256=manifest[arm],
                             conditions_sha256=manifest["conditions_sha256"], run=f"{arm}:{i}",
                             reward={"filename": hit}, assistance=[], attempts=1, violations=0))
    report = evaluate(manifest, rows)
    raw = b"".join(encode(r) + b"\n" for r in rows)
    report.update(manifest_sha256=pin, evidence_sha256=digest(raw))
    (directory / "rows.jsonl").write_bytes(raw)
    (directory / "report.json").write_bytes(encode(report))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--pin")
    args = parser.parse_args()
    pilot(args.directory, args.pin)
