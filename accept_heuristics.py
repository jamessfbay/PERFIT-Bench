"""Standalone scorer. Run with python -I; no imports from the candidate."""
from pathlib import Path
import hashlib
import json
import re
import sys


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def features(row):
    body = " ".join(json.dumps([row["pre_text"], row["post_text"], row["table"]],
                                ensure_ascii=False).casefold().split())
    return {("page", sha(body.encode())), ("file", row["filename"]),
            ("query", " ".join(row["qa"]["question"].casefold().split()))}


def grade(before, after, gold, valid):
    if (not gold or not isinstance(after, list) or after[:len(before)] != before or
            len(before) > 5 or len(after) > len(before)+1 or
            len(set(after)) != len(after) or not set(after) <= valid):
        raise ValueError("Invalid budget, source or ranking")
    return gold.issubset(after)


STOP = set("what from that were much have with which this between percent percentage change year years does than company amount".split())


def terms(text):
    return {s.lower() for s in re.findall(r"[^\W_]+", text) if len(s.lower().encode()) >= 4} - STOP


def check_routes(row, pred, policy, legacy):
    """Independent reference calculation; acts on public input, never gold."""
    initial = pred["numeric"]
    pre = row["pre_text"]
    docs = {f"text_{i}": s for i, s in enumerate(pre + row["post_text"])}
    docs.update({f"table_{i}": " ".join(r) for i, r in enumerate(row["table"])})
    hits = {int(k[6:]) for k in initial if k.startswith("table_") and k != "table_0"}
    words = terms(row["qa"]["question"])
    covered = set().union(*(terms(docs[k]) for k in initial))
    absent = words - covered
    lead = f"text_{len(pre)-1}" if pre and pre[-1].strip() else None
    if lead in initial:
        lead = None
    options = dict(lead=lead, keep=None, total=None, adjacent=None, lexical=None)
    best = 0
    for key, text in docs.items():
        if key in initial or not text.strip():
            continue
        tokens = terms(text)
        score = 3 * len(tokens & absent) + len(tokens & words)
        if score > best:
            options["lexical"], best = key, score
        if key.startswith("table_") and key != "table_0":
            if "total" in tokens and not options["total"]:
                options["total"] = key
            if not options["adjacent"] and any(abs(i-int(key[6:])) == 1 for i in hits):
                options["adjacent"] = key
    if "total" in absent and options["total"]:
        group, adaptive = "total", "total"
    elif hits and lead:
        group, adaptive = ("row_heavy" if len(hits) >= 3 else "mixed"), "lead"
    elif any(s.isascii() and s.isdigit() and len(s) == 4 and 1900 <= int(s) <= 2099 for s in absent):
        group, adaptive = "year", "lexical"
    else:
        group, adaptive = ("row" if hits else "prose"), "keep"
    ratio = bool(re.search(r"(?<![a-z])(?:percent|percentage|portion|proportion|ratio|fraction)(?![a-z])|%",
                           row["qa"]["question"].lower()))
    score = int(len(hits) <= 1 or len(hits) == 5) + int(ratio) + int(len(absent) >= 2)
    score += int(bool(ratio and options["total"]))
    if pred["gap_score"] != score or policy["version"] != 2:
        raise ValueError("Unverified gap score or policy")
    if options["total"]:
        scope = "available_total"
    elif len(hits) < 3:
        scope = ["none", "single", "pair"][len(hits)]
    else:
        scope = "dense_context" if lead else "dense"
    for name, action in [("portfolio", policy["routes"][scope]), ("legacy", legacy[group]),
                         ("adjacent", "adjacent"), ("adaptive", adaptive)]:
        extra = options[action]
        if pred[name] != initial + ([extra] if extra else []):
            raise ValueError(f"Unverified {name} action for {row['id']}")
    return adaptive != "keep"


def acceptance(report):
    reasons = []
    for key in ("all", "table", "text", "table+text", "other_issuers"):
        item = report.get(key)
        if not item or not item["n"]:
            reasons.append("missing:" + key)
        elif item["portfolio"] < max(item["numeric"], item["adjacent"], item["legacy"]):
            reasons.append("regression:" + key)
    if report["all"]["portfolio"] <= report["all"]["adjacent"]:
        reasons.append("no_gain_over_fixed")
    if report["all"]["extra"] > report["all"]["adjacent_extra"]:
        reasons.append("more_cost_than_fixed")
    if report["all"]["invalid_labels"]:
        reasons.append("unresolved_source_labels")
    return reasons


