"""Frozen-feature inference parity. Timed scoring never includes feature construction."""
import argparse
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter

from learn_trial import RANK, MODEL, WORK, dataset, digest, learned, pins, read, request, rust, save, suite
from resident_trial import V3, FREEZE, batch_session, snapshot, check_score, VERIFIER, rsi

FOREST = WORK/"LLM-Runner/target/release/examples/forest_session"


def run(out, freeze):
    frozen = read(V3/"learning.json")
    def versions():
        if digest(frozen) != freeze or pins() != frozen["inputs"]:
            raise ValueError("Frozen components changed")
        paths = [FOREST,VERIFIER,Path(batch_session.__file__),Path(snapshot.__file__),
                 Path(__file__),Path(__file__).with_name("resident_trial.py")]
        return {p.name:sha256(p.read_bytes()).hexdigest() for p in paths}

    version = versions()
    reference = read(V3/"evaluation.json")
    if reference["freeze"] != freeze:
        raise ValueError("Unexpected reference")
    pin = reference["financial"]["incumbent"]["pin"]
    with suite._connection(V3/"review.sqlite",readonly=True) as db:
        spec = suite._spec(db,pin)
    out.mkdir(parents=True,exist_ok=False)
    db = out/"suite.sqlite"
    if suite.freeze(db,spec["cases"],spec["baseline"],max_extra=5,trials=2) != pin:
        raise ValueError("Evaluation snapshot drift")
    stream = snapshot.VerifiedStream(db,pin)
    rows = sorted(dataset("test"),key=lambda r:r["id"])
    inputs = [request(row) for row in rows]
    expected = learned(inputs)
    prior = spec["baseline"]
    cases = spec["cases"]
    if [r["id"] for r in rows] != [c["id"] for c in cases]:
        raise ValueError("Case order changed")

    start = perf_counter()
    features = rust([RANK,"--features"],inputs)
    groups = [[(doc["id"],f) for doc,f in zip(docs,matrix,strict=True) if doc["text"].strip()]
              for (_,docs),matrix in zip(inputs,features,strict=True)]
    data = dict(model=read(MODEL),width=30,top=5,groups=groups)
    expected_id = sha256(batch_session.encode(data)).hexdigest()
    prepared = perf_counter()
    samples = {1:[],4:[]}
    parent = None
    with (batch_session.BatchSession([FOREST]) as session,
          batch_session.BatchSession([VERIFIER,"error-target-session"]) as verifier):
        if session.call(data) != dict(snapshot=expected_id,groups=len(rows)):
            raise ValueError("Snapshot mismatch")
        loaded = perf_counter()
        for i in range(7):
            for workers in ((1,4) if i%2 else (4,1)):
                begin = perf_counter()
                result = session.call(dict(snapshot=expected_id,groups=list(range(len(rows))),
                                           workers=workers))
                inferred = perf_counter()
                if result["snapshot"] != expected_id or result["ranks"] != expected:
                    raise ValueError("Model parity failure")
                predictions = [dict(id=r["id"],ranked=ids[:len(r["ranked"])])
                               for r,ids in zip(prior,result["ranks"],strict=True)]
                audit = stream.submit(predictions,parent=parent)
                if parent is not None and parent != audit["receipt"]["review_sha256"]:
                    raise ValueError("Receipt drift")
                parent = audit["receipt"]["review_sha256"]
                check = check_score(verifier,cases,prior,predictions,audit)
                end = perf_counter()
                if i:
                    samples[workers].append(dict(inference=inferred-begin,total=end-begin))
        if check != rsi(cases,prior,predictions):
            raise ValueError("RSI mismatch")
    if version != versions():
        raise ValueError("Runtime drift")
    times = {w:{key:median(t[key] for t in ts) for key in ts[0]} for w,ts in samples.items()}
    report = dict(freeze=freeze,pin=pin,version=version,snapshot=expected_id,production_authorized=False,
                  feature_seconds=prepared-start,setup_seconds=loaded-prepared,verification=check,
                  receipt=audit["receipt"],samples_seconds=samples,median_seconds=times)
    save(out/"result.json",report)
    print("Features:",prepared-start,"load:",loaded-prepared,times)
    print("Rank parity:",len(expected),"fixed/lost:",check["fixed"],check["broken"],audit["receipt"]["status"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("output",type=Path)
    cli.add_argument("--freeze",default=FREEZE)
    opts = cli.parse_args()
    run(opts.output,opts.freeze)
