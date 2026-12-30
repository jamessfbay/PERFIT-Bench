"""FinQA v4 experiment. Training, export and evaluation are separate commands."""
import argparse
from hashlib import sha256
import importlib.metadata
import json
from pathlib import Path
import platform
import re
import subprocess
from time import perf_counter

from numeric_reports import KG, ROOT, PINS, TRAIN, dataset, request, stress
from perfit_bench import suite
from perfit_bench.efficiency import compare
from perfit_bench.protocol import digest, evaluator_id


RANK = KG / "target/release/kg-rank"
PREVIOUS = KG / "target/release/examples/numeric_report"
REPEATS = 6


def components():
    files = [Path(__file__), RANK, PREVIOUS, KG/"src/bin/kg-rank.rs",
             ROOT/"numeric_reports.py", ROOT/"perfit_bench/efficiency.py"]
    return dict(files={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
                datasets=dict(train=TRAIN, **PINS), python=platform.python_version(),
                platform=platform.platform(), evaluator=evaluator_id(),
                packages={name: importlib.metadata.version(name)
                          for name in ("rank-bm25", "numpy", "scikit-learn")})


def save(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, allow_nan=False, sort_keys=True)


def rust(command, inputs):
    wire = "".join(json.dumps(item, separators=(",", ":")) + "\n" for item in inputs)
    proc = subprocess.run(command, input=wire, text=True, stdout=subprocess.PIPE, check=True)
    output = [json.loads(line) for line in proc.stdout.splitlines()]
    if len(output) != len(inputs):
        raise ValueError("Incomplete batch")
    return output


def train(out):
    from sklearn.ensemble import GradientBoostingClassifier

    pinned = components()
    rows = stress()  # excludes the dev/test pages, files and normalized questions
    requests = [request(r) for r in rows]
    data = rust([RANK, "--features"], requests)
    x, y = [], []
    for row, (_, docs), matrix in zip(rows, requests, data, strict=True):
        required = row["qa"]["gold_inds"]
        if not set(required) <= {doc["id"] for doc in docs}:
            continue
        for doc, features in zip(docs, matrix, strict=True):
            if doc["text"].strip():
                x.append(features)
                y.append(int(doc["id"] in required))
    model = GradientBoostingClassifier(n_estimators=48, max_depth=4, min_samples_leaf=30,
                                       learning_rate=0.1, random_state=42)
    model.fit(x, y)
    # The common bias and positive learning rate do not affect ranking.
    trees = []
    for estimator in model.estimators_[:, 0]:
        t = estimator.tree_
        trees.append([[-1, float(t.value[i, 0, 0]), -1, -1] if t.children_left[i] < 0 else
                      [int(t.feature[i]), float(t.threshold[i]), int(t.children_left[i]),
                       int(t.children_right[i])] for i in range(t.node_count)])
    export = dict(version=1, trees=trees)
    out.mkdir(parents=True, exist_ok=False)
    save(out/"model.json", export)

    # Validate cross-language rankings on development inputs, without labels.
    dev = [request(row) for row in dataset("dev")]
    dev_features = rust([RANK, "--features"], dev)
    scores = iter(model.decision_function([f for page in dev_features for f in page]))
    ranked = rust([RANK, out/"model.json"], dev)
    for (_, docs), observed in zip(dev, ranked, strict=True):
        pairs = [(next(scores), doc) for doc in docs]
        expected = [doc["id"] for _, doc in sorted(pairs, key=lambda x: -x[0])
                    if doc["text"].strip()][:5]
        if observed != expected:
            raise ValueError("Rust model does not reproduce Python ranking")
    if components() != pinned:
        raise ValueError("Components changed during training")
    lock = dict(components=pinned, training_cases=len(rows), training_pairs=len(y),
                export_checks=len(dev), model=digest(export), repeats=REPEATS,
                top_k=5, target=100)
    save(out/"freeze.json", lock)
    print("Training pairs:", len(y), "parity cases:", len(dev), "pin:", digest(lock))


WORDS = re.compile(r"[^\W_]+")


def bm25(inputs):
    from rank_bm25 import BM25Okapi

    def tokens(text):
        return WORDS.findall(text.casefold())

    results = []
    for question, passages in inputs:
        docs = [p for p in passages if p["text"].strip()]
        corpus = [tokens(p.get("header", "") + " " + p["text"]) for p in docs]
        if not any(corpus):
            results.append([])
            continue
        scores = BM25Okapi(corpus).get_scores(tokens(question))
        top = sorted(range(len(scores)), key=lambda i: -scores[i])[:5]
        results.append([docs[i]["id"] for i in top])
    return results


def measure(inputs, model):
    methods = {"bm25": bm25,
               "numeric": lambda x: [p["numeric"] for p in rust([PREVIOUS], x)],
               "learned": lambda x: rust([RANK, model], x)}
    # Warm once, then rotate execution order. Include per-batch process and IO costs.
    predictions = {name: run(inputs) for name, run in methods.items()}
    elapsed = {name: [] for name in methods}
    names = list(methods)
    for _ in range(REPEATS):
        names = names[1:] + names[:1]
        for name in names:
            start = perf_counter()
            current = methods[name](inputs)
            elapsed[name].append(perf_counter() - start)
            if current != predictions[name]:
                raise ValueError(f"Nondeterministic rankings: {name}")
    return predictions, elapsed


def replay(out, pin):
    lock = json.loads((out/"freeze.json").read_text())
    model = out/"model.json"
    if (digest(lock) != pin or components() != lock["components"]
            or digest(json.loads(model.read_text())) != lock["model"]):
        raise ValueError("Unrecognized freeze or model")
    train_issuers = {r["id"].split("/")[0] for r in stress()}
    rows = dataset("test")
    inputs = [request(row) for row in rows]
    raw, elapsed = measure(inputs, model)
    if components() != lock["components"] or digest(json.loads(model.read_text())) != lock["model"]:
        raise ValueError("Drift during replay")
    cases = []
    for row, (_, docs) in zip(rows, inputs, strict=True):
        gold = list(row["qa"]["gold_inds"])
        tags = ["+".join(sorted({key.split("_")[0] for key in gold}))]
        if row["id"].split("/")[0] not in train_issuers:
            tags.append("unseen_issuer")
        cases.append(dict(id=row["id"], available=[d["id"] for d in docs], initial=[],
                          required=gold, groups=tags))
    results = {}
    for name in ("numeric", "bm25"):
        # Do not get credit for extra slots a reference left empty.
        prior = [dict(id=r["id"], ranked=ids) for r, ids in zip(rows, raw[name], strict=True)]
        candidate = [dict(id=r["id"], ranked=ids[:len(r["ranked"])])
                     for r, ids in zip(prior, raw["learned"], strict=True)]
        db = out/f"{name}.sqlite"
        suite_pin = suite.freeze(db, cases, prior, max_extra=lock["top_k"])
        receipt = suite.submit(db, suite_pin, candidate)
        review = suite.audit(db, suite_pin, receipt["trial"])
        if review["receipt"] != receipt:
            raise ValueError("Receipt drift")
        report = review["review"]["evidence"]
        results[name] = dict(pin=suite_pin, receipt=receipt, overall=report["overall"],
                             groups=report["groups"], efficiency=compare(
                                 report, elapsed[name], elapsed["learned"], target=lock["target"]))
        print(name, results[name]["overall"], results[name]["efficiency"])
    save(out/"report.json", dict(freeze=pin, timings=elapsed, comparisons=results,
                                 prediction_digest=digest(raw), production_authorized=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("train").add_argument("output", type=Path)
    run = commands.add_parser("replay")
    run.add_argument("output", type=Path)
    run.add_argument("pin")
    args = parser.parse_args()
    if args.action == "train":
        train(args.output)
    else:
        replay(args.output, args.pin)
