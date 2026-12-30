"""Audit the data and code pins without rerunning search or selecting another candidate."""
import json

from compare_reports import ROOT, LOCK, PINS, dataset, source_hashes


def read(name):
    return json.loads((ROOT / "results" / (name + ".json")).read_text())


def check():
    frozen = json.loads(LOCK.read_text())
    assert frozen == source_hashes()
    for split in ("dev", "test"):
        report = read("report-" + split)
        assert report["inputs"] == frozen and report["dataset_sha256"] == PINS[split]
        rows = report["cases"]
        assert [r["id"] for r in rows] == [r["id"] for r in dataset(split)]
        assert len(rows) == len({r["id"] for r in rows})
        for key in ("raw", "headers", "report"):
            assert sum(r[key] for r in rows) == report["summary"][key]
        assert sum(not r["headers"] and r["report"] for r in rows) == report["rsi"]["fixed"]
        assert {r["id"] for r in rows if r["headers"] and not r["report"]} == {
            r["id"] for r in report["regressions"]}
    issuers = {r["id"].split("/")[0] for r in dataset("dev")}
    external = [r for r in read("report-test")["cases"] if r["id"].split("/")[0] not in issuers]
    print("Unseen issuer subset:",len(external),sum(r["headers"] for r in external),sum(r["report"] for r in external))
    ph = read("launch-match")
    assert ph["summary"]["commercial_validation"] is False
    assert len(ph["matches"]) == ph["summary"]["joins"]["matched"]
    assert sum(ph["summary"]["joins"].values()) == ph["summary"]["eligible"]
    print("Both splits, paired outcomes and launch joins verified.")


if __name__ == "__main__":
    check()
