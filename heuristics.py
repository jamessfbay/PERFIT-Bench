"""Cross-repository replay. Only the evaluator reads evidence labels."""
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys

from context_reports import LOCK, inputs, read
from numeric_reports import ROOT, KG, dataset, stress

WORK = ROOT.parent
OUT = ROOT / "results/heuristics-v2"
PROBE = KG / "target/debug/kg-evidence-probe"
RSI = WORK / "PERFITRSI/target/release/rsi"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def save(name, value):
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / (name + ".json")).write_text(json.dumps(value, indent=2, sort_keys=True))


def load(name):
    return json.loads((OUT / (name + ".json")).read_text())


def cases(split):
    if inputs() != json.loads(LOCK.read_text()):
        raise ValueError("Prior experiment drift")
    rows = dataset("dev") if split == "dev" else stress()
    ranks = read(split)["cases"]
    for row, ref in zip(rows, ranks, strict=True):
        if row["id"] != ref["id"]:
            raise ValueError("Mismatched rank manifest")
    return rows, [ref["hits"]["numeric"] for ref in ranks]


def probes(rows, ranks):
    payload = [dict(question=r["qa"]["question"], before=r["pre_text"], after=r["post_text"],
                    table=r["table"], ranked=ids) for r, ids in zip(rows, ranks, strict=True)]
    result = subprocess.run([PROBE], input="".join(json.dumps(p) + "\n" for p in payload),
                            text=True, stdout=subprocess.PIPE, check=True)
    return [json.loads(line) for line in result.stdout.splitlines()]


def detection(samples, threshold=None):
    tp = fp = tn = fn = 0
    for _, gap, score, baseline in samples:
        flagged = baseline if threshold is None else score >= threshold
        tp += gap and flagged
        fp += not gap and flagged
        tn += not gap and not flagged
        fn += gap and not flagged
    return dict(n=len(samples), true_positive=tp, false_positive=fp, true_negative=tn,
                false_negative=fn, precision=tp / max(1,tp + fp), recall=tp / max(1,tp + fn))


def threshold_for(samples):
    floor = detection(samples)["true_positive"]
    options = [(n, detection(samples, n)) for n in range(5)]
    return max((x for x in options if x[1]["true_positive"] >= floor),
               key=lambda x: (x[1]["precision"], x[1]["recall"], x[0]))[0]


def phase1():
    rows, ranks = cases("dev")
    observations = probes(rows, ranks)
    signals = route(observations, "adaptive", 0)
    samples = [(fold(r["id"]), not set(r["qa"]["gold_inds"]).issubset(p["ranked"]),
                s["gapScore"], any(p["gaps"][k] for k in ("context","year","total")))
               for r,p,s in zip(rows, observations, signals, strict=True)]
    thresholds = [threshold_for([x for x in samples if x[0] != f]) for f in range(5)]
    held = [(f,g,s,s >= thresholds[f]) for f,g,s,_ in samples]
    return dict(baseline=detection(samples), issuer_cv=detection(held),
                fold_thresholds=thresholds, threshold=threshold_for(samples))


def run(phase):
    steps = {"1": phase1, "2": phase2, "3": phase3, "4": phase4, "5": phase5, "6": phase6}
    report = steps[phase]()
    save("phase" + phase, report)
    print(json.dumps(report, ensure_ascii=False))


GROUPS = ("total", "row_heavy", "mixed", "year", "row", "prose")
SCOPES = ("available_total", "none", "single", "pair", "dense_context", "dense")
LEGACY = dict(total="total", row_heavy="lead", mixed="adjacent", year="total",
              row="adjacent", prose="total")
ARMS = ("keep", "lead", "total", "lexical", "adjacent")


def route(observations, policy, budget=1):
    proc = subprocess.run([os.getenv("NODE", "node"), "--import", "tsx", "tools/heuristic-replay.ts"],
                          cwd=WORK / "NOX", text=True, check=True, stdout=subprocess.PIPE,
                          input=json.dumps(dict(observations=observations, policy=policy, budget=budget)))
    return json.loads(proc.stdout)


