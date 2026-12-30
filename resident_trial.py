"""Offline throughput study: no production credentials, writes or release authority."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter

from learn_trial import (ROOT, WORK, dataset, digest, learned, numeric, pins, read, request,
                         run_batch, save, scoped_batch, suite)
import batch_session
from perfit_bench import snapshot
from system_trial import rsi

WORKER = WORK / "LLM-KG/target/release/examples/report_session"
VERIFIER = WORK / "PERFITRSI/target/resident/release/rsi"
V3 = ROOT / "results/learning-v3"
FREEZE = "e776819896f5bb7503dcc768c4046e23726965c16997da81887d26d783277139"


def fingerprint():
    files = [WORKER, VERIFIER, Path(__file__), Path(snapshot.__file__), Path(batch_session.__file__)]
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in files}


def check_score(verifier, cases, prior, predictions, result):
    pairs = []
    for case, old, new in zip(cases, prior, predictions, strict=True):
        if case["id"] != old["id"] or case["id"] != new["id"]:
            raise ValueError("Misaligned predictions")
        gold = set(case["required"])
        pairs.append(dict(id=case["id"],reference_correct=gold.issubset(old["ranked"]),
                          candidate_correct=gold.issubset(new["ranked"])))
    checked = verifier.call(dict(schema="perfit-rsi-error-target/v1",design="fixed_benchmark",
                                 target_factor=100,reference="reference",candidate="challenger",cases=pairs))
    stats = result["review"]["evidence"]["overall"]
    if (checked["cases"],checked["fixed"],checked["broken"],checked["candidate_errors"]) != (
            stats["n"],stats["fixed"],stats["lost"],stats["n"]-stats["candidate"]):
        raise ValueError("Independent check failed")
    return checked


def run(out, freeze):
    version = fingerprint()
    frozen = read(V3/"learning.json")
    def verify():
        if digest(frozen) != freeze or pins() != frozen["inputs"] or fingerprint() != version:
            raise ValueError("Frozen inputs changed")
    verify()
    rows = dataset("test")
    inputs = [request(row) for row in rows]
    cases = []
    for r, (_,docs) in zip(rows, inputs, strict=True):
        gold = list(r["qa"]["gold_inds"])
        group = "+".join(sorted({g.split("_")[0] for g in gold}))
        cases.append(dict(id=r["id"],available=[d["id"] for d in docs],initial=[],
                          required=gold,groups=[group]))
    prior = [dict(id=r["id"], ranked=ids) for r,ids in zip(rows,numeric(inputs),strict=True)]
    out.mkdir(parents=True,exist_ok=False)
    db = out/"suite.sqlite"
    pin = suite.freeze(db,cases,prior,max_extra=5,trials=2)
    previous = read(V3/"evaluation.json")
    if previous["freeze"] != freeze or previous["financial"]["incumbent"]["pin"] != pin:
        raise ValueError("Not the original cohort and budget")
    queries = [(i,q) for i,(q,_) in enumerate(inputs)]
    pages = [docs for _,docs in inputs]
    timings = {k:[] for k in ("serial","resident_1","resident_4")}
    setup = {}
    with ExitStack() as stack:
        start = perf_counter()
        verifier = stack.enter_context(batch_session.BatchSession([VERIFIER,"error-target-session"]))
        streams, workers = {}, {}
        for count in (1,4):
            key = f"resident_{count}"
            session = stack.enter_context(batch_session.BatchSession([WORKER,str(count)]))
            workers[key] = batch_session.ReportBatch(session,pages)
            streams[key] = snapshot.VerifiedStream(db,pin)
            setup[key] = perf_counter()-start
            start = perf_counter()
        if workers["resident_1"].snapshot != workers["resident_4"].snapshot:
            raise ValueError("Index snapshot drift")
        receipt = previous["financial"]["incumbent"]["receipts"]["reference"]
        order = list(timings)
        for iteration in range(7):
            for name in order:
                if name == "serial":
                    stats, _, got = run_batch(numeric,inputs,cases,prior,db,pin)
                else:
                    begin = perf_counter()
                    ranks = workers[name].rank(queries)
                    predictions = [dict(id=r["id"], ranked=ids) for r,ids in zip(rows,ranks,strict=True)]
                    retrieved = perf_counter()
                    audit = streams[name].submit(predictions,parent=receipt["review_sha256"] if iteration else None)
                    got = audit["receipt"]
                    judged = perf_counter()
                    checked = check_score(verifier,cases,prior,predictions,audit)
                    end = perf_counter()
                    stats = dict(retrieval=retrieved-begin,judge=judged-retrieved,
                                 rsi=end-judged,total=end-begin)
                    if predictions != prior or audit["audited"] != len(rows):
                        raise ValueError("Cold vs resident prediction mismatch")
                if got != receipt:
                    raise ValueError("Audit mismatch")
                if iteration:
                    timings[name].append(stats)
            order = order[1:] + order[:1]
        if checked != rsi(cases,prior,prior):
            raise ValueError("Session and legacy verifier disagree")

        # Run the frozen 48-tree challenger as a control, never as a release.
        models = {"serial":learned,"shards_4":lambda xs: scoped_batch.rank_parallel(xs,learned)}
        model_times = {k:[] for k in models}
        expected = learned(inputs)
        for i in range(7):
            for name in (list(models) if i%2 else reversed(models)):
                begin = perf_counter()
                actual = models[name](inputs)
                elapsed = perf_counter()-begin
                if expected != actual:
                    raise ValueError("Parallel model output changed")
                if i:
                    model_times[name].append(elapsed)
        # Exercise a nonempty delta using a fixed, label-independent subset.
        mixed = prior.copy()
        for idx in range(0,len(rows),100):
            mixed[idx] = dict(id=rows[idx]["id"],ranked=expected[idx][:len(prior[idx]["ranked"])])
        changes = [b for a,b in zip(prior,mixed,strict=True) if a != b]
        patch = streams["resident_4"].submit(changes,parent=receipt["review_sha256"],delta=True)
        verification = check_score(verifier,cases,prior,mixed,patch)
        if (patch["receipt"] != suite.submit(db,pin,mixed) or verification != rsi(cases,prior,mixed)
                or patch["changed"] != len(changes) or not changes):
            raise ValueError("Delta parity failed")
    verify()
    medians = {k:median(t["total"] for t in v) for k,v in timings.items()}
    gain = medians["serial"]/medians["resident_4"]
    result = dict(version=version,freeze=freeze,pin=pin,snapshot=workers["resident_4"].snapshot,
                  setup_seconds=setup,receipt=receipt,verification=checked,
                  delta=dict(changed=patch["changed"],audited=patch["audited"],
                             receipt=patch["receipt"],verification=verification),
                  samples_seconds=timings,median_seconds=medians,speedup=gain,
                  model_inference_seconds=model_times,model_rankings_sha256=digest(expected),
                  production_authorized=False)
    save(out/"result.json",result)
    print(medians, "speedup:",gain, "setup:",setup)
    print("Tree inference:",{k:median(v) for k,v in model_times.items()})
    print("Delta:",len(changes),"full audit:",patch["audited"],"receipt:",receipt["status"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--freeze",default=FREEZE)
    args = parser.parse_args()
    run(args.output,args.freeze)
