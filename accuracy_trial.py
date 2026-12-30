"""Compare frozen predictive rankings; no deployment and no contact decisions."""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

import accuracy_metrics
from email_trial import ROOT, component, digest
import operations_data
import operations_trial as ops
import retention_data
import retention_trial as retention
import shopper_data


def assess(baseline, candidate, labels, groups, divisor, pairs, gate):
    report = dict(metric="predictive_ranking", divisor=divisor,
                  dataset_verified=True, split_verified=True, production_authorized=False,
                  baseline=accuracy_metrics.metrics(baseline, labels, divisor),
                  candidate=accuracy_metrics.metrics(candidate, labels, divisor),
                  paired=pairs.compare(baseline, candidate, labels, groups, divisor))
    return dict(report=report, gate=gate.evaluate(report))


def triage(name, rank, model, pairs, gate):
    if name == "shoppers":
        train, validation, test = shopper_data.load()
        source = shopper_data.SHA256
        fields = (*shopper_data.FIELDS, "weekend")
        policies = [dict(fields=f, smoothing=k)
                    for f in (fields, fields[::-1]) for k in (5, 50)]
        vx, vy = zip(*validation)
        policy = max(policies, key=lambda p: ops.capacity(
            ops.predict(name, train, list(vx), p, rank), vy)["expected_hits"])
    else:
        train, validation, test = ops.split(name, operations_data.load(name))
        source = operations_data.DIGESTS[name]
        policy = ops.choose(name, train, validation, rank)["challenger"]
    expected = {"bank": (24712, 8238, 8238), "churn": (1905, 615, 630),
                "shoppers": (7056, 549, 4725)}
    if tuple(map(len, (train, validation, test))) != expected[name]:
        raise ValueError("unexpected split")
    features = [x for x, _ in test]
    fields = policy["fields"]
    if any(set(x) != set(fields) for part in (train, validation, test) for x, _ in part):
        raise ValueError("unexpected feature projection")
    if name == "churn":
        early = {digest(x) for x, _ in train + validation}
        if any(digest(x) in early for x in features):
            raise ValueError("customer projection overlap")
        groups = [int(digest(x), 16) for x in features]
    elif name == "bank":
        groups = [i * 20 // len(test) for i in range(len(test))]
    else:
        groups = list(range(len(test)))
    baseline = ops.predict(name, train, features, policy, rank)
    candidate = model.predict([[x[f] for f in fields] for x, _ in train],
                              [y for _, y in train], [[x[f] for f in fields] for x in features])
    result = assess(baseline, candidate, [y for _, y in test], groups, 10, pairs, gate)
    return dict(dataset=source, sizes=list(map(len, (train, validation, test))),
                policy=policy, **result)


def orange_features(train, test_x):
    # Fit categorical vocabularies only on training rows. Intervention at inference
    # is always zero, never the actual holdout assignment.
    vocab = [sorted({x[i] for x, _, _ in train}) for i in range(160, 178)]

    def encode(x, assignment):
        flags = [int(x[i] == level) for i, levels in enumerate(vocab, 160) for level in levels]
        return [*x[:160], *flags, assignment]

    return [encode(x, t) for x, t, _ in train], [encode(x, 0) for x in test_x]


def orange(old, model, pairs, gate):
    train, test = retention.partition(retention_data.load())
    if len(train) != 5948 or len(test) != 5948:
        raise ValueError("unexpected Orange split")
    features = [x for x, _, _ in test]
    baseline = old.score(train, features)["risk"]
    train_x, test_x = orange_features(train, features)
    candidate = model.predict(train_x, [y for _, _, y in train], test_x)
    controls = [i for i, (_, t, _) in enumerate(test) if not t]
    result = assess([baseline[i] for i in controls], [candidate[i] for i in controls],
                    [test[i][2] for i in controls], controls, 5, pairs, gate)

    # Separate randomized analysis: the same two rankings now select from BOTH
    # assignment arms. The paired comparison uses the full randomized holdout.
    first, second = (retention.select(s, features) for s in (baseline, candidate))
    weights = [((i in second) - (i in first)) * (len(test) / len(first))
               for i in range(len(test))]
    residuals = [(x, t, y - pred) for (x, t, y), pred in zip(test, candidate, strict=True)]
    raw = retention.contrast(test, weights)
    adjusted = retention.contrast(residuals, weights)
    contrast = dict(slots=len(first), shared=len(first & second), raw=raw,
                    adjusted=adjusted, gate=gate.contact_check(raw, adjusted))
    return dict(dataset=retention_data.SHA256, sizes=[len(train), len(test)],
                randomized_call_contrast=contrast, **result)


def summary(record):
    report = record["report"]
    delta = {key + "_delta": report["candidate"][key] - report["baseline"][key]
             for key in ("precision", "ap", "brier")}
    return dict(dataset=record["dataset"], receipt=digest(record),
                lower=report["paired"]["lower"], decision=record["gate"]["decision"],
                production_authorized=record["gate"]["production_authorized"], **delta)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for repo in ("BI", "NOX", "PERFITRSI", "LLM-KEE"):
        parser.add_argument("--" + repo.lower(), type=Path, default=ROOT.parent / repo)
    parser.add_argument("--register", action="store_true",
                        help="Record aggregate review-only results via local KEE")
    args = parser.parse_args()
    bi = args.bi / "services/api/app"
    rank = component(bi / "operations_rank.py")
    old = component(bi / "retention_rank.py")
    model = component(bi / "accuracy_rank.py")
    pairs = component(args.perfitrsi / "tools/accuracy_pairs.py")
    gate = component(args.nox / "tools/operations/accuracy_gate.py")
    learn = component(args.llm_kee / "tools/accuracy_lesson.py")
    modules = (rank, old, model, pairs, gate, learn, accuracy_metrics, ops,
               operations_data, shopper_data, retention_data, retention)
    paths = [Path(__file__), ROOT / "email_trial.py", *(Path(m.__file__) for m in modules)]
    versions = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    versions.update({k: version(k) for k in ("scikit-learn", "numpy", "scipy", "threadpoolctl")})
    if args.register:
        from heuristics import register, KEE
        if KEE.resolve() != (args.llm_kee / "target/debug/kee-heuristics").resolve():
            raise ValueError("registration requires the default sibling KEE")
        for p in (KEE, ROOT / "heuristics.py"):
            versions[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    reports = {}
    for name in ("shoppers", "bank", "churn", "orange"):
        record = (orange(old, model, pairs, gate) if name == "orange"
                  else triage(name, rank, model, pairs, gate))
        reports[name] = record
        print(name, json.dumps(record, sort_keys=True), flush=True)
    records = [summary(r) for r in reports.values()]
    lesson = learn.propose(records)
    body = dict(reports=reports, lesson=lesson, versions=versions, production_authorized=False)
    if args.register:
        body["registry"] = register("ranking_accuracy", dict(mode="shadow", lesson=lesson,
                                    scope="prediction_only", contact_authorized=False),
                                    dict(datasets=len(records), replication_requests=sum(
                                        r["decision"] == "replicate" for r in records)),
                                    [versions, records])
    receipt = digest(body)
    path = ROOT / "results" / "accuracy" / (receipt + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(dict(receipt=receipt, body=body), sort_keys=True, indent=2, allow_nan=False)
    if path.exists():
        if path.read_text() != raw:
            raise ValueError("receipt drift")
    else:
        with path.open("x") as stream:
            stream.write(raw)
    print(path)


if __name__ == "__main__":
    main()
