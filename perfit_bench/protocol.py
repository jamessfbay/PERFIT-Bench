"""Frozen evaluation policy. Model outputs never supply their own labels or scores."""
from hashlib import sha256
import json
from pathlib import Path

from . import scoring


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def evaluator_id():
    # Upgrades require a new suite; no accidental comparisons across scoring rules.
    return digest({name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                   for name in ("protocol.py", "scoring.py")})


def ordered(rows, fields, name):
    index = scoring._index(rows, fields, name)
    return [index[key] for key in sorted(index)]


def submission(rows, decisions):
    fields = {"id", "ranked"}
    if decisions:
        fields.add("action")
    return ordered(rows, fields, "submission")


def prepare(cases, baseline, tasks=None, *, trials=1, max_extra=1):
    if type(trials) is not int or trials < 1 or type(max_extra) is not int or max_extra < 0:
        raise ValueError("Expected positive trials and nonnegative max_extra")
    roster = ordered(cases, {"id", "available", "required", "initial", "groups"}, "cases")
    decisions = None
    if tasks is not None:
        decisions = ordered(tasks, {"id", "query", "documents", "actions", "expected"}, "tasks")
        if [t["id"] for t in decisions] != [c["id"] for c in roster]:
            raise ValueError("Tasks must match cases")
        for task, case in zip(decisions, roster):
            choices = scoring._strings(task["actions"], "actions")
            docs = task["documents"]
            if (not isinstance(task["expected"], str) or task["expected"] not in choices
                    or not isinstance(task["query"], str) or not task["query"].strip()
                    or not isinstance(docs, dict) or not all(isinstance(v, str) for v in docs.values())
                    or not isinstance(case["available"], list)
                    or sorted(docs) != sorted(scoring._strings(case["available"], "available"))):
                raise ValueError("Invalid task, expected action or document set")
    suite = dict(schema="perfit-suite/v1", evaluator=evaluator_id(), cases=roster,
                 baseline=submission(baseline, decisions is not None), tasks=decisions,
                 trials=trials, max_extra=max_extra)
    control = grade(suite, suite["baseline"])
    if "case_budget" in control["blockers"]:
        raise ValueError("Baseline exceeds per-case evidence cap")
    return suite


def public_rows(suite):
    for i, case in enumerate(suite["cases"]):
        row = {k: case[k] for k in ("id", "available", "initial")}
        row["max_extra"] = suite["max_extra"]
        if suite["tasks"] is not None:
            task = suite["tasks"][i]
            row.update({k: task[k] for k in ("query", "documents", "actions")})
        yield row


def grade(suite, candidate):
    """Score canonical, ID-ordered submissions. Evidence gates always apply."""
    cases, baseline = suite["cases"], suite["baseline"]
    if [row["id"] for row in candidate] != [case["id"] for case in cases]:
        raise ValueError("Submission roster mismatch")

    def evidence(rows):
        return (dict(id=row["id"], ranked=row["ranked"]) for row in rows)

    report = scoring.evaluate(cases, evidence(baseline), evidence(candidate))
    blockers = list(report["blockers"])
    if any(len(row["ranked"]) - len(case["initial"]) > suite["max_extra"]
           for row, case in zip(candidate, cases)):
        blockers.append("case_budget")
    result = dict(schema="perfit-review/v1", evidence=report, production_authorized=False)
    if suite["tasks"] is not None:
        # A correct action with incomplete evidence cannot count as a success.
        counts = {"baseline": 0, "candidate": 0}
        fixed, lost, wrong = [], [], []
        for case, task, old, new in zip(cases, suite["tasks"], baseline, candidate, strict=True):
            outcomes = []
            for name, run in (("baseline", old), ("candidate", new)):
                if run["action"] not in task["actions"]:
                    raise ValueError("Unknown action")
                right = run["action"] == task["expected"]
                if not right and name == "candidate":
                    wrong.append(case["id"])
                ok = right and set(case["required"]).issubset(run["ranked"])
                counts[name] += ok
                outcomes.append(ok)
            if outcomes[0] != outcomes[1]:
                (fixed if outcomes[1] else lost).append(case["id"])
        result["decisions"] = dict(**counts, fixed=fixed, lost=lost, wrong_actions=wrong)
        # Flat coverage is acceptable only for a gain in grounded decisions.
        if counts["candidate"] > counts["baseline"]:
            if "no_gain" in blockers:
                blockers.remove("no_gain")
        else:
            blockers.append("no_decision_gain")
        if lost:
            blockers.append("lost_decisions")
        if wrong:
            blockers.append("wrong_actions")
    result.update(blockers=blockers, status="hold" if blockers else "needs_blind_review")
    return result
