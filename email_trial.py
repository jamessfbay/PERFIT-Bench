"""Local evaluation of equal-capacity email policies on randomized assignment."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from math import isfinite, sqrt
from pathlib import Path
from statistics import fmean, stdev

import hillstrom_data

ROOT = Path(__file__).resolve().parent
ARMS = ("men", "women")
MODES = ("response", "uplift")


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def component(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def partition(rows):
    """Identical observable profiles stay together; no labels or assignments."""
    groups = ([], [], [])
    for i, row in enumerate(rows):
        key = digest(["hillstrom-split-v1", row[0]])
        b = int(key, 16) % 10
        groups[0 if b < 6 else 1 if b < 8 else 2].append((i, row))
    keys = [{digest(row[0]) for _, row in part} for part in groups]
    if not all(keys) or sum(map(len, keys)) != len(set.union(*keys)):
        raise ValueError("invalid split")
    return groups


def select(score, train, group, mode, smoothing):
    predictions = score(train, [r[0] for _, r in group], mode=mode, smoothing=smoothing)
    if (len(predictions) != len(group) or len(group) < 10
            or any(not isfinite(s) or a not in ARMS for s, a in predictions)):
        raise ValueError("wrong number of predictions")
    # Same deterministic tie-break for every policy, no outcome inspection.
    ranking = sorted(range(len(group)), key=lambda i: (-predictions[i][0],
                     digest(["email-tie-v1", group[i][0]])))
    picks = {i: predictions[i][1] for i in ranking[:len(group)//10]}
    return picks


def contrast(row, action, metric):
    # ITT: the documented assignment probability is 1/3 in every arm.
    _, assigned, spend, conversion = row
    y = spend if metric == "spend" else conversion
    return 3 * y * ((assigned == action) - (assigned == "none"))


def interval(values):
    estimate = fmean(values)
    radius = 1.96 * stdev(values) / sqrt(len(values))
    return dict(estimate=estimate, lower=estimate-radius, upper=estimate+radius)


def measure(group, picks, random_arm, metric="spend"):
    """Per allocated slot. Compare policies on the same randomized individuals."""
    n, k = len(group), len(picks)
    if k != n // 10 or not k or not set(picks) <= set(range(n)):
        raise ValueError("wrong capacity")
    targeted, random = [], []
    support = dict(treated=0, control=0)
    for i, (_, row) in enumerate(group):
        random.append(contrast(row, random_arm, metric))
        if i in picks:
            support["treated"] += int(row[1] == picks[i])
            support["control"] += int(row[1] == "none")
            targeted.append(contrast(row, picks[i], metric) * n / k)
        else:
            targeted.append(0.)
    return dict(n=n, slots=k, support=support, absolute=interval(targeted),
                random=interval(random), advantage=interval([a-b for a, b in zip(targeted, random, strict=True)]))


def summary(rows):
    """Aggregate the original trial for context, never as training features."""
    by_arm = {}
    for arm in ("none", *ARMS):
        amounts = [r[2] for r in rows if r[1] == arm]
        by_arm[arm] = dict(n=len(amounts), spend=fmean(amounts),
                           conversion=fmean(r[3] for r in rows if r[1] == arm))
    return by_arm


def evaluate(score, gate):
    rows = hillstrom_data.load()
    training, validation, holdout = partition(rows)
    train = [r for _, r in training]
    random_arm = max(ARMS, key=lambda arm: fmean(r[2] for r in train if r[1] == arm))
    chosen, candidates = {}, {}
    for mode in MODES:
        candidates[mode] = {}
        for strength in (20, 200, 2000):
            picks = select(score, train, validation, mode, strength)
            value = fmean(contrast(validation[i][1], a, "spend") for i, a in picks.items())
            candidates[mode][str(strength)] = value
        chosen[mode] = int(max(candidates[mode], key=candidates[mode].get))
    # Both policies and the random benchmark are frozen before holdout scoring.
    orders = {m: select(score, train, holdout, m, chosen[m]) for m in MODES}
    counts = dict(Counter(r[1] for _, r in holdout))
    reports = {}
    for mode, order in orders.items():
        result = measure(holdout, order, random_arm)
        result.update(counts=counts, dataset_verified=True, split_disjoint=True,
                      production_authorized=False)
        reports[mode] = dict(spend=result, gate=gate(result), allocation=dict(Counter(order.values())),
                             conversion=measure(holdout, order, random_arm, "conversion"))
    return dict(split_sizes=list(map(len, (training, validation, holdout))), original=summary(rows),
                random_arm=random_arm, validation=candidates, chosen=chosen,
                policies=reports, production_authorized=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bi", type=Path, default=ROOT.parent / "BI")
    parser.add_argument("--nox", type=Path, default=ROOT.parent / "NOX")
    parser.add_argument("--register", action="store_true", help="Local KEE shadow evaluation only")
    args = parser.parse_args()
    rank = component(args.bi / "services/api/app/email_uplift.py")
    gate = component(args.nox / "tools/operations/email_gate.py")
    body = evaluate(rank.score, gate.evaluate)
    body["dataset"] = hillstrom_data.SHA256
    body["versions"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                        map(Path, (__file__, hillstrom_data.__file__, rank.__file__, gate.__file__))}
    if args.register:
        from heuristics import register
        entries = {}
        for mode, candidate in body["policies"].items():
            spend = candidate["spend"]
            strategy = dict(mode=mode, smoothing=body["chosen"][mode],
                            capacity="10_percent", gate=candidate["gate"], shadow=True)
            metrics = dict(slots=spend["slots"], spend=spend["absolute"]["estimate"],
                           advantage=spend["advantage"]["estimate"])
            entries[mode] = register("email_rct", strategy, metrics, body)
        body["records"] = entries
    receipt = digest(body)
    path = ROOT / "results" / "email" / (receipt + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(dict(body=body, receipt=receipt), sort_keys=True, indent=2)
    if not path.exists():
        with path.open("x") as f:
            f.write(raw)
    elif path.read_text() != raw:
        raise ValueError("report drift")
    print(path)
    print(body["split_sizes"], body["chosen"], body["random_arm"])
    for name, result in body["policies"].items():
        print(name, result["gate"], result["spend"])


if __name__ == "__main__":
    main()
