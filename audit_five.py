"""Read-only comparison after round five. No policy search, promotion or retries."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import accept_heuristics as audit
from five_policy import ARMS, tags


def read(path):
    return json.loads(path.read_text())


def validate(manifest, expected):
    if audit.canonical(manifest) != expected or len(manifest["history"]) != 5:
        raise ValueError("Expected five frozen candidates")
    for path, pin in manifest["sources"].items():
        if audit.canonical((ROOT / path).read_text()) != pin:
            raise ValueError("Changed program")
    parent = manifest["base"]["candidate"]["record"]["digest"]
    rules = []
    for n, step in enumerate(manifest["history"], 1):
        if step["change"] is not None:
            if step["change"]["action"] not in ARMS:
                raise ValueError("Unsupported action")
            rules.append(step["change"])
        if step["round"] != n or step["parent"] != parent or step["rules"] != rules:
            raise ValueError("Invalid generation chain")
        parent = step["record"]["digest"]


def main(run, expected):
    manifest = read(run/"freeze.json")
    validate(manifest, expected)
    lock = manifest["base"]
    baseline = ROOT/"results/heuristics-v2"
    receipt = read(baseline/"phase6.json")
    base = read(baseline/f"predictions-{receipt['predictions']}.json")
    if audit.evaluate(ROOT, lock, base) != receipt:
        raise ValueError("Invalid V2 control")
    known = [r for split in ("dev", "test") for r in read(ROOT/f"data/finqa-{split}.json")]
    excluded = {x for r in known for x in audit.features(r)}
    issuers = {r["id"].split("/")[0] for r in known}
    rows = [r for r in read(ROOT/"data/finqa-train.json") if audit.features(r).isdisjoint(excluded)]
    summary = []
    previous = [r["portfolio"] for r in base]
    for step, output in zip(manifest["history"], read(run/"predictions.json"), strict=True):
        slices = {}
        for row, pred, ids, prior in zip(rows, base, output, previous, strict=True):
            if row["id"] != pred["id"]:
                raise ValueError("Wrong question order")
            flags = tags(row["qa"]["question"], pred["numeric"], row["pre_text"], row["table"])
            route = lock["candidate"]["policy"]
            for rule in step["rules"]:
                if rule["when"].items() <= flags.items():
                    route = dict(version=2, routes=dict.fromkeys(route["routes"], rule["action"]))
            audit.check_routes(row, pred | {"portfolio": ids}, route, lock["legacy"])
            gold = set(row["qa"]["gold_inds"])
            valid = {f"text_{i}" for i in range(len(row["pre_text"])+len(row["post_text"]))}
            valid.update(f"table_{i}" for i in range(len(row["table"])))
            correct = audit.grade(pred["numeric"], ids, gold, valid)
            original = gold.issubset(pred["portfolio"])
            groups = ["all", "+".join(sorted({key.split("_")[0] for key in gold}))]
            if row["id"].split("/")[0] not in issuers:
                groups.append("other_issuers")
            for g in groups:
                item = slices.setdefault(g, dict.fromkeys(["n", "portfolio", "extra", "fixed", "lost",
                    "fixed_vs_previous", "lost_vs_previous","changed"], 0))
                item["n"] += 1
                item["portfolio"] += correct
                item["extra"] += len(ids)-len(pred["numeric"])
                item["fixed"] += correct and not original
                item["lost"] += original and not correct
                item["changed"] += ids != prior
                item["fixed_vs_previous"] += correct and not gold.issubset(prior)
                item["lost_vs_previous"] += not correct and gold.issubset(prior)
        checks = {g: receipt["slices"][g] | stats for g, stats in slices.items()}
        reasons = audit.acceptance(checks)
        reasons.extend("vs_v2:"+g for g, stats in slices.items()
                       if stats["portfolio"] < receipt["slices"][g]["portfolio"])
        if slices["all"]["extra"] > receipt["slices"]["all"]["extra"]:
            reasons.append("more_cost_than_v2")
        summary.append(dict(round=step["round"], change=step["change"], slices=slices,
                            blockers=reasons, status="hold" if reasons else "needs_blind_review"))
        previous = output
        print(step["round"], slices["all"], reasons)
    return dict(freeze=expected, rounds=summary, baseline=receipt["slices"],
                stopped_after=5, production_authorized=False)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    result = main(path, sys.argv[2])
    with (path/"comparison.json").open("x") as output:
        json.dump(result, output, indent=2, sort_keys=True)
