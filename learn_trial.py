"""Two-domain, read-only heuristic learning and verifier-backed replay."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from rank_trial import (RANK, PREVIOUS, ROOT, bm25, components, dataset, digest, request,
                        rust, save, suite)
from system_trial import RSI, protect, run_batch
from perfit_bench.efficiency import compare

WORK = ROOT.parent
sys.path.insert(0, str(WORK/"PERFITRSI/src"))
sys.path.insert(0, str(WORK/"LLM-Runner/bench"))
from perfit_rsi import learning
import scoped_batch

NOX = WORK/"NOX"
KEE = WORK/"LLM-KEE/target/debug/kee-heuristics"
V4 = ROOT/"results/rank-v4"
MODEL = V4/"model.json"
MONTHS = ROOT/"results/heuristics-v2/phase7.json"
ACTIONS = ["numeric", "learned", "protected"]
RETAIL = ["recency", "frequency", "frequency_recency"]


def read(path):
    return json.loads(path.read_bytes())


def pins():
    lock = read(V4/"freeze.json")
    if components() != lock["components"] or digest(read(MODEL)) != lock["model"]:
        raise ValueError("V4 model or components changed")
    paths = [Path(__file__), Path(learning.__file__), Path(scoped_batch.__file__),
             NOX/"tools/shadow-policy.ts", KEE, RSI, MONTHS, ROOT/"system_trial.py",
             ROOT/"perfit_bench/suite.py"]
    return dict(v4=digest(lock), files={p.name:sha256(p.read_bytes()).hexdigest() for p in paths})


def call(cmd, data, cwd):
    result = subprocess.run(cmd, cwd=cwd, input=json.dumps(data), text=True,
                            check=True, stdout=subprocess.PIPE, timeout=60)
    return json.loads(result.stdout)


def nox(policy, observations):
    result = call([os.getenv("NODE","node"),"--import","tsx","tools/shadow-policy.ts"],
                  dict(policy=policy, observations=observations), NOX)
    actions = ACTIONS if policy["domain"] == "finqa" else RETAIL
    expected = [learning.route(policy, o, actions) for o in observations]
    if result != dict(routes=expected, production_authorized=False):
        raise ValueError("NOX/RSI disagreement")
    return expected


def registry(out, run, *, verify=False):
    policy = run["policy"]
    name = "shadow-" + digest(run)[:32]
    def send(**data):
        return call([KEE], dict(id=name, **data), out)
    if not verify:
        rule = dict(domain=policy["domain"], strategy=policy)
        version = send(op="propose", parent=None, rule=rule, key="candidate",
                       reference=run["cohort"])
        send(op="evaluate", key="validation", parent=version["digest"],
             reference=digest(run), metrics=dict(history=run["history"], stop=run["stopped"]))
    history = send(op="history")
    if (len(history) != 2 or history[-1]["status"] != "evaluated"
            or history[-1]["promotion_eligible"] is not False
            or history[0]["request"]["rule"]["strategy"] != policy
            or history[-1]["request"]["reference"] != digest(run)):
        raise ValueError("Invalid or withdrawn proposal")
    return dict(id=name, revision=history[-1]["digest"])


def signals(item):
    question, docs = item
    q = set(question.lower().split())
    n = sum(d["id"].startswith("table_") for d in docs)
    return dict(table=str(min(n//4, 4)), prose=str(min((len(docs)-n)//6, 4)),
                years=str(min(sum(t.isdigit() and len(t)==4 for t in q), 2)),
                ratio=str(bool(q & {"percent","percentage","fraction","ratio","proportion"})),
                change=str(bool(q & {"change","growth","increase","difference","decrease"})),
                size=str(min(len(q)//5, 5)),
                aggregate=str(bool(q & {"total","sum","average","combined"})))


def numeric(batch):
    return [x["numeric"] for x in rust([PREVIOUS],batch)]


def learned(batch):
    return rust([RANK,MODEL], batch)


def financial_cohorts():
    rows = dataset("dev")
    inputs = [request(r) for r in rows]
    training, validation = [], []
    for row, item, old, new in zip(rows, inputs, numeric(inputs), learned(inputs), strict=True):
        issuer = row["id"].split("/")[0]
        ranks = dict(numeric=old, learned=new[:len(old)], protected=protect(old,new))
        gold = set(row["qa"]["gold_inds"])
        sample = dict(id=row["id"], block=issuer, features=signals(item),
                      costs={k:len(v) for k,v in ranks.items()},
                      scores={k:int(gold.issubset(v)) for k,v in ranks.items()})
        (validation if int(digest(issuer)[:8],16)%3 == 0 else training).append(sample)
    return training, validation


def retail_samples(year):
    rows = []
    for rec in read(MONTHS)["records"]:
        start = date.fromisoformat(rec["month"])
        if start.year != year:
            continue
        if (rec["budget"] != 100 or rec["settled_at"] != date(year,start.month+1,1).isoformat()
                or not all(0 <= h <= 100 for h in rec["alternatives"].values())):
            raise ValueError("Invalid monthly feedback")
        rows.append(dict(id=rec["month"],block=rec["month"],features={"channel":"retail"},
                         costs=dict.fromkeys(RETAIL,100),
                         scores={k:round(h*1_000_000) for k,h in rec["alternatives"].items()}))
    if [r["id"] for r in rows] != [date(year,m,1).isoformat() for m in range(4,12)]:
        raise ValueError("Expected complete chronological year")
    return rows


def train(out):
    before = pins()
    months = retail_samples(2010)
    runs = dict(financial=learning.learn("finqa",*financial_cohorts(),actions=ACTIONS,baseline="numeric"),
                retail=learning.learn("retail",months[:5],months[5:],actions=RETAIL,
                                      baseline="recency",support=3))
    out.mkdir(parents=True, exist_ok=False)
    refs = {k:registry(out,r) for k,r in runs.items()}
    if before != pins():
        raise ValueError("Components changed")
    lock = dict(inputs=before, runs=runs, registry=refs, production_authorized=False)
    save(out/"learning.json",lock)
    print(digest(lock), {k:(v["stopped"],v["policy"]["rules"]) for k,v in runs.items()})


def rank_selected(inputs, routes):
    # Only dispatch engines required by the selected rules.
    by_arm = {}
    for name, engine in (("numeric",numeric),("learned",learned)):
        indices = [i for i,a in enumerate(routes) if a in (name,"protected")]
        answers = engine([inputs[i] for i in indices]) if indices else []
        by_arm[name] = dict(zip(indices,answers,strict=True))
    return [protect(by_arm["numeric"][i],by_arm["learned"][i])
            if a=="protected" else by_arm[a][i] for i,a in enumerate(routes)]


def finance(out, policy, revision):
    rows = dataset("test")
    inputs = [request(r) for r in rows]
    features = [signals(x) for x in inputs]
    routes = nox(policy,features)
    prior = [dict(id=r["id"],ranked=ids) for r,ids in zip(rows,numeric(inputs),strict=True)]
    cases = []
    for row, (_,docs) in zip(rows,inputs,strict=True):
        gold = list(row["qa"]["gold_inds"])
        group = "+".join(sorted({g.split("_")[0] for g in gold}))
        cases.append(dict(id=row["id"],available=[d["id"] for d in docs],initial=[],
                          required=gold,groups=[group]))
    def selected(batch):
        actual = [learning.route(policy,signals(x),ACTIONS) for x in batch]
        return rank_selected(batch,actual)

    def parallel(batch):
        return scoped_batch.rank_parallel(batch,selected)

    if parallel(inputs) != rank_selected(inputs,routes):
        raise ValueError("Sharding changed the serial result")

    # Offline public fixture only. Never use this synthetic grant on live inputs.
    ranker = scoped_batch.ScopedRanker(lambda:("public","finqa","benchmark","v1"))
    def cached(batch):
        return ranker.rank(revision,batch,parallel)[0]
    peer = [dict(id=r["id"],ranked=ids) for r,ids in zip(rows,bm25(inputs),strict=True)]
    return dict(routes=Counter(routes),
                incumbent=measure(out/"review.sqlite",inputs,cases,prior,numeric,parallel,cached),
                peer=measure(out/"peer.sqlite",inputs,cases,peer,bm25,parallel,cached))


def measure(db, inputs, cases, prior, reference, parallel, cached):
    pin = suite.freeze(db,cases,prior,max_extra=5,trials=2)
    methods = {"reference":reference, "policy":parallel, "repeated":cached}
    times = {k:[] for k in methods}
    receipts = {}
    names = list(methods)
    for i in range(7):
        for name in names:
            timing, report, receipt = run_batch(methods[name],inputs,cases,prior,db,pin)
            if receipts.setdefault(name,receipt) != receipt:
                raise ValueError("Replay changed")
            if name=="policy":
                assessment = report
            if i:
                times[name].append(timing)
        names = names[1:] + names[:1]
    if receipts["policy"] != receipts["repeated"]:
        raise ValueError("Cache mismatch")
    def elapsed(k):
        return [t["total"] for t in times[k]]
    return dict(times=times, receipts=receipts, pin=pin,
                groups=assessment["groups"], overall=assessment["overall"],
                measurements={k:compare(assessment,elapsed("reference"),elapsed(k))
                              for k in ("policy","repeated")})


def replay(out, pin):
    lock = read(out/"learning.json")
    def verify():
        if digest(lock) != pin or pins() != lock["inputs"]:
            raise ValueError("Learning freeze drift")
        for k, r in lock["runs"].items():
            if registry(out,r,verify=True) != lock["registry"][k]:
                raise ValueError("Registry changed")
    verify()
    months = retail_samples(2011)
    retail = lock["runs"]["retail"]["policy"]
    nox(retail,[m["features"] for m in months])
    result = learning.compare(months,dict(retail,rules=[]),retail)
    result["frequency"] = sum(m["scores"]["frequency"] for m in months)
    report = finance(out,lock["runs"]["financial"]["policy"],pin)
    verify()
    save(out/"evaluation.json", dict(financial=report,retail_micro_hits=result,
                                    production_authorized=False,freeze=pin))
    for key in ("incumbent","peer"):
        print(key,report[key]["overall"],report[key]["measurements"])
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--replay")
    args = parser.parse_args()
    if args.replay:
        replay(args.output,args.replay)
    else:
        train(args.output)