def evaluate(root, lock, predictions):
    if sha(Path(__file__).read_bytes()) != lock["scorer"]:
        raise ValueError("Evaluator changed")
    data = {}
    for split, expected in lock["datasets"].items():
        raw = (root / f"data/finqa-{split}.json").read_bytes()
        if sha(raw) != expected:
            raise ValueError("Dataset changed")
        data[split] = json.loads(raw)
    known = data["dev"] + data["test"]
    excluded = {f for r in known for f in features(r)}
    issuers = {r["id"].split("/")[0] for r in known}
    rows = [r for r in data["train"] if features(r).isdisjoint(excluded)]
    if len(rows) != 6223 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Stress roster changed")
    ranks = [[r["id"], r["numeric"]] for r in predictions]
    if sha(json.dumps(ranks, separators=(",", ":")).encode()) != lock["ranks"]:
        raise ValueError("Baseline changed")
    report = {}
    diagnostics = {name: dict(tp=0, fp=0, tn=0, fn=0) for name in ("previous", "candidate")}
    for row, pred in zip(rows, predictions, strict=True):
        if row["id"] != pred["id"]:
            raise ValueError("Wrong case")
        old_flag = check_routes(row, pred, lock["candidate"]["policy"], lock["legacy"])
        valid = {f"text_{i}" for i in range(len(row["pre_text"])+len(row["post_text"]))}
        valid.update(f"table_{i}" for i in range(len(row["table"])))
        gold = set(row["qa"]["gold_inds"])
        before = pred["numeric"]
        outcomes = {k:grade(before, pred[k], gold, valid) for k in ("numeric","adjacent","portfolio","adaptive","legacy")}
        for label, flag in [("previous", old_flag), ("candidate", pred["gap_score"] >= lock["candidate"]["threshold"])]:
            correct = flag == (not outcomes["numeric"])
            diagnostics[label][("t" if correct else "f") + ("p" if flag else "n")] += 1
        groups = ["all", "+".join(sorted({g.split("_")[0] for g in gold}))]
        if row["id"].split("/")[0] not in issuers:
            groups.append("other_issuers")
        for group in groups:
            stat = report.setdefault(group, dict.fromkeys(
                [*outcomes, "n","extra","adjacent_extra","adaptive_extra","legacy_extra","invalid_labels",
                 "rescued_vs_legacy","lost_vs_legacy",
                 "rescued_vs_fixed","lost_vs_fixed","broken"], 0))
            stat["n"] += 1
            for k, success in outcomes.items():
                stat[k] += success
            stat["invalid_labels"] += not gold <= valid
            stat["extra"] += len(pred["portfolio"]) - len(before)
            for arm in ("adjacent", "adaptive", "legacy"):
                stat[arm + "_extra"] += len(pred[arm]) - len(before)
            stat["rescued_vs_legacy"] += outcomes["portfolio"] and not outcomes["legacy"]
            stat["lost_vs_legacy"] += not outcomes["portfolio"] and outcomes["legacy"]
            stat["broken"] += outcomes["numeric"] and not outcomes["portfolio"]
            stat["rescued_vs_fixed"] += outcomes["portfolio"] and not outcomes["adjacent"]
            stat["lost_vs_fixed"] += not outcomes["portfolio"] and outcomes["adjacent"]
    reasons = acceptance(report)
    for stats in diagnostics.values():
        stats["precision"] = stats["tp"] / max(1, stats["tp"] + stats["fp"])
        stats["recall"] = stats["tp"] / max(1, stats["tp"] + stats["fn"])
    if any(diagnostics["candidate"][k] < diagnostics["previous"][k] for k in ("precision", "recall")):
        reasons.append("gap_detector_regression")
    return dict(slices=report, detection=diagnostics, blockers=reasons, status="hold" if reasons else "needs_blind_review",
                production_authorized=False, predictions=canonical(predictions), manifest=canonical(lock))


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    lock = json.loads(Path(sys.argv[1]).read_text())
    if canonical(lock) != sys.argv[2]:
        raise ValueError("Wrong manifest")
    result = evaluate(root, lock, json.loads(Path(sys.argv[3]).read_text()))
    print(json.dumps(result))
    if "--require-pass" in sys.argv and result["blockers"]:
        sys.exit(2)