def paired(rows, observations, predictions):
    pairs = []
    cost = 0
    for r, obs, plan in zip(rows, observations, predictions, strict=True):
        old, new = obs["ranked"], plan["ranked"]
        if new[:len(old)] != old or len(new) > len(old)+1 or len(set(new)) != len(new):
            raise ValueError("Invalid intervention")
        cost += len(new) - len(old)
        gold = set(r["qa"]["gold_inds"])
        pairs.append(dict(id=r["id"], reference_correct=gold.issubset(old), candidate_correct=gold.issubset(new)))
    doc = dict(schema="perfit-rsi-error-target/v1", design="fixed_benchmark", target_factor=2,
               reference="numeric", candidate="intervention", cases=pairs)
    report = json.loads(subprocess.run([RSI, "error-target", "-"], input=json.dumps(doc), text=True,
                                       stdout=subprocess.PIPE, check=True).stdout)
    return dict(n=len(rows), base=len(rows)-report["reference_errors"],
                complete=len(rows)-report["candidate_errors"], probes=cost,
                fixed=report["fixed"], broken=report["broken"], halved=report["observed_target_met"])


def phase2():
    rows, ranks = cases("dev")
    obs = probes(rows, ranks)
    return {name: paired(rows, obs, route(obs, policy)) for name, policy in
            [("unconditional_lead", dict.fromkeys(GROUPS, "lead")), ("adaptive", "adaptive")]}


KEE = WORK / "LLM-KEE/target/debug/kee-heuristics"


def registry(**payload):
    OUT.mkdir(parents=True, exist_ok=True)
    return json.loads(subprocess.run([KEE], cwd=OUT, input=json.dumps(payload), text=True,
                                     stdout=subprocess.PIPE, check=True).stdout)


def register(domain, strategy, metrics, source):
    rule = dict(domain=domain, strategy=strategy)
    ref = digest(source)
    identity = domain + "-" + digest([rule, ref, metrics])[:24]
    first = registry(id=identity, op="propose", parent=None, key="candidate", reference=ref, rule=rule)
    entry = registry(id=identity, op="evaluate", parent=first["digest"], key="measurement",
                     reference=ref, metrics=metrics)
    records = registry(id=identity, op="history")
    if records != [first, entry] or entry["promotion_eligible"] is not False:
        raise ValueError("Stale or withdrawn candidate")
    return dict(id=identity, revision=entry["version"], digest=entry["digest"], status=entry["status"])


def phase3():
    scores = load("phase2")
    refs = {}
    for k, metrics in scores.items():
        args = ("finqa", dict(mode=k, budget=1), metrics, [inputs(), scores])
        refs[k] = register(*args)
        if register(*args) != refs[k]:
            raise ValueError("Duplicate revision")
    return dict(registered=len(refs), duplicates=0, references=refs)


def phase4():
    rows, ranks = cases("dev")
    obs = probes(rows, ranks)
    summaries, cells = {}, {g: {} for g in SCOPES}
    for arm in ARMS:
        replies = route(obs, dict.fromkeys(GROUPS, arm))
        summaries[arm] = paired(rows, obs, replies)
        for g in SCOPES:
            cells[g][arm] = []
        for row, p, plan in zip(rows, obs, replies, strict=True):
            gold = set(row["qa"]["gold_inds"])
            before, after = p["ranked"], plan["ranked"]
            cells[plan["scope"]][arm].append(dict(id=row["id"], gain=int(gold.issubset(after))-int(gold.issubset(before)),
                                                cost=len(after)-len(before)))
    save("training", cells)
    return dict(arms=summaries, training_sha=digest(cells))


def fold(identifier):
    return int(digest(identifier.split("/")[0])[:8], 16) % 5


