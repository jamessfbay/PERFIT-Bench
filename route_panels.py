"""Offline prediction panels using the frozen accuracy_trial workflow.

For shoppers, bank and churn, validation reuses the learned baseline policy
selected on those same validation labels by accuracy_trial.triage. These are
model-selection reuse scores, not an independent validation estimate. Training
stays fixed; each scorer receives validation followed by test in one call.
Orange validation instead fits only the first 70% of the original training split.
No reports, registration, or runtime actions are produced.
"""

import accuracy_trial as trial


def _panel(baseline, candidate, labels, groups, divisor):
    return dict(baseline=list(baseline), candidate=list(candidate),
                labels=list(labels), groups=list(groups), divisor=divisor)


def _groups(name, features):
    if name == "bank":
        return [i * 20 // len(features) for i in range(len(features))]
    if name == "churn":
        return [int(trial.digest(x), 16) for x in features]
    return list(range(len(features)))


def _triage(name, rank, model):
    if name == "shoppers":
        train, validation, test = trial.shopper_data.load()
        source = trial.shopper_data.SHA256
        fields = (*trial.shopper_data.FIELDS, "weekend")
        policies = [dict(fields=f, smoothing=k)
                    for f in (fields, fields[::-1]) for k in (5, 50)]
        vx, vy = zip(*validation)
        policy = max(policies, key=lambda p: trial.ops.capacity(
            trial.ops.predict(name, train, list(vx), p, rank), vy)["expected_hits"])
    else:
        train, validation, test = trial.ops.split(name, trial.operations_data.load(name))
        source = trial.operations_data.DIGESTS[name]
        policy = trial.ops.choose(name, train, validation, rank)["challenger"]
    expected = {"bank": (24712, 8238, 8238), "churn": (1905, 615, 630),
                "shoppers": (7056, 549, 4725)}
    if tuple(map(len, (train, validation, test))) != expected[name]:
        raise ValueError("unexpected split")
    fields = policy["fields"]
    if any(set(row[0]) != set(fields) for part in (train, validation, test) for row in part):
        raise ValueError("unexpected feature projection")
    vx, tx = ([row[0] for row in part] for part in (validation, test))
    if name == "churn":
        early = {trial.digest(row[0]) for row in train + validation}
        if any(trial.digest(x) in early for x in tx):
            raise ValueError("customer projection overlap")
    features = vx + tx
    baseline = trial.ops.predict(name, train, features, policy, rank)
    candidate = model.predict([[x[f] for f in fields] for x, _ in train],
                              [y for _, y in train], [[x[f] for f in fields] for x in features])
    boundary = len(validation)
    return dict(dataset=source,
                validation=_panel(baseline[:boundary], candidate[:boundary],
                                  [row[1] for row in validation], _groups(name, vx), 10),
                test=_panel(baseline[boundary:], candidate[boundary:],
                            [row[1] for row in test], _groups(name, tx), 10))


def _orange_scores(train, rows, old, model):
    features = [row[0] for row in rows]
    baseline = old.score(train, features)["risk"]
    train_x, target_x = trial.orange_features(train, features)
    candidate = model.predict(train_x, [row[2] for row in train], target_x)
    return baseline, candidate


def _controls(rows, scores):
    baseline, candidate = scores
    controls = [i for i, row in enumerate(rows) if not row[1]]
    return _panel([baseline[i] for i in controls], [candidate[i] for i in controls],
                  [rows[i][2] for i in controls], controls, 5)


def build(name, rank, old, model) -> dict:
    """Build compare(**panel) inputs from pinned local data and module objects."""
    if name in ("shoppers", "bank", "churn"):
        return _triage(name, rank, model)
    if name != "orange":
        raise ValueError("unknown domain")
    train, test = trial.retention.partition(trial.retention_data.load())
    if len(train) != 5948 or len(test) != 5948:
        raise ValueError("unexpected Orange split")
    boundary = len(train) * 7 // 10
    inner_train, validation = train[:boundary], train[boundary:]
    validation_scores = _orange_scores(inner_train, validation, old, model)
    test_scores = _orange_scores(train, test, old, model)
    return dict(dataset=trial.retention_data.SHA256,
                validation=_controls(validation, validation_scores),
                test=_controls(test, test_scores))
