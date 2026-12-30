"""Budget, split, and feedback boundaries for the offline triage evaluator."""
import unittest
from pathlib import Path

if not (Path(__file__).resolve().parents[1] / "BI/services/api/app/operations_rank.py").is_file():
    raise unittest.SkipTest("optional trial requires the sibling BI ranker")

from operations_trial import capacity, evaluate, sensitivity, split


class TrialTests(unittest.TestCase):
    def test_random_tie_and_cutoff(self):
        self.assertAlmostEqual(capacity([0]*20, [0]*14 + [1]*6)["expected_hits"], .6)
        rows = [(2, 1), (1, 0), (1, 1)] + [(0, 0)]*17
        forward = capacity(*zip(*rows))
        self.assertEqual(forward, capacity(*zip(*reversed(rows))))
        self.assertEqual(forward["expected_hits"], 1.5)
        self.assertEqual(forward["slots"], 2)
        self.assertEqual(forward["cutoff_group"], 2)

    def test_invalid_inputs(self):
        for scores, labels in [([0]*10, [1]*9), ([0]*10, [2]*10),
                               ([float("nan")]*10, [1]*10), ([0]*9, [0]*9)]:
            with self.assertRaises(ValueError):
                capacity(scores, labels)

    def test_group_membership_does_not_depend_on_the_label(self):
        rows = [({"calls": i}, y) for i in range(80) for y in (0, 1)]
        groups = split("churn", rows)
        self.assertEqual(sum(map(len, groups)), 160)
        ids = [{x["calls"] for x, _ in group} for group in groups]
        self.assertTrue(all(ids))
        self.assertEqual(sum(map(len, ids)), 80)
        self.assertEqual(len(set.union(*ids)), 80)

    def test_test_labels_cannot_change_the_policy(self):
        rows = [(dict(previous=i%3, success=i%2, failure=0, pdays=999), i%2)
                for i in range(200)]
        train, valid, test = split("bank", rows)
        self.assertEqual(train + valid + test, rows)
        self.assertEqual([len(x) for x in (train, valid, test)], [120, 40, 40])
        before = evaluate("bank", rows)
        after = evaluate("bank", train + valid + [(x, 1-y) for x, y in test])
        self.assertEqual(before["policy"], after["policy"])
        self.assertEqual(before["policy"]["selected"], "incumbent")
        self.assertNotEqual(before["holdout"], after["holdout"])
        self.assertFalse(before["production_authorized"])

    def test_identical_scores_not_a_gain(self):
        result = sensitivity("bank", [{}]*100, [0, 1]*50, [1]*100, [1]*100)
        self.assertEqual(result["positive_blocks"], 0)
        self.assertFalse(result["stable_gain"])
