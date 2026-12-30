"""Offline Orange retention trial: two frozen rankings, one randomized holdout."""
import argparse
from collections import Counter
import hashlib
import json
from math import isclose, isfinite, sqrt
from pathlib import Path
from statistics import fmean, variance

from email_trial import ROOT, component, digest

POLICIES = ("risk", "uplift")
ARMS = ("control", "treated")


def partition(rows):
    """Pin the split on observable profiles only. This snapshot has unique profiles."""
    grouped = {digest(["orange-v1", x]): (x, t, y) for x, t, y in rows}
    if len(grouped) != len(rows) or len(rows) < 10:
        raise ValueError("duplicate profile or too few rows")
    ordered = [grouped[k] for k in sorted(grouped)]
    boundary = len(rows) // 2
    return ordered[:boundary], ordered[boundary:]


def select(predictions, features):
    n = len(features)
    if len(predictions) != n or any(type(s) not in (float, int) or not isfinite(s)
                                    for s in predictions):
        raise ValueError("invalid predictions")
    order = sorted(range(n), key=lambda i: (-predictions[i],
                                            digest(["orange-tie-v1", features[i]])))
    return set(order[:n // 5])


def contrast(rows, weights):
    """Positive means reduced churn. Subtract policies before estimating uncertainty."""
    samples = ([], [])
    for (_, t, y), weight in zip(rows, weights, strict=True):
        samples[t].append(weight * y)
    if min(map(len, samples)) < 2:
        raise ValueError("insufficient arm support")
    estimate = fmean(samples[0]) - fmean(samples[1])
    radius = 1.96 * sqrt(sum(variance(a) / len(a) for a in samples))
    return dict(estimate=estimate, lower=estimate-radius, upper=estimate+radius)


def run(rows, score, gate, *, dataset_verified=False):
    train, test = partition(rows)
    features = [x for x, _, _ in test]
    predictions = score(train, features)
    n = len(test)
    slots = n // 5
    policies = {m: select(predictions[m], features) for m in POLICIES}
    random = contrast(test, [1.] * n)
    totals, events = Counter(), Counter()
    for _, t, y in test:
        totals[ARMS[t]] += 1
        events[ARMS[t]] += y
    holdout = {}
    for mode, chosen in policies.items():
        counts, churns = Counter(), Counter()
        for index in chosen:
            _, t, y = test[index]
            counts[ARMS[t]] += 1
            churns[ARMS[t]] += y
        weights = [n / slots if i in chosen else 0. for i in range(n)]
        report = dict(n=n, slots=slots, metric="retained_2m", counts=dict(counts),
                      arm_counts=dict(totals), arm_churns=dict(events),
                      churns=dict(churns), absolute=contrast(test, weights),
                      advantage=contrast(test, [v - 1 for v in weights]),
                      dataset_verified=dataset_verified, split_disjoint=True,
                      production_authorized=False)
        if not isclose(report["absolute"]["estimate"] - random["estimate"],
                       report["advantage"]["estimate"], abs_tol=1e-12):
            raise ValueError("inconsistent random comparison")
        holdout[mode] = dict(report=report, gate=gate(report))
    risk, uplift = (policies[m] for m in POLICIES)
    paired = contrast(test, [((i in uplift) - (i in risk)) * (n / slots) for i in range(n)])
    difference = (holdout["uplift"]["report"]["absolute"]["estimate"]
                  - holdout["risk"]["report"]["absolute"]["estimate"])
    if not isclose(paired["estimate"], difference, abs_tol=1e-12):
        raise ValueError("inconsistent paired contrast")
    return dict(train_n=len(train), holdout=holdout, random=random, shared=len(risk & uplift),
                uplift_minus_risk=paired, production_authorized=False,
                scope="offline_high_risk_call_assignment", split="orange-v1")


def main():
    import retention_data
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bi", type=Path, default=ROOT.parent / "BI")
    parser.add_argument("--nox", type=Path, default=ROOT.parent / "NOX")
    args = parser.parse_args()
    rank = component(args.bi / "services/api/app/retention_rank.py")
    gate = component(args.nox / "tools/operations/retention_gate.py")
    body = run(retention_data.load(), rank.score, gate.evaluate, dataset_verified=True)
    body["dataset"] = retention_data.SHA256
    files = (__file__, retention_data.__file__, rank.__file__, gate.__file__)
    body["versions"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in map(Path, files)}
    receipt = digest(body)
    path = ROOT / "results" / "retention" / (receipt + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(dict(body=body, receipt=receipt), sort_keys=True, indent=2)
    if not path.exists():
        with path.open("x") as output:
            output.write(raw)
    elif path.read_text() != raw:
        raise ValueError("report drift")
    print(path)
    print(json.dumps(body, sort_keys=True))


if __name__ == "__main__":
    main()
