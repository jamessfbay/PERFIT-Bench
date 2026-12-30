"""Freeze validation-only choices before comparing ranking policies on the same rows."""
import argparse
import hashlib
import json
from pathlib import Path

import accuracy_metrics
import route_panels
from email_trial import ROOT, component, digest


def score(panel, audit, pairs):
    report = {}
    for arm in ("baseline", "candidate"):
        args = panel[arm], panel["labels"], panel["divisor"]
        report[arm] = accuracy_metrics.metrics(*args)
        if audit.verify(*args, report[arm]) is not True:
            raise ValueError("ranking audit disagreement")
    report["paired"] = pairs.compare(**panel)
    return report


def compare(name, data, audit, pairs, router):
    validation = score(data["validation"], audit, pairs)
    before = digest(validation)
    choice = router.select(validation)
    if before != digest(validation) or choice["selected"] not in ("baseline", "candidate"):
        raise ValueError("invalid routing decision")
    frozen = dict(case=name, dataset=data["dataset"], validation=validation, choice=choice)
    lock = digest(frozen)
    test = score(data["test"], audit, pairs)
    return dict(**frozen, lock=lock, test=test)


def summarize(results, regret, learning):
    counts, errors = [], []
    for result in results:
        case = result["case"]
        selected = result["choice"]["selected"]
        test = result["test"]
        b, c = test["baseline"], test["candidate"]
        counts.append(dict(case=case, dataset=result["dataset"], selected=selected,
                           slots=b["slots"], baseline_hits=b["hits"], candidate_hits=c["hits"]))
        errors.append(dict(case=case, selected=selected, receipt=digest(result),
                           validation_delta=result["validation"]["paired"]["delta"],
                           test_delta=test["paired"]["delta"], lower=test["paired"]["lower"],
                           brier_delta=c["brier"] - b["brier"], ap_delta=c["ap"] - b["ap"]))
    return regret.summarize(counts), learning.propose(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bi", type=Path, default=ROOT.parent / "BI")
    parser.add_argument("--cto", type=Path, default=ROOT.parent / "CTOLoopRust")
    args = parser.parse_args()
    bi = args.bi / "services/api/app"
    rsi = ROOT.parent / "PERFITRSI/tools"
    rank, old, model, router = [component(bi / (name + ".py")) for name in
                                ("operations_rank", "retention_rank", "accuracy_rank", "decision_router")]
    pairs = component(rsi / "accuracy_pairs.py")
    regret = component(rsi / "route_regret.py")
    learning = component(ROOT.parent / "LLM-KEE/tools/route_lesson.py")
    audit = component(args.cto / "tools/route_audit.py")
    modules = (rank, old, model, router, pairs, regret, learning, audit, route_panels,
               accuracy_metrics, route_panels.trial)
    paths = [Path(__file__), *(Path(m.__file__) for m in modules)]
    versions = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    results = []
    for name in ("shoppers", "bank", "churn", "orange"):
        data = route_panels.build(name, rank, old, model)
        record = compare(name, data, audit, pairs, router)
        results.append(record)
        print(name, record["choice"], record["validation"]["paired"], flush=True)
        del data
    totals, lessons = summarize(results, regret, learning)
    body = dict(results=results, totals=totals, lessons=lessons, versions=versions,
                production_authorized=False)
    pin = digest(body)
    path = ROOT / "results/routing" / (pin + ".json")
    path.parent.mkdir(exist_ok=True, parents=True)
    raw = json.dumps(dict(body=body, receipt=pin), sort_keys=True, indent=2, allow_nan=False)
    if not path.exists():
        with path.open("x") as stream:
            stream.write(raw)
    elif path.read_text() != raw:
        raise ValueError("receipt drift")
    print(totals, path)


if __name__ == "__main__":
    main()
