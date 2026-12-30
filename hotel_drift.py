"""Post-hoc attribution of hits in a fixed global queue. No re-ranking."""
import argparse
import math
from pathlib import Path

import hotel_data
import hotel_trial
from email_trial import ROOT, component

TEST = "fa995ab09d4eb4635419f854a8d1e5f9cb3fe0f99319a7d8bf22afd6e441ab3f"
LOCK = "7b6a61561c405d67ba8e75b8300c6f5f6ece2ae403d0bfc37755c723f11d62ba"


def weights(scores, slots):
    if not 0 < slots <= len(scores):
        raise ValueError("invalid capacity")
    cutoff = sorted(scores, reverse=True)[slots - 1]
    share = (slots - sum(s > cutoff for s in scores)) / scores.count(cutoff)
    return [share if s == cutoff else float(s > cutoff) for s in scores]


def attribute(panel, rows, report, audit):
    slices = {"month": {}, "hotel": {}}
    for arm in ("baseline", "candidate"):
        scores, labels = panel[arm], panel["labels"]
        if (labels != [r[1] for r in rows] or
                audit.verify(scores, labels, panel["divisor"], report[arm]) is not True):
            raise ValueError("audit disagreement")
        for (features, outcome, day), w in zip(rows, weights(scores, report[arm]["slots"])):
            for key, value in (("month", day[:7]), ("hotel", features["hotel"])):
                group = slices[key].setdefault(value, {})
                counts = group.setdefault(arm, [0., 0.])
                counts[0] += w
                counts[1] += w * outcome
        for groups in slices.values():
            for i, metric in enumerate(("slots", "hits")):
                if not math.isclose(math.fsum(g[arm][i] for g in groups.values()),
                                    report[arm][metric], abs_tol=1e-8):
                    raise ValueError("incomplete attribution")
    return slices


def run(args):
    root = ROOT / "results/hotels"
    raw = (root / (TEST + ".json")).read_bytes()
    batch = component(args.nox / "tools/operations/decision_batch.py").DecisionBatch()
    test = batch.verify(raw, TEST)
    frozen = batch.verify((root / (LOCK + ".json")).read_bytes(), LOCK)
    if test["lock"] != LOCK or test["choice"] != frozen["choice"]:
        raise ValueError("unmatched transfer test")
    # Synthetic replay grants and clock, never production authorization.
    case = "accuracy:hotels"
    grant = dict(case=case, scope="accuracy", recipient="replay", receipt=TEST,
                 expires_at=2, revoked=False)
    ref = dict(source=hotel_trial.SOURCE, receipt=TEST, observed_at=0, expires_at=2)
    review, = batch.run([dict(case=case, references=[ref])], fetch={TEST: raw}.__getitem__,
                        grants=lambda: [grant], recipient="replay", clock=lambda: 1)
    original = test["reports"]["hotels"]
    if (review.get("references") != [TEST] or
            any(review.get(k) != v for k, v in original["gate"].items())):
        raise ValueError("decision changed")
    rank, model = [component(args.bi / "services/api/app" / (m + ".py"))
                   for m in ("operations_rank", "accuracy_rank")]
    audit = component(args.cto / "tools/route_audit.py")
    data = hotel_data.load(ROOT / "data/hotels.csv", hotel_trial.SOURCE)
    for split, report in (("validation", frozen["validation"]), ("test", original["report"])):
        rows = data[split]
        panel = hotel_trial.panel(data["train"], rows, rank, model)
        for dim, groups in attribute(panel, rows, report, audit).items():
            for name, group in groups.items():
                b, c = group["baseline"], group["candidate"]
                print(split, dim, name, f"slots {b[0]:.2f} -> {c[0]:.2f}",
                      f"hits {b[1]:.2f} -> {c[1]:.2f}, change {c[1]-b[1]:+.2f}")
    print(review)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name, repo in (("bi", "BI"), ("cto", "CTOLoopRust"), ("nox", "NOX")):
        parser.add_argument("--" + name, type=Path, default=ROOT.parent / repo)
    run(parser.parse_args())
