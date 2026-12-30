"""Check local replay results and source pins; never grants action authority."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text())


def digest(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


if __name__ == "__main__":
    for name, spec in read("sources.json").items():
        assert digest("data/" + name) == spec["sha256"], name
    sec = read("results/sec.json")
    old = read("../NOX/.nox_data/sec-evidence-replays/sec-8k-frozen-200-v1/manifest.json")["cases"]
    cases = []
    for i in range(5):
        folder = f"data/sec/{i}/"
        manifest = read(folder + "manifest.json")
        assert digest(folder + "manifest.json") == sec["manifests"][i]
        assert digest(folder + "packets.jsonl") == manifest["frozen_packets"]["sha256"]
        cases.extend(manifest["cases"])
    assert len(cases) == len(sec["rows"]) == 1000
    for field in ("subject_hash", "primary_raw_sha256", "record_id"):
        seen = {c[field] for c in cases}
        assert len(seen) == 1000 and seen.isdisjoint(c[field] for c in old)
    for r, c in zip(sec["rows"], cases, strict=True):
        assert r["archive"] == c["complete_submission"]["sha256"]
        assert r["accession"] == c["accession_number"]
        assert r["disposition"] == "needs_review"
    assert len(sec["changes"]) == 15
    assert sum(r["primary"] and not r["missing"] for r in sec["rows"]) == 885
    assert all(not c["regressions"] for c in sec["changes"])
    assert {r["accession"] for r in sec["recovered"]} == {
        "0000850429-04-000068", "0000943440-09-000682", "0000083402-10-000017", "0000073020-13-000018"}
    assert all(t["kind"] == "same_filing_reference" for r in sec["recovered"] for t in r["receipts"])
    tasks = read("data/swe-200.json")
    assert len(set(t["id"] for t in tasks)) == len(tasks) == 200
    assert len({t["repo"] for t in tasks}) == 98
    pilot = read("results/repair.json")
    assert pilot["task"] in {t["id"] for t in tasks}
    assert [(sum(r["self"]),sum(r["upstream"])) for r in pilot["experiments"]] == [(5,6),(7,8),(5,13)]
    validation = {"development": [pilot["task"]], "remaining_not_run":
                  [t["id"] for t in tasks if t["id"] != pilot["task"]]}
    (ROOT / "results/swe-split.json").write_text(json.dumps(validation, indent=2))
    retail = read("results/retail.json")["summary"]
    assert [retail[k] for k in ("slots","recency","frequency","frequency_recency")] == [800,354,701,694]
    leads = read("results/opportunities.json")["shortlist"]
    assert len({(l["agency_name"],l["pin"]) for l in leads}) == 20
    assert not any(l["matches"] for l in leads)
    print("Source integrity, issuer separation, replay and pilot checks passed.")
