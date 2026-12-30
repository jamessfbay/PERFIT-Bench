import unittest

from retention_trial import contrast, partition, run, select


class RetentionTrialTest(unittest.TestCase):
    def setUp(self):
        self.rows = [((i,), i % 2, int(i % 3 == 0)) for i in range(200)]

    def test_split_is_order_and_label_independent(self):
        changed = [(x, 1-t, 1-y) for x, t, y in reversed(self.rows)]
        for left, right in zip(partition(self.rows), partition(changed), strict=True):
            self.assertEqual([r[0] for r in left], [r[0] for r in right])
        with self.assertRaises(ValueError):
            partition(self.rows + [(self.rows[0][0], 1, 0)])

    def test_churn_reduction_is_positive(self):
        rows = [((), 0, 1), ((), 1, 0)] * 5
        self.assertEqual(contrast(rows, [1.] * 10), dict(estimate=1., lower=1., upper=1.))
        with self.assertRaises(ValueError):
            contrast(rows, [1.])

    def test_ties_and_invalid_scores(self):
        xs = [x for x, _, _ in self.rows]
        def chosen(features):
            return {features[i] for i in select([0.] * 200, features)}
        self.assertEqual(chosen(xs), chosen(xs[::-1]))
        for bad in ([1], [float("inf")] * 200, [float("nan")] * 200):
            with self.assertRaises(ValueError):
                select(bad, xs)

    def test_identical_rankings_have_zero_paired_uncertainty(self):
        def score(train, features):
            self.assertEqual(len(train), 100)
            self.assertTrue(all(len(x) == 1 for x in features))
            self.assertFalse(set(features) & {x for x, _, _ in train})
            return dict(risk=[1.] * 100, uplift=[1.] * 100)
        result = run(self.rows, score, lambda report: report["dataset_verified"])
        self.assertFalse(result["production_authorized"])
        self.assertFalse(result["holdout"]["risk"]["gate"])
        self.assertEqual(result["shared"], 20)
        self.assertEqual(result["uplift_minus_risk"], dict(estimate=0, lower=0, upper=0))

    def test_disjoint_selections_have_paired_contrast(self):
        def score(train, features):
            return dict(risk=list(range(100)), uplift=list(reversed(range(100))))
        result = run(self.rows, score, lambda report: None)
        self.assertEqual(result["shared"], 0)
        _, rows = partition(self.rows)
        weights = [5.] * 20 + [0.] * 60 + [-5.] * 20
        self.assertEqual(result["uplift_minus_risk"], contrast(rows, weights))
