"""Offline checks for the catalog report, including governance boundaries."""
import json
import re

from catalog import ROOT, check_sources


def result(name):
    return json.loads((ROOT / "results" / (name + ".json")).read_text())


def main():
    check_sources()
    doc = (ROOT / "CATALOG.zh-CN.md").read_text()
    assert list(map(int, re.findall(r"^\| (\d+) \|", doc, re.M))) == list(range(3, 40))
    ph = result("product-hunt")["summary"]
    assert sum(ph["status"].values()) == ph["n"] == 2291
    for state, count in ph["status"].items():
        assert sum(r.get(state, 0) for r in ph["by_ai"].values()) == count
    windows = result("radar")["summary"]["windows"].values()
    assert all(row[m]["observed"] == 100 for row in windows for m in ("volume","momentum"))
    assert [sum(row[m]["grew_25pct"] for row in windows) for m in ("volume","momentum")] == [28,75]
    assert sum(row["stratified"]["n"] for row in windows) == 199
    assert all(0 <= r["stratified"]["control_lower"] <= r["stratified"]["control_upper"]
               < r["stratified"]["hits"] for r in windows)
    drafts = result("discovery")
    assert drafts["summary"]["authorized"] is False and len(drafts["handoffs"]) == 3
    for d in drafts["handoffs"]:
        assert d["workflow_documented"] is False and d["gaps"]
        assert d["sources"] and all(s["kind"] == "public_context" for s in d["sources"])
    fin = result("finqa")
    cases = fin["cases"]
    assert len({r["id"] for r in cases}) == len(cases) == 883
    for group in fin["groups"].values():
        assert "{baseline}→{with_headers}/{total}".format(**group) in doc
    for metric in ("baseline","with_headers"):
        assert sum(g[metric] for g in fin["groups"].values()) == fin["summary"][metric]
    broken = {c["id"] for c in cases if c["reference_correct"] and not c["candidate_correct"]}
    assert broken == {r["id"] for r in result("finqa-review")}
    assert len(broken) == fin["rsi"]["broken"] == 13
    assert not fin["rsi"]["observed_target_met"] and fin["rsi"]["fixed"] == 113
    old = result("retail")
    repeat = result("retail-2010")
    assert max(r["month"] for r in repeat["months"]) < min(r["month"] for r in old["months"])
    assert [sum(m[k+"_hits"] for m in repeat["months"]) for k in
            ("recency","frequency","frequency_recency")] == [350,665,655]
    print("Verified 37 catalog rows, input hashes, paired scores, handoffs and replay dates.")


if __name__ == "__main__":
    main()
