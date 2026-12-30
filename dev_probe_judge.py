"""Independent, development-only FinQA evidence probe judge."""
import hashlib
import json
from pathlib import Path
import sys


SCOPES = {"available_total", "none", "single", "pair", "dense_context", "dense"}
ACTIONS = {"adaptive", "keep", "lead", "total", "lexical", "adjacent"}


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def reject_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def require_keys(obj, keys, name):
    if not isinstance(obj, dict) or obj.keys() != keys:
        raise ValueError(f"invalid {name} fields")


def strings(items):
    return isinstance(items, list) and all(isinstance(item, str) for item in items)


def evidence(row):
    if not isinstance(row, dict) or not isinstance(row.get("qa"), dict):
        raise ValueError("invalid FinQA row")
    before, after, table = row.get("pre_text"), row.get("post_text"), row.get("table")
    if not (strings(before) and strings(after) and isinstance(table, list)
            and all(strings(cells) for cells in table)):
        raise ValueError("invalid passages")
    allowed = {f"text_{i}" for i in range(len(before) + len(after))}
    allowed.update(f"table_{i}" for i in range(len(table)))
    labels = row["qa"].get("gold_inds")
    if not isinstance(labels, dict) or not labels or not labels.keys() <= allowed:
        raise ValueError("invalid evidence labels")
    return set(labels), allowed


def score(row, plan, policies):
    require_keys(plan, {"scope", "paths", "submitted"}, "plan")
    scope, paths = plan["scope"], plan["paths"]
    if not isinstance(scope, str) or scope not in SCOPES:
        raise ValueError("invalid scope")
    require_keys(paths, ACTIONS, "action")
    prefix = paths["keep"]
    if not strings(prefix) or len(prefix) > 5:
        raise ValueError("invalid baseline")

    gold, allowed = evidence(row)
    hits = {}
    for action, ranked in paths.items():
        if (not strings(ranked) or len(ranked) > len(prefix) + 1
                or ranked[:len(prefix)] != prefix):
            raise ValueError("invalid ranking, changed prefix or probe budget exceeded")
        ids = set(ranked)
        if len(ids) != len(ranked) or not ids <= allowed:
            raise ValueError("duplicate or unknown evidence ID")
        hits[action] = int(gold <= ids)

    # Compare ordered lists, not hits: distinct rankings can earn the same score.
    assigned = [policy[scope] for policy in policies]
    if plan["submitted"] != [paths[action] for action in assigned]:
        raise ValueError("submission does not match assigned paths")
    return {"scope": scope, "arms": [hits[action] for action in assigned], "hits": hits}


def judge(dataset, pin, submission):
    if hashlib.sha256(dataset).hexdigest() != pin:
        raise ValueError("dataset fingerprint mismatch")
    packet = decode(submission)
    require_keys(packet, {"indices", "plans", "policies"}, "submission")
    policies = packet["policies"]
    if not isinstance(policies, list) or len(policies) != 3:
        raise ValueError("expected three policies")
    for policy in policies:
        require_keys(policy, SCOPES, "policy")
        if any(not isinstance(a, str) or a not in ACTIONS for a in policy.values()):
            raise ValueError("invalid policy action")

    indices, plans = packet["indices"], packet["plans"]
    if (not isinstance(indices, list) or not indices or not isinstance(plans, list)
            or len(indices) != len(plans)):
        raise ValueError("expected one plan per index in a nonempty panel")
    corpus = decode(dataset)
    if not isinstance(corpus, list):
        raise ValueError("expected FinQA array")
    if (any(type(i) is not int or not 0 <= i < len(corpus) for i in indices)
            or len(set(indices)) != len(indices)):
        raise ValueError("invalid or duplicate index")
    rows = [score(corpus[i], plan, policies) for i, plan in zip(indices, plans, strict=True)]
    return {"submission": hashlib.sha256(submission).hexdigest(), "rows": rows}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 -I dev_probe_judge.py DATASET_PATH SHA256")
    try:
        receipt = judge(Path(sys.argv[1]).read_bytes(), sys.argv[2], sys.stdin.buffer.read())
    except (OSError, ValueError, RecursionError) as error:
        sys.exit(f"dev_probe_judge: {error}")
    print(json.dumps(receipt, separators=(",", ":")))
