"""Synthetic, standard-library tests for offline ranking diagnostics."""

from fractions import Fraction
from itertools import permutations
import unittest

from accuracy_metrics import metrics


class AccuracyMetricsTests(unittest.TestCase):
    def test_perfect_probabilities_and_result_contract(self):
        self.assertEqual(metrics([1, 1, 0, 0], [1, 1, 0, 0], 2),
                         dict(n=4, positives=2, slots=2, hits=2.0,
                              precision=1.0, recall=1.0, ap=1.0, brier=0.0))

    def test_reversed_ranking(self):
        result = metrics([1, 1, 0, 0], [0, 0, 1, 1], 2)
        self.assertEqual(result["hits"], 0)
        self.assertEqual(result["precision"], 0)
        self.assertEqual(result["recall"], 0)
        self.assertEqual(result["ap"], .5)
        self.assertEqual(result["brier"], 1)

    def test_all_tied(self):
        result = metrics([.5] * 20, [0] * 14 + [1] * 6, 10)
        for key, value in dict(slots=2, hits=.6, precision=.3, recall=.1,
                               ap=.3, brier=.25).items():
            self.assertAlmostEqual(result[key], value)

    def test_partial_cutoff_tie_and_threshold_ap(self):
        scores = [1, .5, .5] + [0] * 17
        labels = [1, 0, 1] + [0] * 17
        result = metrics(scores, labels, 10)
        self.assertEqual(result["hits"], 1.5)
        self.assertEqual(result["precision"], .75)
        self.assertEqual(result["recall"], .75)
        self.assertAlmostEqual(result["ap"], .5 + 1 / 3)
        self.assertAlmostEqual(result["brier"], .025)

    def test_noninterpolated_ap_and_floor_capacity(self):
        result = metrics([1, .75, .5, .25, 0], [0, 1, 0, 1, 1], 2)
        self.assertEqual(result["slots"], 2)
        self.assertEqual(result["hits"], 1)
        self.assertAlmostEqual(result["ap"], (1 / 2 + 2 / 4 + 3 / 5) / 3)

    def test_permutations_and_no_mutation(self):
        rows = [(1, 1), (.5, 0), (.5, 1), (0, 0)]
        scores, labels = map(list, zip(*rows))
        expected = metrics(scores, labels, 2)
        self.assertEqual(list(zip(scores, labels)), rows)
        for permuted in permutations(rows):
            self.assertEqual(metrics(*zip(*permuted), 2), expected)

    def test_real_scores_and_iterators(self):
        self.assertEqual(metrics(iter([Fraction(1, 2), 0]), iter([1, 0]), 2),
                         metrics([.5, 0], [1, 0], 2))

    def test_invalid_divisors(self):
        for divisor in [True, False, 2.0, "2", None, 0, 1, -2, 3]:
            with self.subTest(divisor=divisor), self.assertRaises(ValueError):
                metrics([0, 1], [0, 1], divisor)

    def test_invalid_scores(self):
        for score in [True, False, None, "0.5", 1j, [], {}, -.01, 1.01,
                      float("nan"), float("inf"), -float("inf"), 10 ** 1000]:
            with self.subTest(score=score), self.assertRaises(ValueError):
                metrics([score, 1], [0, 1], 2)

    def test_invalid_labels(self):
        for label in [True, False, None, "0", 0.0, 1.0, -1, 2, [], {}]:
            with self.subTest(label=label), self.assertRaises(ValueError):
                metrics([0, 1, .5], [0, 1, label], 2)

    def test_invalid_shapes_and_missing_classes(self):
        cases = [([], []), ([0], [0]), ([0, 1], [0]), ([0], [0, 1]),
                 ([0, 1], [0, 0]), ([0, 1], [1, 1]),
                 (None, [0, 1]), ([0, 1], None), (1, [0, 1]),
                 ([0, 1], 1), ("01", [0, 1]), ([0, 1], "01")]
        for scores, labels in cases:
            with self.subTest(scores=scores, labels=labels):
                with self.assertRaises(ValueError):
                    metrics(scores, labels, 2)


if __name__ == "__main__":
    unittest.main()
