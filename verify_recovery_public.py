"""Parity check against frozen, locally retained V2/V3 outputs. No engines required."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from numeric_reports import ROOT, stress
from perfit_bench import evaluate
from perfit_bench import suite


def load(path, digest=None):
    value = json.loads((ROOT / "results" / path).read_bytes())
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    if digest and sha256(canonical).hexdigest() != digest:
        raise ValueError(f"Artifact mismatch: {path}")
    return value


def main():
    report = load("recovery-v3/comparison.json")
    snapshot = load("recovery-v3/freeze.json", report["freeze"])
    candidate = load("recovery-v3/predictions.json", report["predictions"])
    receipt = load("heuristics-v2/phase6.json", snapshot["v2"])
    ref = receipt["predictions"]
    reference = load(f"heuristics-v2/predictions-{ref}.json", ref)
    cases, baseline = [], []
    for row, prior in zip(stress(), reference, strict=True):
        if row["id"] != prior["id"]:
            raise ValueError("Roster drift")
        required = list(row["qa"]["gold_inds"])
        group = "+".join(sorted({key.split("_")[0] for key in required}))
        available = [f"text_{i}" for i in range(len(row["pre_text"]) + len(row["post_text"]))]
        available += [f"table_{i}" for i in range(len(row["table"]))]
        cases.append(dict(id=row["id"], available=available, required=required,
                          initial=prior["numeric"], groups=[group]))
        baseline.append(dict(id=prior["id"], ranked=prior["portfolio"]))
    with TemporaryDirectory() as temp:
        check_policies(Path(temp) / "replay.sqlite", cases, baseline, candidate, report)


def check_policies(path, cases, baseline, candidate, report):
    policies = ("one", "two", "control", "extend")
    pin = suite.freeze(path, cases, baseline, trials=len(policies), max_extra=2)
    for policy in policies:
        predictions = [dict(id=key, ranked=ids) for key, ids in
                       zip(candidate["ids"], candidate[policy], strict=True)]
        result = evaluate(cases, baseline, predictions)
        receipt = suite.submit(path, pin, predictions)
        replay = suite.audit(path, pin, receipt["trial"])
        if (replay["receipt"] != receipt or replay["review"]["evidence"] != result
                or receipt["status"] != result["status"]):
            raise ValueError(f"{policy}: independent review mismatch")
        for group, stats in {"all": result["overall"], **result["groups"]}.items():
            target = report["groups"][group]
            for name, column in (("candidate",policy), ("baseline","v2")):
                if (stats[name] != target[column]["correct"]
                        or stats[name + "_extra"] != target[column]["extra"]):
                    raise ValueError(f"{policy}/{group}: coverage or budget mismatch")
            for field in ("n","fixed","lost"):
                if stats[field] != target[policy][field]:
                    raise ValueError(f"{policy}/{group}: {field} mismatch")
        print(policy, result["overall"], result["status"])


if __name__ == "__main__":
    main()
