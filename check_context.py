"""Offline replay checks. Passing only permits further evaluation, not deployment."""
import json
import sys

from context_reports import LOCK, ROOT, dataset, inputs, read, score, stress


def blockers(summary):
    reasons = []
    if summary["context"] <= summary["numeric"]:
        reasons.append("no_overall_gain")
    for name in ("table", "text", "table+text", "other_issuers"):
        group = summary.get("other_issuers") if name == "other_issuers" else summary["groups"].get(name)
        if not group or not group["n"]:
            reasons.append("missing:" + name)
        elif group["context"] < group["numeric"]:
            reasons.append("regression:" + name)
    return reasons


def verify():
    result = json.loads((ROOT / "results/context-stress.json").read_text())
    if inputs() != json.loads(LOCK.read_text()) or inputs() != result["inputs"]:
        raise ValueError("Stale replay")
    known = {row["id"].split("/")[0] for s in ("dev", "test") for row in dataset(s)}
    cases = result["cases"]
    for row, ref, case in zip(stress(), read("stress")["cases"], cases, strict=True):
        before = ref["hits"]["numeric"]
        expected = before.copy()
        pre = row["pre_text"]
        lead = f"text_{len(pre)-1}"
        body = {f"table_{i}" for i in range(1, len(row["table"]))}
        if (len(before) == 5 and before[-1].startswith("text_") and body.intersection(before)
                and pre and pre[-1].strip() and lead not in before):
            expected[-1] = lead
        gold = set(row["qa"]["gold_inds"])
        group = "+".join(sorted({key.split("_")[0] for key in gold}))
        if not gold or row["id"] != ref["id"] or case != dict(
            id=row["id"], group=group, before=before, after=expected,
            numeric=gold.issubset(before), context=gold.issubset(expected)
        ):
            raise ValueError(f"Invalid replay for {row['id']}")
    other = [c for c in cases if c["id"].split("/")[0] not in known]
    groups = {g: score([c for c in cases if c["group"] == g]) for g in {c["group"] for c in cases}}
    summary = dict(**score(cases), groups=groups, other_issuers=score(other),
                   issuer_count=len({c["id"].split("/")[0] for c in other}))
    if summary != result["summary"]:
        raise ValueError("Inconsistent group totals")
    return blockers(summary)


if __name__ == "__main__":
    reasons = verify()
    print(json.dumps(dict(status="hold" if reasons else "evaluate_further", reasons=reasons)))
    if reasons and "--require-pass" in sys.argv:
        sys.exit(2)
