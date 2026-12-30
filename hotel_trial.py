"""Time-separated hotel transfer check. Freeze a route before testing it."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

import decision_round
from email_trial import ROOT, component, digest
import hotel_data

SOURCE = "7c2ae42a7353905ea136e5c2287f17c92c5435826598bfbb8491c6f0c7b1fc06"
FIELDS = ("hotel", "lead_band", "stay_band", "weekday", "arrival_month")
CAPACITY = 10


def panel(train, rows, rank, model):
    if not train or not rows or max(x[2] for x in train) >= min(x[2] for x in rows):
        raise ValueError("overlapping or empty time windows")
    categories = {k: sorted({x[k] for x, _, _ in train}) for k in FIELDS}

    def encode(x):
        # Keep categories distinct through the existing bit_length bucketizer.
        hierarchy, dense = {}, []
        for field, values in categories.items():
            index = values.index(x[field]) + 1 if x[field] in values else 0
            hierarchy[field] = 1 << index
            dense.extend(int(index == i) for i in range(len(values) + 1))
        return hierarchy, dense

    hx, mx = zip(*(encode(x) for x, _, _ in train))
    tx, ux = zip(*(encode(x) for x, _, _ in rows))
    labels = [row[1] for row in train]
    baseline = rank.fit_predict(list(zip(hx, labels)), list(tx), fields=FIELDS, smoothing=50)
    candidate = model.predict(list(mx), labels, list(ux))
    return dict(baseline=baseline, candidate=candidate, divisor=CAPACITY,
                labels=[x[1] for x in rows],
                groups=[date.fromisoformat(x[2]).toordinal() for x in rows])


def save(directory, body):
    pin = digest(body)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (pin + ".json")
    raw = json.dumps(dict(receipt=pin, body=body), allow_nan=False, indent=2, sort_keys=True)
    if path.exists():
        if path.read_text() != raw:
            raise ValueError("receipt drift")
    else:
        with path.open("x") as out:
            out.write(raw)
    return pin


def run(args):
    base = args.bi / "services/api/app"
    rank, model, router = [component(base / (name + ".py"))
                           for name in ("operations_rank", "accuracy_rank", "decision_router")]
    rsi = ROOT.parent / "PERFITRSI/tools"
    pairs, regret = [component(rsi / (name + ".py")) for name in ("accuracy_pairs", "route_regret")]
    audit = component(args.cto / "tools/route_audit.py")
    lessons = component(ROOT.parent / "LLM-KEE/tools/route_lesson.py")
    gate = component(args.nox / "tools/operations/decision_review.py")
    modules = (rank, model, router, pairs, regret, audit, lessons, gate, hotel_data,
               decision_round, decision_round.accuracy_metrics)
    paths = [Path(__file__), args.nox / "tools/operations/accuracy_gate.py",
             *(Path(m.__file__) for m in modules)]
    versions = {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}
    data = hotel_data.load(ROOT / "data/hotels.csv", SOURCE)
    train = data["train"]
    validation = decision_round.score(panel(train, data["validation"], rank, model), audit, pairs)
    choice = router.select(validation)
    frozen = dict(dataset=SOURCE, case="hotels", train_size=len(train), validation=validation,
                  versions=versions, choice=choice, production_authorized=False)
    directory = ROOT / "results/hotels"
    if not args.lock:
        print("Freeze:", save(directory, frozen), choice, validation["paired"])
        return
    # Reject drift before test predictions or metrics are produced.
    if args.lock != digest(frozen):
        raise ValueError("source, code or validation choice changed")
    previous = json.loads((directory / (args.lock + ".json")).read_bytes())
    if previous != dict(receipt=args.lock, body=frozen):
        raise ValueError("invalid freeze receipt")
    test = decision_round.score(panel(train, data["test"], rank, model), audit, pairs)
    report = dict(**test, divisor=CAPACITY, metric="predictive_ranking", dataset_verified=True,
                  split_verified=True, production_authorized=False)
    decision = gate.review("accuracy", report)
    totals, learning = decision_round.summarize([dict(**frozen, test=test)], regret, lessons)
    body = dict(lock=args.lock, choice=choice, totals=totals, learning=learning,
                reports={"hotels": dict(dataset=SOURCE, report=report, gate=decision)},
                production_authorized=False)
    print("Test:", save(directory, body))
    print(json.dumps(body, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name, repo in (("bi", "BI"), ("cto", "CTOLoopRust"), ("nox", "NOX")):
        parser.add_argument("--" + name, type=Path, default=ROOT.parent / repo)
    parser.add_argument("--lock", help="Digest printed by the validation-only invocation")
    run(parser.parse_args())