def fit(cells, reference, omit=None, max_cost_per_fix=50):
    scopes = []
    choices = {}
    fixed_cost = 0
    for group in SCOPES:
        arms = cells[group]
        ids = [c["id"] for c in arms["keep"]]
        indices = [i for i, key in enumerate(ids) if fold(key) != omit]
        if not indices:
            continue
        scores, cost = {}, {}
        for arm in ARMS:
            if [c["id"] for c in arms[arm]] != ids:
                raise ValueError("Unpaired training cases")
            scores[arm] = "".join(str(int(reference[ids[i]]) + arms[arm][i]["gain"]) for i in indices)
            cost[arm] = sum(arms[arm][i]["cost"] for i in indices)
        candidates = []
        fixed_cost += cost["adjacent"]
        choices[group] = {"keep": (0, 0)}
        for arm in sorted(ARMS[1:], key=cost.get):
            gain = scores[arm].count("1") - scores["keep"].count("1")
            if (gain >= 2 and cost[arm] <= gain * max_cost_per_fix
                    and all(arms[arm][i]["gain"] >= 0 for i in indices)):
                candidates.append(dict(id=arm, scores=scores[arm]))
                choices[group][arm] = (gain, cost[arm])
        scopes.append(dict(id=group, baseline=scores["keep"], candidates=candidates))
    doc = dict(schema="perfit-rsi-scoped-route/v1", baseline_id="keep", max_regressions=0, scopes=scopes)
    result = json.loads(subprocess.run([RSI, "scoped-route", "-"], input=json.dumps(doc),
                                       text=True, stdout=subprocess.PIPE, check=True).stdout)
    policy = dict.fromkeys(SCOPES, "keep")
    policy.update({s["id"]: s["selected_id"] for s in result["scopes"]})
    policy.update(budgeted(choices, policy, fixed_cost * 9 // 10))
    return dict(version=2, routes=policy)


def budgeted(choices, preferred, cap):
    """Keep the RSI winner if feasible; otherwise search at most 5**6 combinations."""
    def score(selection):
        totals = [choices[group][arm] for group, arm in selection.items()]
        return sum(x[0] for x in totals), -sum(x[1] for x in totals)

    winner = {g: preferred[g] for g in choices}
    if -score(winner)[1] <= cap:
        return winner
    options = (dict(zip(choices, arms, strict=True)) for arms in product(*choices.values()))
    return max((o for o in options if -score(o)[1] <= cap), key=score)


def phase5():
    rows, ranks = cases("dev")
    obs = probes(rows, ranks)
    cells = load("training")
    if digest(cells) != load("phase4")["training_sha"]:
        raise ValueError("Changed training matrix")
    ref = {r["id"]: set(r["qa"]["gold_inds"]).issubset(ids) for r, ids in zip(rows, ranks, strict=True)}
    if sorted(ref) != sorted(c["id"] for a in cells.values() for c in a["keep"]):
        raise ValueError("Training roster mismatch")
    policy = fit(cells, ref)
    validation = [None] * len(rows)
    for f in range(5):
        indices = [i for i, r in enumerate(rows) if fold(r["id"]) == f]
        predictions = route([obs[i] for i in indices], fit(cells, ref, omit=f))
        for i, p in zip(indices, predictions, strict=True):
            validation[i] = p
    metrics = dict(fit=paired(rows, obs, route(obs, policy)), issuer_cv=paired(rows, obs, validation),
                   previous=paired(rows, obs, route(obs, LEGACY)))
    threshold = load("phase1")["threshold"]
    record = register("finqa", dict(routes=policy, budget=1, threshold=threshold), metrics, [inputs(), digest(cells)])
    return dict(policy=policy, record=record, threshold=threshold, **metrics)


def freeze():
    selected = load("phase5")
    history = registry(id=selected["record"]["id"], op="history")
    rule = history[0]["request"]["rule"]
    if (history[-1]["digest"] != selected["record"]["digest"] or
            history[-1]["status"] != "evaluated" or
            rule != dict(domain="finqa", strategy=dict(routes=selected["policy"], budget=1,
                                                       threshold=selected["threshold"]))):
        raise ValueError("Candidate revoked or altered")
    frozen = inputs()
    scorer = ROOT / "accept_heuristics.py"
    sources = [Path(__file__), PROBE, RSI, KG / "src/bin/kg-evidence-probe.rs",
               WORK / "NOX/src/lib/heuristicController.ts", WORK / "NOX/tools/heuristic-replay.ts"]
    return dict(ranks=frozen["stress"], datasets=frozen["datasets"], candidate=selected, legacy=LEGACY,
                scorer=hashlib.sha256(scorer.read_bytes()).hexdigest(),
                components={str(p.relative_to(WORK)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})


def phase6():
    lock = freeze()
    manifest = "manifest-" + digest(lock)
    save(manifest, lock)
    rows, ranks = cases("stress")
    obs = probes(rows, ranks)
    predictions = [dict(id=r["id"], numeric=ids) for r, ids in zip(rows, ranks, strict=True)]
    policies = dict(adjacent=dict.fromkeys(GROUPS, "adjacent"), adaptive="adaptive", legacy=LEGACY,
                    portfolio=lock["candidate"]["policy"])
    for name, policy in policies.items():
        for record, plan in zip(predictions, route(obs, policy), strict=True):
            record[name] = plan["ranked"]
            if name == "portfolio":
                record["gap_score"] = plan["gapScore"]
    if lock != freeze():
        raise ValueError("Replay components or registry changed")
    name = "predictions-" + digest(predictions)
    save(name, predictions)
    args = [sys.executable, "-I", str(ROOT / "accept_heuristics.py"),
            str(OUT / (manifest+".json")), digest(lock), str(OUT / (name+".json"))]
    return json.loads(subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE).stdout)


if __name__ == "__main__":
    for mode in sys.argv[1:] or list("1234567"):
        if mode == "7":
            from business_learning import main
            main()
        else:
            run(mode)
