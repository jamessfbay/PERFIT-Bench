"""Offline business feedback adapter. Only monthly aggregates go to the registry."""
from datetime import date
import hashlib
import json
import sys

from business import ROOT, retail
from heuristics import digest, register, save

sys.path.insert(0, str(ROOT.parent / "BI/services/api"))
from app.strategy_feedback import next_strategy

ARMS = ("recency", "frequency", "frequency_recency")


def settle(row):
    start = date.fromisoformat(row["month"])
    return dict(month=row["month"], available=start.replace(month=start.month + 1).isoformat(),
                slots=100, hits=dict(zip(ARMS, row["tie_adjusted"], strict=True)))


def evaluate(batches):
    ledger = []
    for i, batch in enumerate(batches):
        start = date.fromisoformat(batch["month"])
        choice = next_strategy(batches[:i], as_of=start, strategies=ARMS, incumbent="recency")
        hits = batch["hits"][choice["strategy"]]
        metrics = dict(month=batch["month"], observed_hits=hits, budget=batch["slots"],
                       alternatives=batch["hits"], settled_at=batch["available"])
        record = register("retail", choice, metrics, [batches[:i], batch])
        ledger.append(dict(**metrics, decision=choice, record=record, input_digest=digest(batches[:i])))
    return ledger


def main():
    pins = {name: info["sha256"] for path in ["sources.json", "catalog-sources.json"]
            for name, info in json.loads((ROOT / path).read_text()).items() if name in ("retail.zip", "retail-ii.zip")}
    if len(pins) != 2 or any(hashlib.sha256((ROOT/"data"/name).read_bytes()).hexdigest() != v
                             for name, v in pins.items()):
        raise ValueError("Order data drift")
    batches = []
    for year, report in [(2010, "retail-2010"), (2011, "retail")]:
        retail(year)
        batches.extend(settle(row) for row in json.loads((ROOT/f"results/{report}.json").read_text())["months"])
    if len(batches) != 16 or sorted(set(b["month"] for b in batches)) != [b["month"] for b in batches]:
        raise ValueError("Expected 16 ordered periods")
    ledger = evaluate(batches)
    summary = {}
    for year in ("2010", "2011"):
        rows = [r for r in ledger if r["month"].startswith(year)]
        summary[year] = dict(slots=sum(r["budget"] for r in rows),
                             learned=round(sum(r["observed_hits"] for r in rows), 3),
                             **{s:round(sum(r["alternatives"][s] for r in rows), 3) for s in ARMS})
    report = dict(summary=summary, records=ledger, sources=pins, production_authorized=False)
    save("phase7", report)
    print(summary)


if __name__ == "__main__":
    main()
