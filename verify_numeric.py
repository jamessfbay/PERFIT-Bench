"""Recompute the paired results from frozen inputs, passage IDs and source labels."""
from collections import Counter
import json

from numeric_reports import FREEZE, ROOT, dataset, pins, request, stress


def verify(mode, rows):
    result = json.loads((ROOT / f"results/numeric-{mode}.json").read_text())
    assert result["inputs"] == json.loads(FREEZE.read_text()) == pins()
    counts = Counter()
    for row, case in zip(rows, result["cases"], strict=True):
        assert row["id"] == case["id"]
        valid = {p["id"] for p in request(row)[1]}
        before, after = (case["hits"][k] for k in ("baseline", "numeric"))
        assert len(before) == len(after) == len(set(before)) == len(set(after)) <= 5
        assert set(before + after) <= valid
        gold = set(row["qa"]["gold_inds"])
        assert gold and sorted(gold - set(after)) == case["missed"]
        pair = (not gold.difference(before), not gold.difference(after))
        assert pair == (case["baseline"], case["numeric"])
        counts[pair] += 1
    summary = result["summary"]
    assert counts.total() == summary["n"] == len(rows)
    assert counts[False, True] == summary["fixed"]
    assert counts[True, False] == summary["broken"]
    assert summary["baseline"] == counts[True, True] + summary["broken"]
    assert summary["numeric"] == counts[True, True] + summary["fixed"]
    print(mode, counts)


if __name__ == "__main__":
    verify("dev", dataset("dev"))
    verify("stress", stress())
