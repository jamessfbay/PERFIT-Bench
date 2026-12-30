"""Independent exhaustive oracle for the training search. No held-out data."""
from collections import defaultdict
from itertools import combinations
from random import Random
from statistics import median
from time import perf_counter_ns

from learn_trial import ACTIONS, financial_cohorts, learning


def exhaustive(rows, actions, baseline, support):
    # Build each supported conjunction once, using lists instead of bitmaps.
    indices = defaultdict(list)
    for i, row in enumerate(rows):
        pairs = sorted(row["features"].items())
        for size in range(3):
            for condition in combinations(pairs, size):
                indices[condition].append(i)
    winner, rank = None, (0,)
    for when in sorted(indices, key=lambda c: (len(c), c)):
        group = indices[when]
        if len(group) < support:
            continue
        for arm in sorted(set(actions) - {baseline}):
            gain = savings = 0
            for i in group:
                scores, costs = rows[i]["scores"], rows[i]["costs"]
                if scores[arm] < scores[baseline] or costs[arm] > costs[baseline]:
                    break
                gain += scores[arm] - scores[baseline]
                savings += costs[baseline] - costs[arm]
            else:
                key = gain, savings, -len(when), len(group)
                if gain and key > rank:
                    rank = key
                    winner = (dict(action=arm, when=dict(when)), sum(1 << i for i in group), gain)
    return winner


def profile():
    train, _ = financial_cohorts()
    args = train, ACTIONS, "numeric", 12
    methods = {"lists":exhaustive, "bitmaps":lambda *a: learning.Search(*a).propose()}
    samples = {k:[] for k in methods}
    reference = exhaustive(*args)
    for i in range(31):
        for name in (list(methods) if i % 2 else reversed(methods)):
            begin = perf_counter_ns()
            result = methods[name](*args)
            ms = (perf_counter_ns() - begin) / 1e6
            if result != reference:
                raise ValueError("Winner, cohort membership or gain changed")
            if i:
                samples[name].append(ms)
    print(dict(rows=len(train), winner=learning.fingerprint(reference),
               median_ms={k:median(v) for k,v in samples.items()},
               speedup=median(samples["lists"])/median(samples["bitmaps"])))


def differential():
    random = Random(42)
    for i in range(200):
        rows = []
        for _ in range(random.randrange(4, 100)):
            features = {key:str(random.randrange(4)) for key in "abcd" if random.randrange(4)}
            scores = {key:random.randrange(10**6) for key in "abc"}
            costs = {key:random.randrange(3) for key in "abc"}
            rows.append(dict(features=features,scores=scores,costs=costs))
        args = rows, ["b","a","c"], "b", random.randrange(2, 8)
        if exhaustive(*args) != learning.Search(*args).propose():
            raise ValueError(f"Search mismatch on random cohort {i}")


if __name__ == "__main__":
    differential()
    profile()
