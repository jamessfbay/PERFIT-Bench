"""Local transfer, capacity protection and outcome-driven shadow updates."""
import argparse
from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
import io
from itertools import groupby
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import adaptive_policy as policy
import bike_data
import decision_round
import hotel_data
import hotel_drift
import hotel_trial
from email_trial import ROOT, component, digest

RETAIL = "f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b"
EARLY = "572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb"
OUTPUT = ROOT / "results/adaptive"


def engines(args):
    bi = args.bi / "services/api/app"
    rsi = ROOT.parent / "PERFITRSI/tools"
    cto = args.cto / "tools"
    return SimpleNamespace(
        guard=component(bi / "capacity_guard.py"), router=component(bi / "decision_router.py"),
        rank=component(bi / "operations_rank.py"), model=component(bi / "accuracy_rank.py"),
        audit=component(cto / "allocation_audit.py"), metric=component(cto / "route_audit.py"),
        kee=component(ROOT.parent / "LLM-KEE/tools/adaptive_lesson.py"),
        rsi=component(rsi / "walkforward_audit.py"), pairs=component(rsi / "accuracy_pairs.py"),
    )


def bike_panel(e, train, rows):
    # Domains are calendar constants, including months absent in training.
    widths = dict(hour=24, workingday=2, weekday=7, month=12)

    def encode(row):
        features = row[0]
        indices = {k: int(features[k]) - int(k == "month") for k in widths}
        return ({k: 1 << i for k, i in indices.items()},
                [int(indices[k] == i) for k, width in widths.items() for i in range(width)])

    hx, tx = zip(*(encode(r) for r in train))
    probe, dense = zip(*(encode(r) for r in rows))
    labels = [r[1] for r in train]
    baseline = e.rank.fit_predict(list(zip(hx, labels)), list(probe),
                                  fields=tuple(widths), smoothing=50)
    candidate = e.model.predict(list(tx), labels, list(dense))
    return dict(baseline=baseline, candidate=candidate, divisor=10,
                labels=[r[1] for r in rows],
                groups=[date.fromisoformat(r[2]).toordinal() for r in rows])


def bike_periods(e, data):
    rows = data["validation"] + data["test"]
    predictions = bike_panel(e, data["train"], rows)
    for month, ids in groupby(range(len(rows)), key=lambda i: rows[i][2][:7]):
        ids = list(ids)
        yield month, dict(
            baseline=[predictions["baseline"][i] for i in ids],
            candidate=[predictions["candidate"][i] for i in ids],
            groups=["working" if rows[i][0]["workingday"] == "1" else "nonworking" for i in ids],
            outcomes=[rows[i][1] for i in ids], slots=len(ids) // 10,
        )


def load_orders(orders, path, source, filename, start, end):
    from python_calamine import CalamineWorkbook

    raw = path.read_bytes()
    if sha256(raw).hexdigest() != source:
        raise ValueError("retail: hash mismatch")
    with ZipFile(io.BytesIO(raw)) as z:
        book = CalamineWorkbook.from_filelike(io.BytesIO(z.read(filename)))
    stream = book.get_sheet_by_index(0, load_merged_cells=False).iter_rows()
    next(stream)
    for invoice, _, _, qty, stamp, price, buyer, market in stream:
        if (buyer and qty > 0 and price > 0 and not str(invoice).startswith("C")
                and start <= stamp.date() < end):
            orders[buyer][(source, invoice)] = (stamp, market)


def retail_periods():
    """Use earlier orders only before December to avoid counting the overlap twice."""
    orders = defaultdict(dict)
    load_orders(orders, ROOT / "data/retail-ii.zip", EARLY, "online_retail_II.xlsx",
                date(2010, 10, 1), date(2010, 12, 1))
    load_orders(orders, ROOT / "data/retail.zip", RETAIL, "Online Retail.xlsx",
                date(2010, 12, 1), date(2011, 12, 1))
    for month in range(1, 12):
        cutoff, end = date(2011, month, 1), date(2011, month+1, 1)
        begin = cutoff - timedelta(days=90)
        baseline, candidate, groups, labels = [], [], [], []
        for invoices in orders.values():
            recent = [entry for entry in invoices.values() if begin <= entry[0].date() < cutoff]
            if not recent:
                continue
            stamp, market = max(recent)
            recency = (90 - (cutoff - stamp.date()).days) / 90
            baseline.append(recency)
            # Strictly increasing in (frequency, recency), bounded without future data.
            candidate.append(1 - 1 / (len(recent) + recency))
            groups.append("UK" if market == "United Kingdom" else "other")
            labels.append(int(any(cutoff <= when.date() < end for when, _ in invoices.values())))
        yield cutoff.isoformat()[:7], dict(baseline=baseline, candidate=candidate, groups=groups,
                                        slots=100, outcomes=labels)


def hotel_check(e):
    data = hotel_data.load(ROOT / "data/hotels.csv", hotel_trial.SOURCE)
    p = hotel_trial.panel(data["train"], data["test"], e.rank, e.model)
    return policy.evaluate_queue(e, p["baseline"], p["candidate"],
                                 [x["hotel"] for x, _, _ in data["test"]],
                                 len(data["test"]) // 10, p["labels"])


def freeze(e, data):
    panel = bike_panel(e, data["train"], data["validation"])
    validation = decision_round.score(panel, e.metric, e.pairs)
    sources = [Path(__file__), *(Path(m.__file__) for m in (
        bike_data, hotel_data, hotel_trial, hotel_drift, decision_round,
        decision_round.accuracy_metrics, policy, *vars(e).values()))]
    return dict(bike=bike_data.SHA256, retail=RETAIL, prehistory=EARLY, hotels=hotel_trial.SOURCE,
                validation=validation, choice=e.router.select(validation),
                floor=policy.FLOOR, production_authorized=False,
                versions={p.name: sha256(p.read_bytes()).hexdigest() for p in sources})


def run(args):
    e = engines(args)
    data = bike_data.load()
    plan = freeze(e, data)
    if not args.lock:
        print("Validation only:", hotel_trial.save(OUTPUT, plan), plan["choice"])
        return
    if digest(plan) != args.lock or json.loads((OUTPUT / (args.lock + ".json")).read_bytes()) != {
            "receipt": args.lock, "body": plan}:
        raise ValueError("unverified adaptive freeze")
    studies = {}
    for name, source, periods, static in (
            ("bike", bike_data.SHA256, bike_periods(e, data), plan["choice"]["selected"]),
            ("retail", digest([EARLY, RETAIL]), retail_periods(), "candidate")):
        batches = list(periods)
        cold = policy.walk(e, source, batches[3:], static)
        warm = policy.walk(e, source, batches, static, warmup=3)
        if [r["score"] for r in warm["events"][3:]] != [r["score"] for r in cold["events"]]:
            raise ValueError("inconsistent cold/warm cohorts")
        studies[name] = dict(**warm, cold=cold)
    body = dict(lock=args.lock, studies=studies, hotels=hotel_check(e), production_authorized=False)
    print("Study:", hotel_trial.save(OUTPUT, body))
    for name, study in studies.items():
        print(name, study["summary"], study["next"])
        print([(r["period"], r["selected"], round(r["guarded_hits"] - r["baseline_hits"], 2))
               for r in study["rows"][study["warmup"]:]])
    print(body["hotels"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bi", type=Path, default=ROOT.parent / "BI")
    parser.add_argument("--cto", type=Path, default=ROOT.parent / "CTOLoopRust")
    parser.add_argument("--lock")
    run(parser.parse_args())
