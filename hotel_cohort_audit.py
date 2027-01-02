"""Offline, metadata-only audit of the two published hotel development panels."""
import argparse
from datetime import date
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
from typing import NamedTuple
import unittest

import booking_months as b


LOADER = "ef1a6997d86fc1cb10abbf2458d5996b615fd42c1e3dbb441efa6960f5477599"
OLD = (2016*12+9, 2017*12, 2017*12+3)
EXTRA = (2017*12+1, 2017*12+4, 2017*12+5)
PRACTICE = ((2016*12+5, 2016*12+6), (2016*12+7, 2016*12+8), (2016*12+10, 2016*12+11))
PANELS = {"old": OLD, "extra": EXTRA}
ROLES = ("training", "diagnostic", "practice", "target")
# CTOLoopRust/docs/BOOKING_TRIAL.md, Sep 2016 through Jun 2017 (train, evaluated).
PUBLISHED = dict(zip(range(2016*12+8, 2017*12+6), (
    (23810, 2588), (25354, 2371), (27056, 2249), (29137, 2162), (31725, 3317),
    (34096, 2883), (36345, 1995), (38507, 1866), (41824, 2219), (44707, 1446),
), strict=True))


class Row(NamedTuple):
    line: int
    source: str
    day: int
    settled: int
    hotel: int


def month(m):
    return b.start(m).isoformat()[:7]


def load():
    if sha256(Path(b.__file__).read_bytes()).hexdigest() != LOADER:
        raise ValueError("booking_months.py changed")
    return {m: [Row(x.line, x.source, x.day, x.settled, x.features[0]) for x in rows]
            for m, rows in b.load().items()}


def keys(rows):
    return {x.line for x in rows}, {x.source for x in rows}


def union(parts):
    parts = list(parts)
    return tuple(set().union(*(p[i] for p in parts)) for i in (0, 1))


def counts(ids):
    lines, sources = map(len, ids)
    return dict(lines=lines, sources=sources, duplicate_excess=lines-sources)


def overlap(left, right):
    return [len(a & z) for a, z in zip(left, right, strict=True)]


def schedule(groups, panel, target):
    if target not in PANELS[panel]:
        raise ValueError("unknown target")
    if panel == "old":
        excluded = OLD
        windows = sorted(m for m in groups if m+4 <= target and m not in excluded)[-4:]
    else:
        excluded = OLD + EXTRA
        pair = PRACTICE[EXTRA.index(target)]
        windows = sorted(m for m in groups if m < pair[0] and m not in excluded)[-2:] + list(pair)
    if (len(windows) != 4 or windows[-1]+4 > target or set(windows).intersection(excluded)
            or not set(windows + [target]) <= groups.keys()):
        raise ValueError("invalid windows")
    return windows + [target], excluded


