"""Hillstrom Arm A only: three feedback rounds, a frozen grade and offline replay."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
import sys
import tempfile
from time import perf_counter_ns

import email_trial as trial
import hillstrom_data


ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "target"
PREFIX = "hillstrom-a."
SCORER = ROOT.parent / "BI/services/api/app/email_uplift.py"
IDS = range(6)
ROUNDS = 3
START = ("response", 200)
STEP = 3
SPLIT = "hillstrom-practice-v1"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def decode(raw):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), "duplicate JSON key")
        return obj

    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class Receipts:
    """Write exclusively, or reproduce bytes under an independently held seal."""

    def __init__(self, directory=None, seal=None):
        require(TARGET.resolve() == TARGET, "nonlocal target")
        self.hashes = {}
        self.replay = directory is not None
        if not self.replay:
            TARGET.mkdir(exist_ok=True)
            self.path = Path(tempfile.mkdtemp(prefix=PREFIX, dir=TARGET))
            return
        self.path = Path(directory).absolute()
        require(self.path.parent == TARGET and self.path.name.startswith(PREFIX)
                and self.path.resolve(strict=True) == self.path, "invalid replay directory")
        raw = self.read("manifest.json")
        require(hashlib.sha256(raw).hexdigest() == seal, "wrong manifest seal")
        self.expected = decode(raw)

    def read(self, name):
        path = self.path / name
        require(path.is_file() and not path.is_symlink(), "missing or linked " + name)
        raw = path.read_bytes()
        if self.replay and name != "manifest.json":
            require(hashlib.sha256(raw).hexdigest() == self.expected.get(name),
                    "changed " + name)
        return raw

    def record(self, name, raw):
        require(name not in self.hashes, "duplicate receipt")
        if not self.replay:
            with (self.path / name).open("xb") as f:
                f.write(raw)
        require(self.read(name) == raw, "replay mismatch " + name)
        self.hashes[name] = hashlib.sha256(raw).hexdigest()
        return self.hashes[name]

    def emit(self, name, value):
        return self.record(name + ".json", encode(value) + b"\n")

    def finish(self):
        seal = self.emit("manifest", self.hashes)
        require({p.name for p in self.path.iterdir()} == self.hashes.keys(),
                "unexpected receipt files")
        for name, expected in self.hashes.items():
            require(hashlib.sha256(self.read(name)).hexdigest() == expected, "drift " + name)
        return seal


def protocol():
    sources = [Path(__file__), Path(trial.__file__), Path(hillstrom_data.__file__), SCORER]
    return dict(version="hillstrom-a-v1", python=sys.version.split()[0],
                sources={p.name: sha(p) for p in sources}, dataset=hillstrom_data.SHA256,
                split=SPLIT, rounds=ROUNDS,
                incumbent=START, factor=STEP, step_rule="+1 strict gain else -1, clamp 2..5",
                menu="response then uplift, floor(s/f), s+1, s*f",
                ranks="1 + count strictly greater, spend then conversion",
                A="min rank sum", late="max spend, incumbent first, then lower ID",
                shortlist=2, tie="lower ID", slots="floor(n/10)", acceptance_credit=0,
                exploratory=True, previously_used_holdout=True, production_authorized=False)


def practice(validation):
    parts = ([], [])
    for index, row in validation:
        side = int(trial.digest([SPLIT, row[0]]), 16) % 2
        parts[side].append((index, row))
    require(min(map(len, parts)) >= 10, "insufficient practice rows")
    return parts


def menu(parent, factor):
    s = parent[1]
    policies = [(mode, v) for mode in trial.MODES for v in (s // factor, s + 1, s * factor)]
    require(s // factor > 0 and len(set(policies + [parent])) == 7, "invalid menu")
    return policies


def ranks(metrics):
    return [[1 + sum(other[key] > entry[key] for other in metrics)
             for key in ("spend", "conversion")] for entry in metrics]


def shortlist(pairs):
    return sorted(IDS, key=lambda j: (sum(pairs[j]), j))[:2]


@contextmanager
def timed(times, name):
    start = perf_counter_ns()
    yield
    times[name] += perf_counter_ns() - start


def predict(score, train, features, policy, phase, costs):
    picks = trial.select(score, train, features, *policy)
    costs[phase] += 1
    costs.update(training_rows=len(train), scored_rows=len(features), slots=len(picks))
    return picks


def evaluate(score, train, group, features, policy, phase, costs):
    picks = predict(score, train, features, policy, phase, costs)
    result = {}
    for key in (("spend", "conversion") if phase == "early" else ("spend",)):
        # Only the absolute estimate is used. The required reference arm is fixed.
        result[key] = trial.measure(group, picks, "men", key)["absolute"]["estimate"]
        costs.update(measure_calls=1, measured_rows=len(group))
    return result


def choose(parent, factor, options, shortlist, spends):
    # -1 is the incumbent, even when the two challengers arrive in reverse ID order.
    winner = min([-1, *shortlist], key=lambda j: (-spends[j], j))
    improved = winner != -1
    child = options[winner] if improved else parent
    step = min(5, factor + 1) if improved else max(2, factor - 1)
    return dict(winner=winner, policy=child, gain=spends[winner] - spends[-1], factor=step)


def features_only(group):
    return [(i, (row[0],)) for i, row in group]


def search(book, score, train, early, late, times, costs):
    parent, factor = START, STEP
    early_x, late_x = features_only(early), features_only(late)
    history = []
    for number in range(1, ROUNDS + 1):
        stem = f"round-{number}"
        with timed(times, "A.early"):
            options = menu(parent, factor)
            metrics = [evaluate(score, train, early, early_x, p, "early", costs)
                       for p in options]
            pairs = ranks(metrics)
        with timed(times, "A.shortlist"):
            picks = shortlist(pairs)
        plan = dict(parent=parent, factor=factor, options=options, early=metrics,
                    ranks=pairs, shortlist=picks)
        freeze = book.emit(stem + "-plans", {"A": plan})
        with timed(times, "A.late"):
            spends = {j: evaluate(score, train, late, late_x, parent if j == -1 else options[j],
                                  "late", costs)["spend"] for j in [-1, *picks]}
            result = choose(parent, factor, options, picks, spends)
            parent, factor = result["policy"], result["factor"]
        results = {"A": dict(result, shortlist=picks, spend=spends)}
        book.emit(stem + "-late", dict(plans_sha256=freeze, results=results))
        history.append(results)
    return history


def interval(values, clusters):
    n = len(values)
    estimate = fmean(values)
    sums = defaultdict(float)
    for value, cluster in zip(values, clusters, strict=True):
        sums[cluster] += value - estimate
    g = len(sums)
    require(g > 1, "need at least two profiles")
    se = math.sqrt(g / (g - 1) * math.fsum(x*x for x in sums.values())) / n
    return dict(estimate=estimate, se=se, lower=estimate - 1.96*se, upper=estimate + 1.96*se)


def grade(group, predictions):
    n, k = len(group), len(group) // 10
    clusters = [trial.digest(row[0]) for _, row in group]
    valid = {index for index, _ in group}
    require(predictions.keys() == {"A"}, "expected only Arm A")
    picks = predictions["A"]
    require(k and len(picks) == k and picks.keys() <= valid and
            set(picks.values()) <= set(trial.ARMS), "invalid frozen allocation")
    values = [trial.contrast(row, picks[i], "spend") * n / k if i in picks else 0.
              for i, row in group]
    return dict(n=n, slots=k, profiles=len(set(clusters)), neither=n-k,
                spend={"A": interval(values, clusters)}, allocation={"A": Counter(picks.values())})


def experiment(book, score, train, early, late, holdout, times):
    costs = Counter()
    history = search(book, score, train, early, late, times, costs)
    features = features_only(holdout)
    with timed(times, "A.predict"):
        policy = history[-1]["A"]["policy"]
        picks = predict(score, train, features, policy, "holdout", costs)
        predictions = {"A": {features[i][0]: action for i, action in picks.items()}}
    freeze = book.emit("predictions", predictions)
    with timed(times, "A.grade"):
        grades = grade(holdout, predictions)
    costs.update(graded_rows=len(holdout), contrasts=len(picks))
    require((costs["early"], costs["late"], costs["holdout"], costs["measure_calls"])
            == (18, 9, 1, 45), "budget drift")
    result = dict(history=history, predictions_sha256=freeze, grades=grades, costs={"A": costs})
    book.emit("results", result)
    return result


def execute(directory=None, seal=None):
    start = perf_counter_ns()
    times = Counter()
    book = Receipts(directory, seal)
    print(book.path, flush=True)
    plan = protocol()
    book.emit("protocol", plan)
    with timed(times, "prepare"):
        rows = hillstrom_data.load()
        require(len(rows) == 64000, "wrong Hillstrom size")
        training, validation, holdout = trial.partition(rows)
        early, late = practice(validation)
        groups = dict(training=training, early=early, late=late, holdout=holdout)
        split = {key: dict(n=len(group), indices_sha256=trial.digest([i for i, _ in group]))
                 for key, group in groups.items()}
        book.emit("split", split)
        train = [row for _, row in training]
        score = trial.component(SCORER).score
    result = experiment(book, score, train, early, late, holdout, times)
    require(plan == protocol(), "source drift")
    times["through_results"] = perf_counter_ns() - start
    recorded = decode(book.read("timing_ns.json")) if book.replay else times
    require(set(recorded) == set(times) and
            all(type(x) is int and x > 0 for x in recorded.values()) and
            sum(v for k, v in recorded.items() if k != "through_results") <= recorded["through_results"],
            "invalid recorded timings")
    book.emit("timing_ns", recorded)
    digest = book.finish()
    print(json.dumps(dict(split=split, **result, timing_ns=recorded), sort_keys=True))
    print("verified" if book.replay else "sealed", digest,
          "elapsed seconds", (perf_counter_ns()-start)/1e9)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--replay", type=Path)
    parser.add_argument("--seal")
    args = parser.parse_args()
    if (args.replay is None) != (args.seal is None):
        parser.error("--replay and --seal must be supplied together")
    execute(args.replay, args.seal)
