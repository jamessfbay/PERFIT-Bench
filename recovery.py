"""Frozen shadow evaluation. Run train, then replay <printed digest>."""
import argparse
import json
import subprocess
from hashlib import sha256
from pathlib import Path

import accept_heuristics as audit
import heuristics as h
from recovery_audit import blockers, documents, summarize
from recovery_policy import fit, predict

OUT = h.ROOT / "results/recovery-v3"
BIN = h.KG / "target/release/kg-recovery"


def write(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{name}.json").open("x") as f:
        json.dump(value, f, sort_keys=True, indent=2)


def pins():
    files = [Path(__file__), h.ROOT/"recovery_policy.py", h.ROOT/"recovery_audit.py",
             h.KG/"src/bin/kg-recovery.rs", BIN, h.RSI]
    return {str(f.relative_to(h.WORK)): sha256(f.read_bytes()).hexdigest() for f in files}


def extract(rows, ranks):
    payload = "".join(json.dumps(dict(question=r["qa"]["question"], before=r["pre_text"],
                                        after=r["post_text"], table=r["table"], ranked=ids)) + "\n"
                      for r, ids in zip(rows, ranks, strict=True))
    proc = subprocess.run([BIN], input=payload, stdout=subprocess.PIPE, check=True, text=True)
    features = [json.loads(s) for s in proc.stdout.splitlines()]
    for row, orig, options in zip(rows, ranks, features, strict=True):
        ids = [key for key, _ in options]
        if len(ids) != len(set(ids)) or set(ids) != documents(row) - set(orig):
            raise ValueError("Incomplete candidate enumeration")
    return features


def train():
    components = pins()
    rows, base = h.cases("dev")
    observations = h.probes(rows, base)
    options = extract(rows, base)
    missing = [set(r["qa"]["gold_inds"]) - set(b) for r, b in zip(rows, base, strict=True)]
    reference = {r["id"]: not gap for r, gap in zip(rows, missing, strict=True)}
    cells = h.load("training")
    if h.digest(cells) != h.load("phase4")["training_sha"]:
        raise ValueError("Changed V2 matrix")
    folds = [h.fold(r["id"]) for r in rows]
    prior = [None] * len(rows)
    output = {name: [None] * len(rows) for name in ("one","two","extend","control")}
    for f in range(5):
        train_ids = [i for i, split in enumerate(folds) if split != f]
        test_ids = [i for i, split in enumerate(folds) if split == f]
        weights = fit([options[i] for i in train_ids], [missing[i] for i in train_ids])
        policy = h.fit(cells, reference, omit=f)
        plans = h.route([observations[i] for i in test_ids], policy)
        v2 = [p["ranked"] for p in plans]
        predictions = predict([base[i] for i in test_ids], v2,
                              [options[i] for i in test_ids], weights)
        for j, i in enumerate(test_ids):
            prior[i] = v2[j]
            for name, values in predictions.items():
                output[name][i] = values[j]
    cv = summarize(rows, base, prior, output)
    baseline = h.load("phase5")["issuer_cv"]
    actual = cv["groups"]["all"]["v2"]
    if (actual["correct"], actual["extra"]) != (baseline["complete"], baseline["probes"]):
        raise ValueError("V2 fold drift")
    weights = fit(options, missing)
    reasons = {k: blockers(cv, k) for k in output}
    if components != pins():
        raise ValueError("Component changed")
    lock = dict(weights=weights, cv=cv, components=components, cv_blockers=reasons,
                v2=h.digest(h.load("phase6")), dev=h.digest([r["id"] for r in rows]),
                production_authorized=False)
    write("freeze", lock)
    print(cv["groups"]["all"], reasons, "replay", h.digest(lock))


def paired(rows, prior, col, name):
    pairs = []
    for row, old, new in zip(rows, prior, col, strict=True):
        gold = set(row["qa"]["gold_inds"])
        pairs.append(dict(id=row["id"], reference_correct=gold.issubset(old),
                          candidate_correct=gold.issubset(new)))
    req = dict(schema="perfit-rsi-error-target/v1", design="fixed_benchmark", target_factor=10,
               reference="v2", candidate=name, cases=pairs)
    return json.loads(subprocess.run([h.RSI, "error-target", "-"], input=json.dumps(req),
                                      text=True, stdout=subprocess.PIPE, check=True).stdout)


def replay(expected):
    lock = json.loads((OUT / "freeze.json").read_text())
    receipt = h.load("phase6")
    if (h.digest(lock) != expected or pins() != lock["components"]
            or h.digest(receipt) != lock["v2"]):
        raise ValueError("Changed candidate or baseline")
    manifest = h.load("manifest-" + receipt["manifest"])
    pred = h.load("predictions-" + receipt["predictions"])
    if (audit.canonical(manifest) != receipt["manifest"] or audit.canonical(pred) != receipt["predictions"]
            or audit.evaluate(h.ROOT, manifest, pred) != receipt):
        raise ValueError("V2 audit failed")
    rows, base = h.cases("stress")
    if [r["id"] for r in rows] != [p["id"] for p in pred] or base != [p["numeric"] for p in pred]:
        raise ValueError("Stress roster changed")
    prior = [p["portfolio"] for p in pred]
    output = predict(base, prior, extract(rows, base), lock["weights"])
    if pins() != lock["components"]:
        raise ValueError("Replay drift")
    known = {r["id"].split("/")[0] for split in ("dev","test") for r in h.dataset(split)}
    unseen = {r["id"].split("/")[0] for r in rows} - known
    report = summarize(rows, base, prior, output, unseen)
    checks = {}
    for name, col in output.items():
        result = paired(rows, prior, col, name)
        stats = report["groups"]["all"][name]
        if (stats["fixed"], stats["lost"], stats["n"] - stats["correct"]) != (
                result["fixed"], result["broken"], result["candidate_errors"]):
            raise ValueError("RSI disagreement")
        reasons = ["cv:" + s for s in lock["cv_blockers"][name]] + blockers(report, name)
        checks[name] = dict(blockers=reasons, tenfold=result["observed_target_met"],
                            status="hold" if reasons else "needs_blind_review")
    predictions = dict(ids=[r["id"] for r in rows], **output)
    write("predictions", predictions)
    write("comparison", dict(**report, checks=checks, predictions=h.digest(predictions),
                             freeze=expected, production_authorized=False))
    print(report["groups"], checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="stage", required=True)
    commands.add_parser("train")
    commands.add_parser("replay").add_argument("digest")
    args = parser.parse_args()
    if args.stage == "train":
        train()
    else:
        replay(args.digest)
