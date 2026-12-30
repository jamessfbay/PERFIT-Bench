import unittest
from types import SimpleNamespace

import accuracy_trial as trial
import shopper_data


class AccuracyBoundaryTest(unittest.TestCase):
    def test_only_predeclared_session_features(self):
        row = dict.fromkeys(shopper_data.FIELDS, "10.25")
        row.update(Month="Nov", Weekend="TRUE", PageValues="100", Revenue="FALSE")
        part, (features, label) = shopper_data.project(row)
        self.assertEqual((part, label), (2, 0))
        self.assertEqual(set(features), {*shopper_data.FIELDS, "weekend"})
        self.assertEqual(features["ProductRelated_Duration"], 10)
        row.update(PageValues="0", Revenue="TRUE", Month="Sep")
        self.assertEqual(shopper_data.project(row), (0, (features, 1)))
        self.assertEqual(shopper_data.project(dict(row, Month="Oct"))[0], 1)
        with self.assertRaises(ValueError):
            shopper_data.project(dict(row, Month="unknown"))

    def test_orange_inference_never_sees_assignment_or_holdout_categories(self):
        x = (0.,) * 160 + ("V1",) * 18
        unseen = (0.,) * 160 + ("V2",) * 18
        train, test = trial.orange_features([(x, 1, 0), (x, 0, 1)], [x, unseen])
        self.assertEqual(train[0][-1], 1)
        self.assertEqual(test[0], train[1])
        self.assertEqual(test[1][160:], [0] * 19)

    def test_paired_and_metrics_share_identical_slot_budget(self):
        y = [0, 1] * 50
        a, b = [.5] * len(y), y[:]

        def compare(old, new, labels, groups, divisor):
            self.assertEqual((old, new, labels, divisor), (a, b, y, 10))
            return dict(delta=.5, lower=.2)

        def evaluate(report):
            self.assertEqual(report["baseline"]["hits"], 5)
            self.assertEqual(report["candidate"]["hits"], 10)
            self.assertFalse(report["production_authorized"])
            return dict(decision="replicate", production_authorized=False)

        result = trial.assess(a, b, y, list(range(100)), 10,
                              SimpleNamespace(compare=compare), SimpleNamespace(evaluate=evaluate))
        record = trial.summary(dict(result, dataset="f" * 64))
        self.assertEqual(record["precision_delta"], .5)
        self.assertEqual(record["brier_delta"], -.25)
        self.assertFalse(record["production_authorized"])
        self.assertNotIn("labels", record)

    @unittest.skipUnless(shopper_data.ARCHIVE.is_file(), "optional UCI data")
    def test_pinned_shopper_months_and_outcomes(self):
        parts = shopper_data.load()
        self.assertEqual(list(map(len, parts)), [7056, 549, 4725])
        self.assertEqual(sum(y for part in parts for _, y in part), 1908)
