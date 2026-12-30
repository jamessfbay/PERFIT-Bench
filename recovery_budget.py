"""Post-hoc V3 diagnostics. Never used for selection or inheritance."""
from collections import Counter
import json

import heuristics as h
from recovery import OUT, extract, pins
from recovery_policy import rank


def main():
    def read(name):
        return json.loads((OUT / f"{name}.json").read_text())

    report, lock, pred = read("comparison"), read("freeze"), read("predictions")
    if (h.digest(lock) != report["freeze"] or h.digest(pred) != report["predictions"]
            or lock["components"] != pins()):
        raise ValueError("Changed V3 inputs")
    receipt = h.load("phase6")
    baseline = h.load("predictions-" + receipt["predictions"])
    if h.digest(receipt) != lock["v2"] or h.digest(baseline) != receipt["predictions"]:
        raise ValueError("Changed V2 inputs")
    rows, base = h.cases("stress")
    priorities = []
    causes = Counter()
    for i, (page, old, features, new) in enumerate(zip(
            rows, baseline, extract(rows, base), pred["extend"], strict=True)):
        prior = old["portfolio"]
        if old["id"] != page["id"] or old["id"] != pred["ids"][i]:
            raise ValueError("Mismatched cases")
        ranked = [(s, key) for s, key in rank(features, lock["weights"]) if key not in prior]
        if new != prior + [key for _, key in ranked[:1]]:
            raise ValueError("Extension replay drift")
        if ranked:
            priorities.append((-ranked[0][0], i))
    for percent in [10, 25, 50, 100]:
        chosen = sorted(priorities)[:len(priorities) * percent // 100]
        fixed = Counter()
        for _, i in chosen:
            gold = set(rows[i]["qa"]["gold_inds"])
            if not gold <= set(baseline[i]["portfolio"]) and gold <= set(pred["extend"][i]):
                group = "+".join(sorted({key.split("_")[0] for key in gold}))
                fixed[group] += 1
                if percent == 100:
                    causes[len(gold - set(base[i]))] += 1
        print(percent, len(chosen), sum(fixed.values()), dict(fixed))
    print("Repairs by number of initially missing IDs:", dict(causes))
    if sum(causes.values()) != report["groups"]["all"]["extend"]["fixed"]:
        raise ValueError("Repair count mismatch")


if __name__ == "__main__":
    main()
