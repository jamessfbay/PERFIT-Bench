"""Local single-process timings on frozen hotel scores, excluding training and I/O."""
import argparse
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from adaptive_trial import engines, ROOT, hotel_data, hotel_trial, hotel_drift, policy


def main(args):
    e = engines(args)
    data = hotel_data.load(ROOT / "data/hotels.csv", hotel_trial.SOURCE)
    rows = data["test"]
    panel = hotel_trial.panel(data["train"], rows, e.rank, e.model)
    base, cand = panel["baseline"], panel["candidate"]
    slots, groups = len(rows) // 10, [x["hotel"] for x, _, _ in rows]

    def protected():
        return e.guard.allocate(base, cand, groups, slots, policy.FLOOR)

    def checked():
        w = protected()
        if e.audit.verify(base, cand, groups, slots, policy.FLOOR, w) is not True:
            raise ValueError("verification failed")
        return w

    methods = [("unconstrained", lambda: hotel_drift.weights(cand, slots)),
               ("protected", protected), ("protected_verified", checked)]
    expected = {k: f() for k, f in methods}
    samples = {k: [] for k, _ in methods}
    for i in range(55):
        for name, fn in methods:
            start = perf_counter_ns()
            result = fn()
            elapsed = (perf_counter_ns() - start) / 1e6
            if result != expected[name]:
                raise ValueError("unstable allocation")
            if i >= 5:
                samples[name].append(elapsed)
        methods = methods[1:] + methods[:1]
    for name, times in samples.items():
        print(name, "ms P50", round(median(times), 3), "P95",
              round(sorted(times)[ceil(len(times)*.95)-1], 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bi", type=Path, default=ROOT.parent / "BI")
    parser.add_argument("--cto", type=Path, default=ROOT.parent / "CTOLoopRust")
    main(parser.parse_args())
