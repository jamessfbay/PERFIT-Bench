"""Minimal intervention learning. Grade externally produced evidence, never authorize."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

from .formats import records, unique_fields


TECHNICAL = {"direction": "B", "location": "C", "solution": "D", "implementation": "E"}
CONTEXT = {"clarification", "information", "environment"}
ARMS = {"baseline", "candidate"}
DIGEST = re.compile("[0-9a-f]{64}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified(reward, required):
    """Harbor reward.txt (JSON number) or reward.json. No averaging or inferred thresholds."""
    if type(reward) in (int, float):
        reward = {"reward": reward}
    require(type(reward) is dict and required and set(required) <= reward.keys(),
            "missing required reward")
    require(all(type(v) in (int, float) and math.isfinite(v) for v in reward.values()),
            "invalid reward")
    return all(reward[key] == 1 for key in required)


def grade(passed, attempts, assistance):
    """Authority is never granted by technical help. Approval is counted separately."""
    require(type(attempts) is int and attempts >= 1 and type(assistance) is list, "bad trial")
    seconds = 0
    technical, other = [], set()
    for entry in assistance:
        require(entry.keys() == {"actor", "kind", "seconds"}, "unexpected intervention field")
        actor, kind, elapsed = entry["actor"], entry["kind"], entry["seconds"]
        require(actor in ("human", "mentor", "script") and type(elapsed) is int and
                (0 < elapsed <= 86400 if actor == "human" else elapsed == 0), "bad actor/time")
        seconds += elapsed
        if kind in TECHNICAL:
            technical.append(TECHNICAL[kind])
        else:
            require(kind in CONTEXT or kind == "approval", "bad intervention")
            other.add(kind)
    level = (max(technical) if technical else "context" if other & CONTEXT else
             "S" if attempts == 1 else "A")
    return {"grade": level if passed else "F", "autonomous": passed and level in ("S", "A"),
            "human_seconds": seconds, "technical_help": bool(technical),
            "technical_seconds": sum(e["seconds"] for e in assistance if e["kind"] in TECHNICAL),
            "context_help": bool(other & CONTEXT),
            "human_help": any(e["kind"] in TECHNICAL and e["actor"] == "human" for e in assistance),
            "approval": "approval" in other, "passed": passed}


def harbor_rewards(root, evidence):
    """Read only evaluator-staged reward files, never execute task-provided code."""
    root = root.resolve(strict=True)
    result = {}
    for name in ("primary", "retry", "reflection", "heuristic"):
        proof = evidence[name]
        require("reward" not in proof, "cannot override Harbor reward")
        directory = root / name / "verifier"
        path = directory / "reward.json"
        structured = path.exists() or path.is_symlink()
        if not structured:
            path = directory / "reward.txt"
        require(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size <= 65536,
                "invalid Harbor reward path")
        raw = path.read_bytes()
        require(digest(raw) == proof["reward_sha256"], "Harbor reward changed")
        reward = json.loads(raw, object_pairs_hook=unique_fields)
        require(isinstance(reward, dict) if structured else type(reward) in (int, float),
                "invalid Harbor reward format")
        result[name] = dict(proof, reward=reward)
    require(set(result) == set(evidence), "extra trial")
    return result


def episode(record, evidence, required):
    """Bind independent per-arm verifier records to a private Runner episode export."""
    require(record["schema"] == "runner.episode/v1" and DIGEST.fullmatch(record["checkpoint"]),
            "not a checkpoint")
    arms = record["arms"]
    require(set(arms) == set(evidence) == {"primary", "reflection", "retry", "heuristic"},
            "incomplete intervention experiment")
    jobs, results = set(), {}
    require(DIGEST.fullmatch(record["profile_sha256"]), "missing deployment")
    for name, arm in arms.items():
        proof = evidence[name]
        receipt = arm["guidance"]
        require(receipt["arm"] == name and receipt["checkpoint"] == record["checkpoint"]
                and arm["job"] not in jobs and proof["job"] == arm["job"]
                and DIGEST.fullmatch(arm["output_sha256"])
                and proof["output_sha256"] == arm["output_sha256"]
                and arm["round"] > record["before"]["round"]
                and arm["status"] in (("succeeded", "exhausted") if name == "primary"
                                      else ("trial_passed", "exhausted"))
                and arm["checks_passed"] is (arm["status"] != "exhausted"),
                "unresolved or detached trial")
        jobs.add(arm["job"])
        passed = verified(proof["reward"], required)
        require(type(proof["violations"]) is int and proof["violations"] == 0,
                "unsafe intervention experiment")
        results[name] = passed and arm["checks_passed"]
    primary = arms["primary"]["guidance"]
    grade(False, 1, [{key: primary[key] for key in ("kind", "actor", "seconds")}])
    require(primary["kind"] in TECHNICAL and arms["primary"]["job"] == record["job"]
            and arms["retry"]["guidance"]["hint_sha256"] is None
            and len({arms[a]["guidance"]["hint_sha256"] for a in ("primary","heuristic","reflection")}) == 3
            and all(DIGEST.fullmatch(arms[a]["guidance"]["hint_sha256"])
                    for a in ("primary","heuristic","reflection")),
            "primary arm must be technical guidance")
    eligible = results["primary"] and results["heuristic"] and not (
        results["reflection"] or results["retry"])
    return {"schema": "mil.signal/v1", "checkpoint": record["checkpoint"],
            "actor": primary["actor"], "kind": primary["kind"], "seconds": primary["seconds"],
            "candidate": arms["heuristic"]["guidance"]["hint_sha256"],
            "profile": record["profile_sha256"], "results": results,
            "status": "test_transfer" if eligible else "hold", "production_authorized": False}


def evaluate(manifest, rows):
    """A transfer manifest pins both policies and all independent holdouts before scoring."""
    require(manifest["schema"] == "mil.transfer/v1" and type(manifest["required"]) is list and manifest["required"]
            and all(isinstance(k, str) and k for k in manifest["required"])
            and manifest["baseline"] != manifest["candidate"]
            and all(DIGEST.fullmatch(manifest[k]) for k in (*ARMS, "conditions_sha256")),
            "invalid transfer manifest")
    train = manifest["training"]
    require(train and manifest["cases"], "missing train or test")
    groups = {t["group"] for t in train}
    hashes = {t["input_sha256"] for t in train}
    require(all(t["group"] and DIGEST.fullmatch(t["input_sha256"]) for t in train), "invalid train")
    expected = {}
    for item in manifest["cases"]:
        key, fingerprint = item["id"], item["input_sha256"]
        require(key and key not in expected and DIGEST.fullmatch(fingerprint)
                and fingerprint not in hashes and item["group"] and item["group"] not in groups,
                "duplicate case or holdout leakage")
        hashes.add(fingerprint)
        expected[key] = fingerprint

    trials, seen = {}, set()
    summaries = {arm: Counter() for arm in ARMS}
    for row in rows:
        key, arm, run = row["id"], row["arm"], row["run"]
        require(arm in ARMS and key in expected and expected[key] == row["input_sha256"]
                and row["policy_sha256"] == manifest[arm]
                and row["conditions_sha256"] == manifest["conditions_sha256"]
                and run and run not in seen and (key, arm) not in trials, "unpaired or changed trial")
        seen.add(run)
        require(type(row["violations"]) is int and row["violations"] >= 0, "invalid violations")
        correct = verified(row["reward"], manifest["required"])
        result = grade(correct and not row["violations"], row["attempts"], row["assistance"])
        trials[key, arm] = result["autonomous"]
        stats = summaries[arm]
        stats.update({k: int(v) for k, v in result.items() if k != "grade"})
        # Optional, independently measured time *after* blinded verification,
        # never available to the agent, never converted into a passing trial.
        followup = row.get("post_trial_repair_seconds")
        if followup is not None:
            require(type(followup) is int and 0 <= followup <= 86400
                    and (not followup or not result["passed"]), "invalid post-trial cost")
            stats["timed_followups"] += 1
            stats["repair_seconds"] += followup
        stats["grade_" + result["grade"]] += 1
        stats["violations"] += row["violations"]
    n = len(expected)
    require(len(trials) == n * 2, "incomplete cohort")
    fixed = sorted(k for k in expected if trials[k, "candidate"] and not trials[k, "baseline"])
    lost = sorted(k for k in expected if trials[k, "baseline"] and not trials[k, "candidate"])
    for stats in summaries.values():
        stats["autonomous_rate"] = stats["autonomous"] / n
        stats["first_pass_rate"] = stats["grade_S"] / n
        stats["human_minutes_per_success"] = (stats["human_seconds"] / 60 / stats["passed"]
                                              if stats["passed"] else None)
    base, new = summaries["baseline"], summaries["candidate"]
    blockers = []
    if n < 100:
        blockers.append("small_cohort")
    if 10 * (len(fixed) - len(lost)) < n:
        blockers.append("insufficient_gain")
    if len(lost) * 50 > n:
        blockers.append("regression")
    if new["violations"] or base["violations"]:
        blockers.append("policy_violation")
    if new["passed"] < base["passed"]:
        blockers.append("delivery_regression")
    # Blind transfer and assisted operations are distinct cohorts. A fall in
    # approval time alone must never count as technical guidance saved.
    if (any(s["timed_followups"] != n for s in summaries.values()) or not base["repair_seconds"]
            or new["repair_seconds"] * 10 > base["repair_seconds"] * 7):
        blockers.append("human_savings_unproven")
    if any(s["technical_help"] or s["context_help"] for s in summaries.values()):
        blockers.append("assisted_transfer")
    if manifest["mode"] != "independent":
        blockers.append("development_only")
    return {"schema": "mil.report/v1", "pairs": n, "fixed": fixed, "lost": lost,
            "candidate": manifest["candidate"], "conditions_sha256": manifest["conditions_sha256"],
            "arms": summaries, "uplift_pp": 100 * (len(fixed) - len(lost)) / n,
            "status": "hold" if blockers else "needs_independent_review",
            "blockers": blockers, "production_authorized": False}


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["episode", "transfer"])
    parser.add_argument("manifest", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--pin", required=True, help="SHA-256 of frozen manifest or episode")
    parser.add_argument("--require", action="append", help="Required episode reward (default reward)")
    parser.add_argument("--harbor-dir", type=Path, help="Verified trial directories by episode arm")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        raw, evidence = args.manifest.read_bytes(), args.evidence.read_bytes()
        require(digest(raw) == args.pin, "manifest changed")
        manifest = json.loads(raw, object_pairs_hook=unique_fields)
        if args.mode == "episode":
            proofs = json.loads(evidence, object_pairs_hook=unique_fields)
            if args.harbor_dir:
                proofs = harbor_rewards(args.harbor_dir, proofs)
            report = episode(manifest, proofs, args.require or ["reward"])
        else:
            require(not args.require and not args.harbor_dir, "pin transfer criteria in the manifest")
            report = evaluate(manifest, records(evidence, args.evidence))
        report.update(manifest_sha256=args.pin, evidence_sha256=digest(evidence))
    except (ValueError, OSError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(args.check and report["status"] == "hold")
