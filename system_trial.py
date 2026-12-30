"""Post-hoc retrieval + independent submission + audit + RSI replay on FinQA."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from rank_trial import (ROOT, RANK, PREVIOUS, bm25, components, dataset, request,
                        rust, save, REPEATS)
from perfit_bench import suite
from perfit_bench.efficiency import compare
from perfit_bench.protocol import digest

RSI = ROOT.parent / "PERFITRSI/target/release/rsi"


def protect(prior, learned):
    """Keep every original prose ID, then fill remaining slots without duplicates."""
    prose = [key for key in prior if key.startswith("text_")]
    return list(dict.fromkeys(prose + learned + prior))[:len(prior)]


def rsi(cases, old, new):
    pairs = []
    for case, a, b in zip(cases, old, new, strict=True):
        if case["id"] != a["id"] or case["id"] != b["id"]:
            raise ValueError("Unpaired predictions")
        required = set(case["required"])
        pairs.append(dict(id=case["id"], reference_correct=required.issubset(a["ranked"]),
                          candidate_correct=required.issubset(b["ranked"])))
    message = dict(schema="perfit-rsi-error-target/v1", design="fixed_benchmark",
                   target_factor=100, reference="reference", candidate="challenger", cases=pairs)
    return json.loads(subprocess.run([RSI,"error-target","-"], input=json.dumps(message),
                                     check=True, stdout=subprocess.PIPE, text=True).stdout)


def run_batch(method, inputs, cases, prior, db, pin):
    start = perf_counter()
    ranks = method(inputs)
    output = [dict(id=p["id"], ranked=ids[:len(p["ranked"])])
              for p, ids in zip(prior, ranks, strict=True)]
    retrieved = perf_counter()
    receipt = suite.submit(db, pin, output)
    audited = suite.audit(db, pin, receipt["trial"])
    scored = perf_counter()
    crosscheck = rsi(cases, prior, output)
    end = perf_counter()
    report = audited["review"]["evidence"]
    stats = report["overall"]
    if (receipt != audited["receipt"] or crosscheck["fixed"] != stats["fixed"]
            or crosscheck["broken"] != stats["lost"]
            or crosscheck["candidate_errors"] != stats["n"] - stats["candidate"]):
        raise ValueError("Independent replay mismatch")
    return dict(retrieval=retrieved-start, judge=scored-retrieved, rsi=end-scored,
                total=end-start), report, receipt


def trial(methods, reference, inputs, cases, db):
    # The baseline is supplied by the evaluator, never by the submitting method.
    prior = [dict(id=c["id"], ranked=ids)
             for c, ids in zip(cases, methods[reference](inputs), strict=True)]
    names = [reference,"learned","protected"]
    pin = suite.freeze(db, cases, prior, max_extra=5, trials=len(names))
    expected = {}
    timings = {k: [] for k in names}
    reports = {}
    for iteration in range(REPEATS + 1):
        for name in names:
            times, report, receipt = run_batch(methods[name], inputs, cases, prior, db, pin)
            if receipt != expected.setdefault(name, receipt):
                raise ValueError("Changed output")
            if iteration:
                timings[name].append(times)
            reports[name] = report
        names = names[1:] + names[:1]
    def totals(name):
        return [s["total"] for s in timings[name]]
    summary = {}
    for name in ("learned","protected"):
        report = reports[name]
        summary[name] = dict(overall=report["overall"], groups=report["groups"],
                             efficiency=compare(report, totals(reference), totals(name)))
        print(reference, name, summary[name]["overall"], summary[name]["efficiency"], flush=True)
    return dict(comparisons=summary, receipts=expected, timings=timings,
                medians={k:{metric:median(t[metric] for t in ts) for metric in ts[0]}
                         for k, ts in timings.items()})


def run(out, pin):
    freeze = json.loads((out/"freeze.json").read_text())
    model = out/"model.json"
    def snapshot():
        return dict(components=components(), model=digest(json.loads(model.read_text())),
                    files={f.name:sha256(f.read_bytes()).hexdigest() for f in
                           (Path(__file__), RSI, Path(suite.__file__))})
    initial = snapshot()
    if (digest(freeze) != pin or initial["components"] != freeze["components"]
            or initial["model"] != freeze["model"]):
        raise ValueError("Rank trial drift")
    rows = dataset("test")
    inputs = [request(r) for r in rows]
    cases = []
    for r, (_, docs) in zip(rows, inputs, strict=True):
        gold = list(r["qa"]["gold_inds"])
        group = "+".join(sorted({k.split("_")[0] for k in gold}))
        cases.append(dict(id=r["id"], available=[d["id"] for d in docs],
                          initial=[], required=gold, groups=[group]))

    def numeric(x):
        return [p["numeric"] for p in rust([PREVIOUS], x)]

    def learned(x):
        return rust([RANK, model], x)

    def protected(x):
        return [protect(a,b) for a,b in zip(numeric(x), learned(x), strict=True)]

    methods = dict(numeric=numeric, learned=learned, protected=protected, bm25=bm25)
    results = {}
    with TemporaryDirectory() as tmp:
        for ref in ("numeric", "bm25"):
            results[ref] = trial(methods, ref, inputs, cases, Path(tmp)/f"{ref}.sqlite")
    if snapshot() != initial:
        raise ValueError("Component drift")
    save(out/"system.json", dict(results=results, components=initial, freeze=pin,
                                 analysis="post_hoc", production_authorized=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("pin")
    args = parser.parse_args()
    run(args.output, args.pin)
