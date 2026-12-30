"""Bounded development-only search. Freeze all five generations before scoring."""
from itertools import combinations, product
from pathlib import Path
import json
import subprocess
import sys

import heuristics as h
from five_policy import ARMS, ROUNDS, action_for, tags

RUN = h.ROOT / "results" / "five-rounds"
VALUE = 35  # Development objective: at most 35 added passages per net rescue.


def write_once(name, obj):
    with (RUN / f"{name}.json").open("x") as stream:
        json.dump(obj, stream, sort_keys=True, indent=2)


def features(rows, ranks):
    return [tags(r["qa"]["question"], ids, r["pre_text"], r["table"])
            for r, ids in zip(rows, ranks, strict=True)]


def available(obs, policy):
    # Materialize each allowable response once. Search cannot create new evidence IDs.
    plans = {arm: h.route(obs, dict.fromkeys(h.GROUPS, arm)) for arm in ARMS}
    plans["v2"] = h.route(obs, policy)
    return plans


def dispatch(facts, plans, rules):
    return [plans[action_for(x, rules)][i] for i, x in enumerate(facts)]


def mask(values):
    return sum(1 << i for i, flag in enumerate(values) if flag)


def predicates(facts):
    columns = {k: mask(x[k] for x in facts) for k in sorted(facts[0])}
    for size in (1, 2):
        for keys in combinations(columns, size):
            for values in product((False, True), repeat=size):
                selected = (1 << len(facts)) - 1
                for k, flag in zip(keys, values):
                    selected &= columns[k] if flag else ~columns[k]
                if selected.bit_count() >= 16:
                    yield dict(zip(keys, values)), selected


def outcomes(rows, replies):
    correct = mask(set(row["qa"]["gold_inds"]).issubset(p["ranked"])
                   for row, p in zip(rows, replies, strict=True))
    spent = mask(p["action"] != "keep" for p in replies)
    return correct, spent


def mutate(state, training, guards, predicates_, arms, cap):
    hits, costs = state
    best = (0,)
    winner = None
    explored = 0
    for when, match in predicates_:
        affected = training & match
        if affected.bit_count() < 16:
            continue
        for action, (outcome, expense) in arms.items():
            explored += 1
            fixed = affected & outcome & ~hits
            broken = affected & hits & ~outcome
            net = fixed.bit_count() - broken.bit_count()
            delta = (expense & affected).bit_count() - (costs & affected).bit_count()
            if (net < 0 or (net < 2 and (broken or delta > -25))
                    or broken.bit_count() > 1 or (costs & training).bit_count() + delta > cap
                    or any((broken & g).bit_count() > (fixed & g).bit_count() for g in guards)):
                continue
            utility = VALUE * net - delta
            if utility <= 0:
                continue
            key = (utility, -broken.bit_count(), -len(when), -delta)
            if key > best:
                best = key
                winner = dict(when=when, action=action)
                updated = ((hits & ~match) | (outcome & match), (costs & ~match) | (expense & match))
    return winner, updated if winner else state, explored


def fit(rows, ranks, facts, obs, plans, lock):
    conditions = list(predicates(facts))
    arms = {a: outcomes(rows, plans[a]) for a in ARMS}
    groups = [frozenset(x.split("_")[0] for x in r["qa"]["gold_inds"]) for r in rows]
    guards = [mask(g == k for g in groups) for k in set(groups)]
    folds = [h.fold(r["id"]) for r in rows]
    training = h.load("training")
    ref = {r["id"]: set(r["qa"]["gold_inds"]).issubset(ids) for r, ids in zip(rows, ranks, strict=True)}
    if h.digest(training) != h.load("phase4")["training_sha"]:
        raise ValueError("Development outcomes changed")
    # Fold-specific V2 incumbents are refit without any of that fold's issuers.
    populations = {}
    for omit in [None, *range(5)]:
        train = mask(f != omit for f in folds)
        if omit is None:
            incumbent = plans["v2"]
        else:
            routes = h.fit(training, ref, omit=omit)["routes"]
            incumbent = [plans[routes[p["scope"]]][i] for i, p in enumerate(plans["v2"])]
        state = outcomes(rows, incumbent)
        cap = max((state[1] & train).bit_count(), (arms["adjacent"][1] & train).bit_count()*9//10)
        populations[omit] = dict(state=state, train=train, cap=cap)
    rules, generations = [], []
    for generation in range(1, ROUNDS + 1):
        cv_hits = cv_cost = 0
        for omit, pop in populations.items():
            patch, pop["state"], count = mutate(pop["state"], pop["train"], guards,
                                                conditions, arms, pop["cap"])
            if omit is None:
                change, explored = patch, count
                if change:
                    rules.append(change)
            else:
                cv_hits += (pop["state"][0] & ~pop["train"]).bit_count()
                cv_cost += (pop["state"][1] & ~pop["train"]).bit_count()
        replies = dispatch(facts, plans, rules)
        if outcomes(rows, replies) != populations[None]["state"]:
            raise ValueError("Search and replay disagree")
        dev = h.paired(rows, obs, replies)
        evidence = dict(dev=dev, cv_hits=cv_hits, cv_cost=cv_cost, explored=explored)
        strategy = dict(base=lock["candidate"]["policy"], rules=list(rules), budget=1)
        parent = generations[-1]["record"]["digest"] if generations else lock["candidate"]["record"]["digest"]
        record = h.register("finqa", strategy, evidence, [h.digest(lock), parent, generation])
        result = dict(round=generation, change=change, parent=parent, record=record,
                      rules=list(rules), **evidence)
        write_once(f"generation-{generation}", result)
        generations.append(result)
        print(generation, change, dev["complete"], cv_hits, dev["probes"], flush=True)
    return generations


def frozen():
    return {p: h.digest((h.ROOT/p).read_text()) for p in
            ("evolve_five.py", "five_policy.py", "audit_five.py", "accept_heuristics.py")}


def main():
    lock = h.freeze()
    if h.digest(lock) != h.load("phase6")["manifest"]:
        raise ValueError("V2 must match the prior evaluation")
    RUN.mkdir(parents=True, exist_ok=False)
    sources = frozen()
    rows, ranks = h.cases("dev")
    obs = h.probes(rows, ranks)
    plans = available(obs, lock["candidate"]["policy"])
    history = fit(rows, ranks, features(rows, ranks), obs, plans, lock)
    manifest = dict(base=lock, history=history, sources=sources)
    write_once("freeze", manifest)
    # Never select or mutate a policy below this boundary.
    rows, ranks = h.cases("stress")
    obs = h.probes(rows, ranks)
    facts = features(rows, ranks)
    plans = available(obs, lock["candidate"]["policy"])
    candidates = []
    for entry in history:
        record = entry["record"]
        stored = h.registry(id=record["id"], op="history")
        if stored[-1]["digest"] != record["digest"] or stored[-1]["status"] != "evaluated":
            raise ValueError("Candidate changed or withdrawn")
        candidates.append([p["ranked"] for p in dispatch(facts, plans, entry["rules"])])
    if lock != h.freeze() or sources != frozen():
        raise ValueError("Run inputs changed")
    write_once("predictions", candidates)
    subprocess.run([sys.executable, "-I", str(h.ROOT/"audit_five.py"), str(RUN), h.digest(manifest)],
                   check=True)


if __name__ == "__main__":
    main()
