"""Replay a fixed, local decision campaign; grants are test fixtures, not production IAM."""
import argparse
from copy import copy
from functools import cache
import json
from pathlib import Path

from decision_round import summarize
from email_trial import ROOT, component, digest

PINS = {
    "accuracy": "0064bc1973994a0753a9c3555ede26415ca290cd25931c2b7a3e4421134301ae",
    "email": "3c9cff0fc827824341414a64c6b944613aa10d5c57bca4ff1eb7745eeb0601f3",
    "retention": "5684fba51f849af32d43dee0061172dda48fc420b6417689ee53cb0fa5de5435",
    "ads": "d14a9f0c30f14fb564995220d89189e141740176a527ab62a0ded1b867bfb1e1",
}
# Historical replay clock and validity window, not acquisition timestamps.
AS_OF = 1798675200
READER = "offline-review"


@cache
def replay_adapters():
    # Cache code only. Other studies import the campaign pins without
    # necessarily having either of these adjacent adapters installed.
    return (component(ROOT.parent / "LLM-CLAW/tools/replay_receipts.py"),
            component(ROOT.parent / "LLM-MemShare/tools/replay_grants.py"))


def replay(batch, routing, router, root=ROOT / "results", *, optimized=True):
    # Only this immutable historical campaign has a fixed clock and generates
    # all its grants internally. Keep the supplied batch unchanged for live use.
    if optimized:
        receipts, fixtures = replay_adapters()
        batch = copy(batch)
        batch.verify = receipts.reader(batch.verify)
    blobs, items, grants, historical = {}, [], [], {}
    for kind, pin in PINS.items():
        raw = (root / kind / (pin + ".json")).read_bytes()
        body = batch.verify(raw, pin)
        blobs[pin] = raw
        group = {"accuracy": "reports", "email": "policies"}.get(kind, "holdout")
        for key, entry in body[group].items():
            case = kind + ":" + key
            historical[case] = entry["gate"]["decision"]
            source = entry["dataset"] if kind == "accuracy" else body["dataset"]
            items.append(dict(case=case, references=[dict(source=source, receipt=pin,
                              observed_at=AS_OF-1, expires_at=AS_OF+1)]))
            grants.append(dict(case=case, scope=kind, recipient=READER, receipt=pin,
                               revoked=False, expires_at=AS_OF+1))
    if optimized:
        grants = fixtures.snapshot(grants, batch.allowed)
        batch.allowed = fixtures.permits
    results = batch.run(items, fetch=blobs.__getitem__, grants=lambda: grants,
                        recipient=READER, clock=lambda: AS_OF)
    decisions = {r["case"]: r for r in results}
    for case, expected in historical.items():
        item = decisions[case]
        if (item.get("decision") != expected or not item.get("references")
                or item["production_authorized"] is not False):
            raise ValueError("review disagreement: " + case)

    # Bind fresh validation locks and independently rescored test metrics to
    # the historical accuracy receipt, without letting holdout outcomes choose.
    current = batch.verify((root / "routing" / (routing + ".json")).read_bytes(), routing)
    previous = batch.verify(blobs[PINS["accuracy"]], PINS["accuracy"])["reports"]
    rows = current["results"]
    if len(rows) != len(previous) or {r["case"] for r in rows} != set(previous):
        raise ValueError("incomplete replay")
    for row in rows:
        entry = previous[row["case"]]
        locked = {k: row[k] for k in ("case", "dataset", "validation", "choice")}
        if (digest(locked) != row["lock"] or row["dataset"] != entry["dataset"]
                or router.select(row["validation"]) != row["choice"]
                or set(row["test"]) != {"baseline", "candidate", "paired"}
                or any(row["test"][k] != entry["report"][k] for k in row["test"])):
            raise ValueError("holdout drift: " + row["case"])
    totals, lessons = summarize(rows, component(ROOT.parent / "PERFITRSI/tools/route_regret.py"),
                                component(ROOT.parent / "LLM-KEE/tools/route_lesson.py"))
    if totals != current["totals"] or lessons != current["lessons"]:
        raise ValueError("summary or learning drift")
    return dict(reviews=results, routing=routing, totals=totals,
                production_authorized=False, replay_only=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nox", type=Path, default=ROOT.parent / "NOX")
    parser.add_argument("--bi", type=Path, default=ROOT.parent / "BI")
    parser.add_argument("routing", help="Trusted SHA256 from decision_round.py")
    args = parser.parse_args()
    if len(args.routing) != 64 or any(c not in "0123456789abcdef" for c in args.routing):
        parser.error("expected a receipt digest")
    batch = component(args.nox / "tools/operations/decision_batch.py").DecisionBatch()
    body = replay(batch, args.routing, component(args.bi / "services/api/app/decision_router.py"))
    print(json.dumps(dict(body=body, receipt=digest(body)), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
