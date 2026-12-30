"""Synthetic contract and parity tests; no dataset reads or model tuning."""

from contextlib import ExitStack
from types import ModuleType
import unittest
from unittest.mock import patch

import accuracy_trial as trial
import route_panels as panels


class GuardedRow:
    def __init__(self, values, ready):
        self.values = values
        self.ready = ready

    def __getitem__(self, index):
        if index == len(self.values) - 1 and not self.ready():
            raise AssertionError("holdout label read before scoring completed")
        return self.values[index]


def modules():
    rank, old, model = (ModuleType(name) for name in ("rank", "old", "model"))
    rank.calls, old.calls, model.calls = [], [], []

    def fit_predict(train, features, *, fields, smoothing):
        rank.calls.append((train, features, fields, smoothing))
        return [(sum((i + 1) * x[f] for i, f in enumerate(fields)) % 101
                 + smoothing) / 151 for x in features]

    def score(train, features):
        old.calls.append((train, features))
        return {"risk": [(x[0] % 19) / 19 for x in features]}

    def predict(train, labels, features):
        model.calls.append((train, labels, features))
        return [(sum(x) % 97) / 97 for x in features]

    rank.fit_predict, old.score, model.predict = fit_predict, score, predict
    return rank, old, model


def capture(baseline, candidate, labels, groups, divisor, pairs, gate):
    return {"panel": panels._panel(baseline, candidate, labels, groups, divisor)}


class RoutePanelsTest(unittest.TestCase):
    def assert_panel(self, panel):
        self.assertEqual(set(panel), {"baseline", "candidate", "labels", "groups", "divisor"})
        self.assertIs(type(panel["divisor"]), int)
        for key in ("baseline", "candidate", "labels", "groups"):
            self.assertIs(type(panel[key]), list)
            self.assertEqual(len(panel[key]), len(panel["labels"]))
        for key in ("labels", "groups"):
            self.assertTrue(all(type(x) is int for x in panel[key]))
        self.assertTrue(set(panel["labels"]) <= {0, 1})
        for key in ("baseline", "candidate"):
            self.assertTrue(all(0 <= x <= 1 for x in panel[key]))
        self.assertGreaterEqual(len(set(panel["groups"])), 10)

    def test_triage_parity_training_order_groups_and_label_boundary(self):
        sizes = {"shoppers": (7056, 549, 4725), "bank": (24712, 8238, 8238),
                 "churn": (1905, 615, 630)}
        for name, counts in sizes.items():
            with self.subTest(name=name), ExitStack() as stack:
                fields = ((*trial.shopper_data.FIELDS, "weekend") if name == "shoppers"
                          else trial.ops.FIELDS[name][0])
                rows = [(dict(zip(fields, [i, *([i % 7] * (len(fields) - 1))])), i % 2)
                        for i in range(sum(counts))]
                a, b = counts[0], sum(counts[:2])
                train, validation, test = rows[:a], rows[a:b], rows[b:]
                rank, old, model = modules()
                guarded = [GuardedRow(row, lambda: len(model.calls) == 1) for row in test]
                if name == "shoppers":
                    loader = stack.enter_context(patch.object(trial.shopper_data, "load"))
                    source = trial.shopper_data.SHA256
                else:
                    stack.enter_context(patch.object(trial.operations_data, "load", return_value=rows))
                    loader = stack.enter_context(patch.object(trial.ops, "split"))
                    source = trial.operations_data.DIGESTS[name]
                loader.return_value = (train, validation, guarded)
                result = panels.build(name, rank, old, model)
                self.assertEqual(set(result), {"dataset", "validation", "test"})
                self.assertEqual(result["dataset"], source)
                self.assertEqual(len(model.calls), 1)
                self.assertEqual(len(rank.calls), 5)
                used_train, features, selected_fields, _ = rank.calls[-1]
                self.assertIs(used_train, train)
                self.assertEqual(features, [x for x, _ in validation + test])
                self.assertEqual(model.calls[0], (
                    [[x[f] for f in selected_fields] for x, _ in train],
                    [y for _, y in train],
                    [[x[f] for f in selected_fields] for x in features]))
                for part, original in (("validation", validation), ("test", test)):
                    panel = result[part]
                    self.assert_panel(panel)
                    self.assertEqual(panel["labels"], [y for _, y in original])
                    self.assertEqual(panel["divisor"], 10)
                    expected = ([i * 20 // len(original) for i in range(len(original))]
                                if name == "bank" else
                                [int(trial.digest(x), 16) for x, _ in original]
                                if name == "churn" else list(range(len(original))))
                    self.assertEqual(panel["groups"], expected)
                loader.return_value = (train, validation, test)
                with patch.object(trial, "assess", side_effect=capture):
                    legacy = trial.triage(name, rank, model, None, None)
                self.assertEqual(result["test"], legacy["panel"])

    def test_orange_inner_fit_transforms_controls_and_legacy_test(self):
        boundary = 5948 * 7 // 10
        rows = [((float(i),) + (0.,) * 159 +
                 (("V1" if i < boundary else "V2" if i < 5948 else "V3"),) * 18,
                 i % 3 != 0, i % 2) for i in range(11896)]
        train, test = rows[:5948], rows[5948:]
        rank, old, model = modules()
        guarded = [GuardedRow(row, lambda: len(model.calls) == 2) for row in test]
        with patch.object(trial.retention_data, "load", return_value=rows), \
                patch.object(trial.retention, "partition", return_value=(train, guarded)) as split:
            result = panels.build("orange", rank, old, model)
            self.assertEqual(result["dataset"], trial.retention_data.SHA256)
            self.assertEqual(len(old.calls), 2)
            self.assertEqual(len(model.calls), 2)
            for i, (fit, target) in enumerate(((train[:boundary], train[boundary:]), (train, test))):
                self.assertEqual(old.calls[i], (fit, [row[0] for row in target]))
                tx, vx = trial.orange_features(fit, [row[0] for row in target])
                self.assertEqual(model.calls[i], (tx, [row[2] for row in fit], vx))
                self.assertTrue(all(x[-1] == 0 for x in vx))
                self.assertTrue(all(x[160:-1] == [0] * (len(x) - 161) for x in vx))
                panel = result["validation" if i == 0 else "test"]
                self.assert_panel(panel)
                controls = [j for j, row in enumerate(target) if not row[1]]
                self.assertEqual(panel["groups"], controls)
                self.assertEqual(panel["labels"], [target[j][2] for j in controls])
                self.assertEqual(panel["divisor"], 5)
            split.return_value = train, test
            gate = ModuleType("gate")
            gate.contact_check = lambda *args: {}
            with patch.object(trial, "assess", side_effect=capture):
                legacy = trial.orange(old, model, None, gate)
            self.assertEqual(result["test"], legacy["panel"])

    def test_unknown_domain_and_split_drift(self):
        rank, old, model = modules()
        with self.assertRaisesRegex(ValueError, "unknown domain"):
            panels.build("other", rank, old, model)
        with patch.object(trial.retention_data, "load", return_value=[]), \
                patch.object(trial.retention, "partition", return_value=([], [])):
            with self.assertRaisesRegex(ValueError, "unexpected Orange split"):
                panels.build("orange", rank, old, model)
        self.assertEqual(model.calls, [])


if __name__ == "__main__":
    unittest.main()
