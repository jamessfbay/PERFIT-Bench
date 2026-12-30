"""Replay frozen numeric shortlists with a page-local table context pass."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from business import save
from numeric_reports import FREEZE, KG, ROOT, dataset, pins, stress

LOCK = ROOT / "results/context-v1.lock.json"


def read(name):
    return json.loads((ROOT / "results" / f"numeric-{name}.json").read_text())


def inputs():
    source = pins()
    if source != json.loads(FREEZE.read_text()):
        raise ValueError("Numeric baseline changed")
    for path in (Path(__file__), KG / "examples/report_context.rs"):
        source["files"][str(path.relative_to(ROOT.parent))] = sha256(path.read_bytes()).hexdigest()
    for split in ("dev", "stress"):
        ranks = [[c["id"], c["hits"]["numeric"]] for c in read(split)["cases"]]
        source[split] = sha256(json.dumps(ranks, separators=(",", ":")).encode()).hexdigest()
    return source


def page(row, ranked):
    pre = row["pre_text"]
    prose = [f"text_{i}" for i in range(len(pre) + len(row["post_text"]))]
    lead = prose[len(pre)-1] if pre and pre[-1].strip() else None
    table = dict(header_id="table_0", lead_in_id=lead,
                 row_ids=[f"table_{i}" for i in range(1, len(row["table"]))])
    return dict(ranked=ranked, prose_ids=prose, tables=[table] if row["table"] else [])


def score(items):
    return dict(n=len(items), numeric=sum(i["numeric"] for i in items),
                context=sum(i["context"] for i in items),
                changed=sum(i["before"] != i["after"] for i in items),
                fixed=sum(not i["numeric"] and i["context"] for i in items),
                broken=sum(i["numeric"] and not i["context"] for i in items))


def evaluate(split, frozen):
    rows = dataset("dev") if split == "dev" else stress()
    prior = read(split)
    if prior["inputs"] != pins():
        raise ValueError("Unrecognized prior run")
    requests = []
    for row, case in zip(rows, prior["cases"], strict=True):
        if row["id"] != case["id"]:
            raise ValueError("Wrong page for candidate list")
        requests.append(page(row, case["hits"]["numeric"]))
    subprocess.run(["cargo", "build", "--locked", "--example", "report_context",
                    "--target-dir", "target"], cwd=KG, check=True)
    output = subprocess.run([KG / "target/debug/examples/report_context"],
                            input="".join(json.dumps(q) + "\n" for q in requests),
                            stdout=subprocess.PIPE, text=True, check=True)
    cases = []
    for row, query, line in zip(rows, requests, output.stdout.splitlines(), strict=True):
        before, after = query["ranked"], json.loads(line)
        if not (len(before) == len(after) == len(set(after)) <= 5 and before[:4] == after[:4]):
            raise ValueError("Ranking budget or position violation")
        if before != after and not (len(after) == 5 and before[4] in query["prose_ids"]
                                    and after[4] == query["tables"][0]["lead_in_id"]
                                    and set(before).intersection(query["tables"][0]["row_ids"])):
            raise ValueError("Unlinked context")
        gold = set(row["qa"]["gold_inds"])
        if not gold:
            raise ValueError("Missing labels")
        cases.append(dict(id=row["id"], group="+".join(sorted({g.split("_")[0] for g in gold})),
                          numeric=gold.issubset(before), context=gold.issubset(after),
                          before=before, after=after))
    summary = score(cases)
    summary["groups"] = {g: score([c for c in cases if c["group"] == g])
                         for g in sorted({c["group"] for c in cases})}
    if split == "stress":
        seen = {r["id"].split("/")[0] for s in ("dev", "test") for r in dataset(s)}
        other = [c for c in cases if c["id"].split("/")[0] not in seen]
        summary["other_issuers"] = score(other)
        summary["issuer_count"] = len({c["id"].split("/")[0] for c in other})
    save("context-" + split, dict(inputs=frozen, summary=summary, cases=cases))


def main(mode):
    frozen = inputs()
    if mode == "freeze":
        dev = json.loads((ROOT / "results/context-dev.json").read_text())
        if dev["inputs"] != frozen:
            raise ValueError("Evaluate this version on dev first")
        with LOCK.open("x") as file:
            json.dump(frozen, file, indent=2)
        return
    if mode not in ("dev", "stress"):
        raise ValueError("Expected dev, freeze or stress")
    if mode == "stress" and frozen != json.loads(LOCK.read_text()):
        raise ValueError("Frozen inputs changed")
    evaluate(mode, frozen)


if __name__ == "__main__":
    main(sys.argv[1])
