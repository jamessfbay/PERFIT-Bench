"""Synthetic shipping demo: consume only the evaluator's public JSONL export."""
import json
import sys


def predict(task):
    ranked = list(task["initial"])
    evidence = [key for key, text in task["documents"].items()
                if key not in ranked and "hold" in text.casefold()]
    ranked.extend(evidence[:task["max_extra"]])
    blocked = any(task["documents"][key].casefold().endswith(": active hold") for key in ranked)
    return {"id": task["id"], "ranked": ranked, "action": "escalate" if blocked else "monitor"}


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(predict(json.loads(line))))
