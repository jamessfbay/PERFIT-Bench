"""Fixed-capacity, offline business triage. The holdout cannot choose a policy."""
import argparse
from collections import defaultdict
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

import operations_data

ROOT = Path(__file__).resolve().parent

@lru_cache(maxsize=1)
def default_ranker():
    from email_trial import component
    return component(ROOT.parent / "BI/services/api/app/operations_rank.py")


FIELDS = {
    "bank": [
        ("success", "failure", "previous", "pdays"),
        ("previous", "pdays", "success", "failure"),
    ],
    "churn": [
        ("complaints", "calls", "sms", "tenure", "failures", "distinct", "seconds"),
        ("seconds", "distinct", "failures", "sms", "tenure", "complaints", "calls"),
    ],
}


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def split(name, rows):
    # The bank file is chronological. Telecom has no dates or stable user ID.
    if name == "bank":
        a, b = len(rows) * 3 // 5, len(rows) * 4 // 5
        return rows[:a], rows[a:b], rows[b:]
    if name != "churn":
        raise ValueError("unknown domain")
    groups = ([], [], [])
    for features, label in rows:
        bucket = int(digest(["operations-v1", features]), 16) % 10
        groups[0 if bucket < 6 else 1 if bucket < 8 else 2].append((features, label))
    return groups


def capacity(scores, labels):
    """Exact expectation under uniform tie-breaking, independent of row order."""
    if len(scores) != len(labels) or len(scores) < 10:
        raise ValueError("invalid ranking size")
    slots = len(scores) // 10
    bins = defaultdict(lambda: [0, 0])
    for score, label in zip(scores, labels, strict=True):
        if not math.isfinite(score) or type(label) is not int or label not in (0, 1):
            raise ValueError("invalid prediction or target")
        bins[score][0] += 1
        bins[score][1] += label
    left, hits = slots, 0.
    for key in sorted(bins, reverse=True):
        size, count = bins[key]
        take = min(size, left)
        hits += take * count / size
        left -= take
        if not left:
            break
    return dict(rows=len(labels), positives=sum(labels), slots=slots, expected_hits=hits,
                precision=hits / slots, recall=hits / sum(labels) if sum(labels) else None,
                cutoff_group=size, cutoff_slots=take)


def predict(name, train, features, policy, ranker=None):
    if policy == "incumbent":
        if name == "bank":
            return [x["success"] for x in features]
        return [x["complaints"] for x in features]
    return (ranker or default_ranker()).fit_predict(
        train, features, fields=policy["fields"], smoothing=policy["smoothing"])


def choose(name, train, validation, ranker=None):
    features, labels = zip(*validation, strict=True)
    policies = [dict(fields=fields, smoothing=k) for fields in FIELDS[name] for k in (5, 50)]
    trials = []
    for policy in ["incumbent", *policies]:
        scores = predict(name, train, list(features), policy, ranker)
        result = capacity(scores, labels)
        trials.append(dict(policy=policy, hits=result["expected_hits"]))
    # On ties keep the simpler incumbent. Freeze before opening the holdout.
    best = max(trials[1:], key=lambda x: x["hits"])
    return dict(challenger=best["policy"], validation=trials,
                selected="challenger" if best["hits"] > trials[0]["hits"] else "incumbent")


def sensitivity(name, features, labels, incumbent, selected):
    """Delete one of ten blocks at a time without refitting or choosing again."""
    if name == "bank":
        groups = [10 * i // len(labels) for i in range(len(labels))]
    else:
        groups = [int(digest(["stress-v1", row]), 16) % 10 for row in features]
    deltas = []
    for group in sorted(set(groups)):
        keep = [i for i, g in enumerate(groups) if g != group]
        actual = [labels[i] for i in keep]
        a, b = (capacity([scores[i] for i in keep], actual) for scores in (incumbent, selected))
        deltas.append(b["precision"] - a["precision"])
    return dict(precision_deltas=deltas, positive_blocks=sum(d > 0 for d in deltas),
                stable_gain=len(deltas) == 10 and min(deltas) > 0)


def evaluate(name, rows):
    train, validation, test = split(name, rows)
    frozen = choose(name, train, validation)
    features, labels = zip(*test, strict=True)
    # Keep the training sample fixed: no refit on late or immature feedback.
    comparisons = {"random": capacity([0] * len(labels), labels)}
    rankings = {}
    for arm, policy in [("incumbent", "incumbent"), ("challenger", frozen["challenger"])]:
        scores = predict(name, train, list(features), policy)
        rankings[arm] = scores
        comparisons[arm] = capacity(scores, labels)
    selected = comparisons[frozen["selected"]]
    diff = selected["expected_hits"] - comparisons["incumbent"]["expected_hits"]
    stress = sensitivity(name, features, labels, rankings["incumbent"], rankings[frozen["selected"]])
    return dict(dataset=operations_data.DIGESTS[name], sizes=list(map(len, (train, validation, test))),
                policy=frozen, holdout=comparisons, selected_delta=diff,
                stress=stress, next_step="replicate" if diff > 0 and stress["stable_gain"] else "hold",
                production_authorized=False, causal_effect_measured=False)


def register_report(name, report, versions):
    from heuristics import register
    chosen = report["policy"]["selected"]
    metrics = report["holdout"][chosen]
    return register("ops_" + name, dict(mode="shadow", rule=report["policy"], next_step=report["next_step"]),
                    dict(slots=metrics["slots"], expected_hits=metrics["expected_hits"],
                         delta=report["selected_delta"], positive_blocks=report["stress"]["positive_blocks"]),
                    [versions, report])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--register", action="store_true", help="Record aggregate shadow results in local KEE")
    args = parser.parse_args()
    versions = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in
                map(Path, (__file__, default_ranker().__file__, operations_data.__file__))}
    reports = {name: evaluate(name, operations_data.load(name)) for name in FIELDS}
    body = dict(versions=versions, reports=reports, production_authorized=False)
    if args.register:
        body["records"] = {k: register_report(k, v, versions) for k, v in reports.items()}
    receipt = digest(body)
    out = ROOT / "results" / "operations" / (receipt + ".json")
    out.parent.mkdir(exist_ok=True, parents=True)
    raw = json.dumps(dict(body=body, receipt=receipt), sort_keys=True, indent=2)
    if out.exists():
        if out.read_text() != raw:
            raise ValueError("report drift")
    else:
        with out.open("x") as f:
            f.write(raw)
    print(out)
    for name, report in reports.items():
        print(name, report["sizes"], report["policy"]["selected"], report["next_step"],
              report["stress"]["positive_blocks"], "positive leave-one-out blocks")
        for arm, metrics in report["holdout"].items():
            print(arm, metrics["slots"], round(metrics["expected_hits"], 2),
                  round(metrics["precision"], 4))


if __name__ == "__main__":
    main()
