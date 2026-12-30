"""Paired top-five retrieval evaluation; never pass labels or answer text to LLM-KG."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from business import ROOT, save

ENGINE = ROOT / "target/debug/perfit-passage-eval"
KG = ROOT.parent / "LLM-KG"
PINS = {"dev": "a847fb7e0d61a3125a1e2909852df6b89f1ee64d2c5ff1bf689e332214deee51",
        "test": "831dbfb2e785dbc227f895ce3f24046433467aec67b09db2bd6ac7692a8a30dc"}
LOCK = ROOT / "results/report-v1.lock.json"


def source_hashes():
    paths = [Path(__file__), ROOT/"src/main.rs", ROOT/"Cargo.lock",
             KG/"src/report.rs", KG/"src/lib.rs", KG/"src/ranking.rs"]
    return {str(p.relative_to(ROOT.parent)): sha256(p.read_bytes()).hexdigest() for p in paths}


def dataset(split):
    raw = (ROOT / f"data/finqa-{split}.json").read_bytes()
    if sha256(raw).hexdigest() != PINS[split]:
        raise ValueError("Dataset digest mismatch")
    return json.loads(raw)


def predict(rows):
    plain, structured, ids = [], [], []
    for row in rows:
        question = row["qa"]["question"]
        passages = [dict(id=f"text_{i}", text=text) for i,text in enumerate(row["pre_text"]+row["post_text"])]
        table = row["table"]
        for i, cells in enumerate(table):
            passages.append(dict(id=f"table_{i}",text=" ".join(cells),header=" ".join(table[0]) if i else ""))
        ids.append([p["id"] for p in passages])
        for enrich in (False, True):
            docs = [(p["header"]+" " if enrich and p.get("header") else "") + p["text"] for p in passages]
            plain.append(json.dumps([question,docs]))
        structured.append(json.dumps([question,passages]))

    def run(data, *flags):
        result = subprocess.run([ENGINE,*flags],input="\n".join(data)+"\n",stdout=subprocess.PIPE,text=True,check=True)
        return [json.loads(line) for line in result.stdout.splitlines()]

    ranked = run(plain)
    out = []
    for keys, a, b, c in zip(ids, ranked[::2], ranked[1::2], run(structured,"--report"), strict=True):
        assert len(c) <= 5 and len(set(c)) == len(c) and set(c).issubset(keys)
        out.append(dict(raw=[keys[i] for i in a], headers=[keys[i] for i in b], report=c))
    return out


def evaluate(split):
    hashes = source_hashes()
    if split == "test" and json.loads(LOCK.read_text()) != hashes:
        raise ValueError("Freeze the selected implementation first")
    data = dataset(split)
    dev = dataset("dev")
    dev_pages = {x["filename"] for x in dev}
    dev_questions = {x["qa"]["question"].strip().casefold() for x in dev}
    rows, review = [], []
    for case, result in zip(data, predict(data), strict=True):
        gold = set(case["qa"]["gold_inds"])
        assert gold
        flags = {k:gold.issubset(v) for k,v in result.items()}
        row = dict(id=case["id"], group="+".join(sorted({key.split("_")[0] for key in gold})),
                   unseen=case["filename"] not in dev_pages and case["qa"]["question"].strip().casefold() not in dev_questions,
                   **flags)
        if row["headers"] and not row["report"]:
            review.append(dict(id=row["id"],missed=sorted(gold-set(result["report"])),**result))
        rows.append(row)
    assert len({r["id"] for r in rows}) == len(rows)

    def score(items):
        return {"n":len(items),**{key:sum(r[key] for r in items) for key in ["raw","headers","report"]}}

    request = dict(schema="perfit-rsi-error-target/v1",design="fixed_benchmark",target_factor=2,
                   reference="headers",candidate="report",cases=[
                       dict(id=r["id"],reference_correct=r["headers"],candidate_correct=r["report"]) for r in rows])
    result = subprocess.run([ROOT.parent/"PERFITRSI/target/release/rsi","error-target","-"],
                            input=json.dumps(request),text=True,stdout=subprocess.PIPE,check=True)
    rsi = json.loads(result.stdout)
    assert rsi["broken"] == len(review)
    groups = {key:score([r for r in rows if r["group"]==key]) for key in sorted({r["group"] for r in rows})}
    summary = dict(**score(rows), groups=groups, fixed=rsi["fixed"], broken=rsi["broken"],
                   insufficient_budget=sum(len(r["qa"]["gold_inds"])>5 for r in data))
    if split == "test":
        summary["unseen_page_and_question"] = score([r for r in rows if r["unseen"]])
    save("report-"+split,dict(summary=summary,rsi=rsi,inputs=hashes,dataset_sha256=PINS[split],
                             regressions=review,cases=rows))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "freeze":
        current = source_hashes()
        assert json.loads((ROOT/"results/report-dev.json").read_text())["inputs"] == current
        with LOCK.open("x") as file:
            json.dump(current,file,indent=2)
    else:
        evaluate(mode)
