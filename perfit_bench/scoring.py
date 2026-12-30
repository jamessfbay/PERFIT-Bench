"""Paired, all-required evidence coverage on a fixed case roster."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass


def _strings(values, field, *, allow_empty=False):
    if (not isinstance(values, list) or (not values and not allow_empty)
            or not all(isinstance(v, str) and v.strip() for v in values)
            or len(set(values)) != len(values)):
        raise ValueError(f"{field}: expected a list of distinct non-blank strings")
    return set(values)


def _index(records, fields, name):
    result = {}
    for line, row in enumerate(records, 1):
        if not isinstance(row, Mapping) or set(row) != fields:
            raise ValueError(f"{name} record {line}: expected {sorted(fields)}")
        key = row["id"]
        if not isinstance(key, str) or not key.strip() or key in result:
            raise ValueError(f"{name} record {line}: duplicate or invalid id")
        result[key] = row
    if not result:
        raise ValueError(f"No {name} records")
    return result


@dataclass
class _Counts:
    n: int = 0
    baseline: int = 0
    candidate: int = 0
    fixed: int = 0
    lost: int = 0
    baseline_extra: int = 0
    candidate_extra: int = 0

    def observe(self, before, after, old_cost, new_cost):
        self.n += 1
        self.baseline += before
        self.candidate += after
        self.fixed += after and not before
        self.lost += before and not after
        self.baseline_extra += old_cost
        self.candidate_extra += new_cost

    def report(self):
        errors = self.n - self.baseline
        return dict(vars(self), baseline_rate=self.baseline / self.n,
                    candidate_rate=self.candidate / self.n,
                    error_reduction=(self.fixed - self.lost) / errors if errors else None)


def evaluate(cases: Iterable[Mapping], baseline: Iterable[Mapping],
             candidate: Iterable[Mapping]) -> dict:
    """Validate full predictions against trusted cases, then compute paired metrics."""
    roster = _index(cases, {"id", "available", "required", "initial", "groups"}, "cases")
    old = _index(baseline, {"id", "ranked"}, "baseline")
    new = _index(candidate, {"id", "ranked"}, "candidate")
    if old.keys() != roster.keys() or new.keys() != roster.keys():
        raise ValueError("Both prediction rosters must exactly match the cases")

    total = _Counts()
    groups = {}
    changes = {"fixed": [], "lost": [], "invalid_reference": []}
    for key in sorted(roster):
        case = roster[key]
        available = _strings(case["available"], "available")
        required = _strings(case["required"], "required")
        initial = _strings(case["initial"], "initial", allow_empty=True)
        tags = _strings(case["groups"], "groups", allow_empty=True)
        if not required <= available:
            # Unresolvable labels stay in the denominator, never silently drop a case.
            changes["invalid_reference"].append(key)
        rankings = []
        for label, run in (("baseline", old), ("candidate", new)):
            ranked = run[key]["ranked"]
            ids = _strings(ranked, label, allow_empty=True)
            if not ids <= available or ranked[:len(initial)] != case["initial"]:
                raise ValueError(f"{label} {key}: unknown ID or changed initial ranking")
            rankings.append(ids)
        a, b = rankings
        before, after = required <= a, required <= b
        if before != after:
            changes["fixed" if after else "lost"].append(key)
        total.observe(before, after, len(a) - len(initial), len(b) - len(initial))
        for tag in tags:
            groups.setdefault(tag, _Counts()).observe(
                before, after, len(a) - len(initial), len(b) - len(initial))

    blockers = []
    if total.candidate <= total.baseline:
        blockers.append("no_gain")
    if total.lost:
        blockers.append("lost_cases")
    if total.candidate_extra > total.baseline_extra:
        blockers.append("more_cost")
    if changes["invalid_reference"]:
        blockers.append("invalid_reference")
    blockers.extend("regression:" + tag for tag, stats in sorted(groups.items())
                    if stats.candidate < stats.baseline)
    return dict(schema="perfit-bench/v1", overall=total.report(),
                groups={tag: stats.report() for tag, stats in sorted(groups.items())},
                changes=changes, blockers=blockers,
                status="hold" if blockers else "needs_blind_review",
                production_authorized=False)
