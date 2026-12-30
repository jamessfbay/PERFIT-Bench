"""Evidence-ID completeness only. No answer, investment, or release authority."""
from collections import Counter


def documents(row):
    return ({f"text_{i}" for i, text in enumerate(row["pre_text"] + row["post_text"]) if text.strip()}
            | {f"table_{i}" for i, cells in enumerate(row["table"]) if " ".join(cells).strip()})


def summarize(rows, base, prior, outputs, unseen=None):
    if set(outputs) != {"one", "two", "extend", "control"}:
        raise ValueError("Missing policy or control")
    columns = {"v2": prior, **outputs}
    if any(len(v) != len(rows) for v in columns.values()):
        raise ValueError("Unpaired candidate")
    groups = {}
    causes = Counter()
    for i, (row, orig, v2) in enumerate(zip(rows, base, prior, strict=True)):
        gold = set(row["qa"]["gold_inds"])
        valid = documents(row)
        if not gold or not 0 <= len(orig) <= 5:
            raise ValueError("Missing labels or invalid initial budget")
        original = gold <= set(v2)
        if not original:
            causes["invalid" if not gold <= valid else
                   "multi" if len(gold - set(orig)) > 1 else "single"] += 1
        slices = ["all", "+".join(sorted({k.split("_")[0] for k in gold}))]
        if unseen and row["id"].split("/")[0] in unseen:
            slices.append("other_issuers")
        if len(outputs["extend"][i]) != len(outputs["control"][i]):
            raise ValueError("Unpaired extension budget")
        for name, col in columns.items():
            ids = col[i]
            start = v2 if name in ("extend", "control") else orig
            if (ids[:len(start)] != start or len(ids) != len(set(ids))
                    or len(ids) > len(start) + (2 if name == "two" else 1)
                    or not set(ids[len(orig):]) <= valid):
                raise ValueError("Invalid evidence, prefix or budget")
            good = gold <= set(ids)
            for label in slices:
                bucket = groups.setdefault(label, {}).setdefault(name, Counter())
                bucket.update(n=1, correct=int(good), fixed=int(good and not original),
                              lost=int(original and not good), extra=len(ids)-len(orig),
                              double=int(len(ids)-len(orig)==2))
    for key in ["one", "two"]:
        if groups["all"][key]["extra"] > groups["all"]["v2"]["extra"]:
            raise ValueError("Exceeded V2 batch budget")
    return dict(groups=groups, gaps=dict(causes))


def blockers(report, name):
    totals = report["groups"]["all"]
    candidate = totals[name]
    reasons = []
    if candidate["extra"] > totals["v2"]["extra"]:
        reasons.append("more_cost")
    if candidate["correct"] <= totals["v2"]["correct"]:
        reasons.append("no_gain")
    if candidate["lost"]:
        reasons.append("lost_cases")
    for group, values in report["groups"].items():
        if values[name]["correct"] < values["v2"]["correct"]:
            reasons.append("regression:" + group)
    if report["gaps"].get("invalid"):
        reasons.append("invalid_reference")
    return reasons
