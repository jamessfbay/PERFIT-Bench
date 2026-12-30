"""Check 200 frozen task manifests. Score issue-only filename cues, never run dataset commands."""
import hashlib
import json
from pathlib import Path
import re
import duckdb
from freeze_sec import pin, ROOT


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def predict(statement, lang):
    ext = "rs" if lang == "rust" else "tsx?"
    names = set(re.findall(rf"\b[\w.-]+\.(?:{ext})\b", statement))
    return names


def evaluate():
    tasks, scores = [], {}
    for lang in ("rust", "ts"):
        data = ROOT / f"data/{lang}.parquet"
        tree = json.loads((ROOT / "data/swe-tree.json").read_text())
        digest = next(t["lfs"]["oid"] for t in tree if t["path"].startswith(f"data/{lang}-"))
        assert hashlib.sha256(data.read_bytes()).hexdigest() == digest
        table = duckdb.read_parquet(str(data))
        eligible = table.filter("""len(FAIL_TO_PASS)>0 and len(PASS_TO_PASS)>0 and test_patch!=''
                and patch!='' and problem_statement!='' and docker_image!='' and length(base_commit)=40""")
        inputs = eligible.select("instance_id,repo,base_commit,docker_image,problem_statement").fetchall()
        assert len(inputs) >= 100
        # The pilot is marked as development, not eligible for later blind scoring.
        selected = sorted(inputs, key=lambda r: sha("perfit-v1:" + r[0]))[:100]
        predictions = {}
        for iid, repo, commit, image, issue in selected:
            predictions[iid] = predict(issue, lang)
            tasks.append(dict(id=iid, repo=repo, base=commit, image=image, statement_sha256=sha(issue),
                              language=lang, filenames=sorted(predictions[iid])))
        labels = dict(eligible.select("instance_id, patch").fetchall())
        hits = []
        for iid, guesses in predictions.items():
            paths = re.findall(r"^\+\+\+ b/([^\t\n]+)", labels[iid], re.M)
            if guesses.intersection(Path(path).name for path in paths):
                hits.append(iid)
        scores[lang] = dict(available=len(table), eligible=len(inputs), selected=len(selected),
                            repos=len({r[1] for r in selected}), with_name=sum(map(bool, predictions.values())),
                            filename_overlap=len(hits))
    assert len({t["id"] for t in tasks}) == 200
    pin(ROOT / "data/swe-200.json", json.dumps(tasks, indent=2).encode())
    print(scores)
    (ROOT / "results/swe.json").write_text(json.dumps(scores, indent=2))

    # Decode only literal input/output cases from this inspected upstream patch.
    # Do not execute shell commands, test code or arbitrary patch contents.
    iid = "remotion-dev__remotion-5529"
    patch = table.filter(f"instance_id='{iid}'").select("test_patch").fetchall()[0][0]
    parsed = []
    for block in patch.split("test('")[1:]:
        def number(field):
            return float(re.search(rf"\b{field}:\s*([\d.]+),", block)[1])
        expected = [int(v) for v in re.findall(r"expect\(result.actual(?:Width|Height)\).toBe\((\d+)\)", block)]
        assert len(expected) == 2
        parsed.append([number("width"), number("height"), number("scale"),
                       re.search(r"codec: '([^']+)'", block)[1],
                       "wantsImageSequence: true" in block, expected])
    assert len(parsed) == patch.count("test(") == 13
    pin(ROOT / "data/repair-checks.json", json.dumps(parsed).encode())


if __name__ == "__main__":
    evaluate()
