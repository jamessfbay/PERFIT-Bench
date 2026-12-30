"""Frozen, paired top-five stress test. No answer or evidence labels go to search."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from business import save
from compare_reports import KG, LOCK, ROOT, PINS, dataset, source_hashes

TRAIN = "49f237eb9779b569473b26b08048867d04635a7cc39ad6a7a5664c55bb428db6"
FREEZE = ROOT / "results/numeric-v1.lock.json"


def pins():
    files = source_hashes()
    if files != json.loads(LOCK.read_text()):
        raise ValueError("V1 baseline has changed")
    for path in [Path(__file__), KG / "examples/numeric_report.rs", KG / "Cargo.lock"]:
        files[str(path.relative_to(ROOT.parent))] = sha256(path.read_bytes()).hexdigest()
    return dict(files=files, datasets=dict(**PINS, train=TRAIN))


def keys(row):
    page = [row["pre_text"], row["post_text"], row["table"]]
    body = " ".join(json.dumps(page, ensure_ascii=False).casefold().split())
    return {("file", row["filename"]), ("page", sha256(body.encode()).hexdigest()),
            ("query", " ".join(row["qa"]["question"].casefold().split()))}


def stress():
    raw = (ROOT / "data/finqa-train.json").read_bytes()
    if sha256(raw).hexdigest() != TRAIN:
        raise ValueError("Unexpected training split")
    seen = {key for split in ("dev", "test") for row in dataset(split) for key in keys(row)}
    return [r for r in json.loads(raw) if seen.isdisjoint(keys(r))]


def request(row):
    passages = [dict(id=f"text_{i}", text=p)
                for i, p in enumerate(row["pre_text"] + row["post_text"])]
    for i, cells in enumerate(row["table"]):
        passages.append(dict(id=f"table_{i}", text=" ".join(cells),
                             header=" ".join(row["table"][0]) if i else ""))
    return [row["qa"]["question"], passages]


def evaluate(rows):
    binary = KG / "target/debug/examples/numeric_report"
    for start in range(0, len(rows), 128):
        batch = rows[start:start + 128]
        requests = [request(row) for row in batch]
        result = subprocess.run([binary], input="".join(json.dumps(q) + "\n" for q in requests),
                                text=True, stdout=subprocess.PIPE, check=True)
        for row, query, line in zip(batch, requests, result.stdout.splitlines(), strict=True):
            hits = json.loads(line)
            allowed = {p["id"] for p in query[1]}
            gold = set(row["qa"]["gold_inds"])
            assert gold and set(hits) == {"baseline", "numeric"}
            assert len(hits["baseline"]) == len(hits["numeric"]) <= 5
            assert all(set(ids) <= allowed and len(ids) == len(set(ids)) for ids in hits.values())
            yield dict(id=row["id"], group="+".join(sorted({g.split("_")[0] for g in gold})),
                       baseline=gold.issubset(hits["baseline"]), numeric=gold.issubset(hits["numeric"]),
                       missed=sorted(gold.difference(hits["numeric"])), hits=hits)


def score(cases):
    return dict(n=len(cases), baseline=sum(c["baseline"] for c in cases),
                numeric=sum(c["numeric"] for c in cases),
                fixed=sum(c["numeric"] and not c["baseline"] for c in cases),
                broken=sum(c["baseline"] and not c["numeric"] for c in cases))


def main(mode):
    inputs = pins()
    if mode == "freeze":
        dev = json.loads((ROOT / "results/numeric-dev.json").read_text())
        if dev["inputs"] != inputs:
            raise ValueError("Run development evaluation before freezing")
        with FREEZE.open("x") as file:
            json.dump(inputs, file, indent=2)
        return
    if mode not in {"dev", "stress"}:
        raise ValueError("Expected dev, freeze or stress")
    if mode == "stress" and json.loads(FREEZE.read_text()) != inputs:
        raise ValueError("Candidate or inputs changed")
    subprocess.run(["cargo", "build", "--locked", "--example", "numeric_report",
                    "--target-dir", "target"], cwd=KG, check=True)
    cases = list(evaluate(dataset("dev") if mode == "dev" else stress()))
    assert cases and len(cases) == len({c["id"] for c in cases})
    if mode == "dev":
        ref = json.loads((ROOT / "results/report-dev.json").read_text())
        assert [(c["id"], c["baseline"]) for c in cases] == [(c["id"], c["report"]) for c in ref["cases"]]
    groups = {g: score([c for c in cases if c["group"] == g]) for g in sorted({c["group"] for c in cases})}
    save("numeric-" + mode, dict(inputs=inputs, summary=dict(**score(cases), groups=groups), cases=cases))


if __name__ == "__main__":
    main(sys.argv[1])