def lane(groups, panel, target, hotel):
    months, excluded = schedule(groups, panel, target)
    banned = {x.line for k in excluded for x in groups[k]}
    batches = {role: [] for role in ROLES}
    fits = []
    for m, role in zip(months, ("diagnostic", "diagnostic", "practice", "practice", "target")):
        eligible, queries = b.split(groups, m)
        history = [k for k in sorted(groups) if k+4 <= m and k not in excluded]
        train = [x for x in eligible if x.hotel == hotel and x.line not in banned]
        if not train or train != [x for k in history for x in groups[k] if x.hotel == hotel]:
            raise ValueError("training membership")
        batch = [x for x in queries if x.hotel == hotel]
        weeks = [min((date.fromordinal(x.day).day-1)//7, 3) for x in batch]
        if any(weeks.count(w) < 10 for w in range(4)):
            raise ValueError("undersized week")
        fit_gap = b.start(m).toordinal() - max(x.settled for x in train)
        feedback_gap = None
        if role != "target":
            feedback_gap = b.start(target).toordinal() - max(x.settled for x in batch)
            if feedback_gap <= 0:
                raise ValueError("immature feedback")
        training, query = keys(train), keys(batch)
        batches["training"].append(training)
        batches[role].append(query)
        fits.append(dict(month=month(m), role=role, history=list(map(month, history)),
                         train=counts(training), query=counts(query), fit_gap_days=fit_gap,
                         feedback_gap_days=feedback_gap, train_query=overlap(training, query)))
    return fits, {role: union(parts) for role, parts in batches.items()}


def intersections(left, right):
    """All role pairs, including both directions of target vs history."""
    return {a + "/" + z: overlap(left[a], right[z]) for a, z in product(ROLES, repeat=2)}


def preflight(rounds, exposures, prior):
    """Return rejection reasons for (month, keys) rounds, all six history sets and prior keys."""
    reasons = []
    dates = [m for m, ids in rounds]
    if (len(dates) != 3 or dates != sorted(set(dates)) or not set(dates) <= set(b.PERIODS)
            or any(not all(ids) for m, ids in rounds)):
        reasons.append("invalid triple")
    if any(any(overlap(a, z)) for (_, a), (_, z) in combinations(rounds, 2)):
        reasons.append("shared targets")
    targets = union(ids for m, ids in rounds)
    if len(exposures) != len(PANELS)*len(ROLES[:-1]) or any(not all(ids) for ids in exposures):
        reasons.append("incomplete exposure inventory")
    elif any(any(overlap(targets, ids)) for ids in exposures):
        reasons.append("target exposed in fitting, diagnosis or practice")
    if not prior or not all(prior):
        reasons.append("missing prior exposure inventory")
    elif any(overlap(targets, prior)) or set(dates).intersection(PUBLISHED):
        reasons.append("prior development exposure")
    return reasons


def audit():
    groups = load()
    seen = set()
    for m, rows in groups.items():
        for x in rows:
            if (x.line in seen or not x.source or x.hotel not in (0, 1)
                    or not b.start(m).toordinal() <= x.day < b.start(m+1).toordinal()
                    or x.settled < x.day):
                raise ValueError("invalid booking metadata")
            seen.add(x.line)

    cases, roles, panels = {}, {}, {}
    for panel, triple in PANELS.items():
        for m, h in product(triple, (0, 1)):
            name = f"{panel}/{month(m)}/{b.HOTELS[h]}"
            cases[name], roles[name] = lane(groups, panel, m, h)
        panels[panel] = {r: union(v[r] for k, v in roles.items() if k.startswith(panel+"/"))
                         for r in ROLES}

    periods, targets = {}, {}
    if b.PERIODS != tuple(PUBLISHED):
        raise ValueError("published months changed")
    for m, published in PUBLISHED.items():
        train, rows = b.split(groups, m)
        if (len(train), len(rows)) != published:
            raise ValueError("BOOKING_TRIAL membership counts changed")
        ids = targets[m] = keys(rows)
        studies = ["BOOKING_TRIAL", "BOOKING_PROPERTY", "PORTFOLIO_TRIAL", "UPDATE_TRIAL", "EDITOR_TRIAL"]
        if m in b.PERIODS[::4]:
            studies.append("SYNTHESIS_TRIAL")
        panel = next((p for p, ms in PANELS.items() if m in ms), None)
        if panel == "old":
            studies.extend(["HOTEL_TRANSFER", "SCREEN_TRIAL"])
        if panel:
            studies.extend(["ROUTE_TRIAL", "HOTEL_COMPARE", "HOTEL_QWEN4"])
        periods[month(m)] = dict(**counts(ids), eligible_training=len(train), selected=panel,
                                 prior_studies=studies, fresh=not studies,
                                 exposure={p: {r: overlap(ids, v[r]) for r in ROLES}
                                           for p, v in panels.items()})

    # BOOKING_TRIAL alone evaluated the entire eligible development universe.
    prior = union(targets.values())
    history = [v[r] for v in panels.values() for r in ROLES[:-1]]
    rejected = {}
    for panel, triple in PANELS.items():
        reasons = preflight([(m, targets[m]) for m in triple], history, prior)
        if any(overlap(panels["old"]["target"], panels["extra"]["target"])):
            reasons.append("shared targets across panels")
        if any(any(f["train_query"]) for fits in cases.values() for f in fits):
            reasons.append("fit/query overlap")
        rejected[panel] = reasons

    selected = union(v["target"] for v in panels.values())
    used = union([selected, *history])
    return dict(archive=b.SOURCE, eligible=counts(prior), periods=periods,
                fresh_months=[m for m, v in periods.items() if v["fresh"]],
                unused_by_panels=[month(m) for m, ids in targets.items() if not any(overlap(ids, used))],
                unselected=counts(union(targets[m] for m in b.PERIODS if m not in OLD+EXTRA)),
                selected=counts(selected), prior_overlap=overlap(selected, prior),
                target_vs_history={r: overlap(selected, union(v[r] for v in panels.values()))
                                   for r in ROLES[:-1]},
                panels={p: {r: counts(ids) for r, ids in v.items()} for p, v in panels.items()},
                fits=cases, across_panels=intersections(panels["old"], panels["extra"]),
                pairs={a+" -> "+z: intersections(roles[a], roles[z])
                       for a, z in combinations(roles, 2)},
                unseen_blockers=rejected)


class AuditTests(unittest.TestCase):
    def test_reject_contamination_and_missing_evidence(self):
        rounds = [(m, ({i}, {str(i)})) for i, m in enumerate(OLD)]
        other = ({99}, {"other"})
        history = [other]*6
        self.assertEqual(preflight(rounds, history, other), ["prior development exposure"])
        for leak in [({0}, {"alias"}), ({100}, {"0"})]:
            self.assertIn("prior development exposure", preflight(rounds, history, leak))
            self.assertIn("target exposed in fitting, diagnosis or practice",
                          preflight(rounds, history[:-1]+[leak], other))
            repeated = rounds[:2] + [(OLD[-1], leak)]
            self.assertIn("shared targets", preflight(repeated, history, other))
        self.assertIn("incomplete exposure inventory", preflight(rounds, [], other))
        self.assertIn("missing prior exposure inventory", preflight(rounds, history, None))
        for invalid in (rounds[:2], rounds[::-1], rounds[:2] + [(OLD[2]+3, other)]):
            self.assertIn("invalid triple", preflight(invalid, history, other))

    def test_strict_cutoffs(self):
        target = OLD[0]
        groups = {}
        for m in range(target-11, OLD[-1]+1):
            first = b.start(m).toordinal()
            groups[m] = [Row(m*40+i, str(m), first+i//10*7, first+25, 0) for i in range(40)]
        fits, _ = lane(groups, "old", target, 0)
        self.assertEqual(fits[0]["query"]["duplicate_excess"], 39)
        for m, cutoff, error in [(target-11, target-7, "immature training"),
                                 (target-4, target, "immature feedback")]:
            original = groups[m][0]
            groups[m][0] = original._replace(settled=b.start(cutoff).toordinal())
            with self.assertRaisesRegex(ValueError, error):
                lane(groups, "old", target, 0)
            groups[m][0] = original

    def test_development_archive(self):
        report = audit()
        expected = [
            ("old", "2016-10", "03 04 05 06", (1490, 1295), (881, 815), 25354),
            ("old", "2017-01", "06 07 08 09", (2043, 1721), (1274, 1142), 31725),
            ("old", "2017-04", "08 09 11 12", (1280, 1143), (586, 574), 36136),
            ("extra", "2017-02", "04 05 06 07", (1737, 1416), (1146, 1010), 31725),
            ("extra", "2017-05", "06 07 08 09", (1536, 1373), (683, 653), 36136),
            ("extra", "2017-06", "08 09 11 12", (892, 844), (554, 534), 36136),
        ]
        self.assertEqual(len(report["fits"]), 12)
        for panel, target, windows, city, resort, train in expected:
            total = 0
            for hotel, (n, distinct) in zip(("City Hotel", "Resort Hotel"), (city, resort)):
                fits = report["fits"][f"{panel}/{target}/{hotel}"]
                dates = ["2016-"+w for w in windows.split()] + [target]
                self.assertEqual([f["month"] for f in fits], dates)
                self.assertEqual(fits[-1]["query"],
                                 dict(lines=n, sources=distinct, duplicate_excess=n-distinct))
                self.assertTrue(all(f["fit_gap_days"] > 0 and f["train_query"] == [0, 0] for f in fits))
                self.assertTrue(all(f["feedback_gap_days"] > 0 for f in fits[:-1]))
                total += fits[-1]["train"]["lines"]
            self.assertEqual(total, train)
        self.assertEqual(report["prior_overlap"], [14102, 12520])
        self.assertEqual(report["target_vs_history"], {r: [0, 0] for r in ROLES[:-1]})
        self.assertEqual(report["unselected"]["lines"], 8994)
        self.assertEqual(report["selected"]["duplicate_excess"], 1582)
        self.assertEqual(report["unused_by_panels"], ["2017-03"])
        self.assertEqual(report["fresh_months"], [])
        self.assertEqual(report["unseen_blockers"], {k: ["prior development exposure"] for k in PANELS})
        self.assertEqual(report["across_panels"]["practice/practice"], [10624, 9110])
        for pair in report["pairs"].values():
            self.assertTrue(all(v == [0, 0] for k, v in pair.items() if "target" in k))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-unseen", action="store_true")
    args = parser.parse_args()
    report = audit()
    print(json.dumps(report["unseen_blockers"] if args.require_unseen else report, indent=2))
    if args.require_unseen and any(report["unseen_blockers"].values()):
        raise SystemExit(1)
