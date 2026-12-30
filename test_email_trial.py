"""Synthetic arithmetic checks, not experimental evidence."""
import unittest

from email_trial import contrast, measure, partition, select


class EmailTrialTests(unittest.TestCase):
    def test_assigned_not_exposed(self):
        self.assertEqual(contrast(({}, "men", 2, 1), "men", "spend"), 6)
        self.assertEqual(contrast(({}, "women", 2, 1), "men", "spend"), 0)
        self.assertEqual(contrast(({}, "none", 2, 1), "men", "spend"), -6)
        self.assertEqual(contrast(({}, "none", 2, 1), "women", "conversion"), -3)

    def test_same_budget_contrast(self):
        group = list(enumerate([({}, a, v, 1) for a, v in
                                [("men", 6), ("women", 4), ("none", 2)] * 10]))
        result = measure(group, {0:"men", 1:"women", 2:"men"}, "men")
        self.assertEqual(result["absolute"]["estimate"], 8)
        self.assertEqual(result["random"]["estimate"], 4)
        self.assertEqual(result["advantage"]["estimate"], 4)
        self.assertEqual(result["support"], {"treated":2, "control":1})
        with self.assertRaises(ValueError):
            measure(group, {1:"men"}, "men")

    def test_partition_uses_only_pre_campaign_features(self):
        rows = [({"recency": i}, arm, j, j) for i in range(80)
                for j, arm in enumerate(("men", "none"))]
        groups = partition(rows)
        self.assertEqual(sum(map(len, groups)), 160)
        self.assertEqual(sum(len({row[0]["recency"] for _, row in group}) for group in groups), 80)
        changed = [(x, "women", 0., 0) for x, *_ in rows]
        self.assertEqual([[i for i, _ in g] for g in groups],
                         [[i for i, _ in g] for g in partition(changed)])

    def test_ties_do_not_consult_holdout_outcomes(self):
        def tied(train, features, **kwargs):
            self.assertTrue(all(set(x) == {"recency"} for x in features))
            return [(-1., "women")] * len(features)
        group = [(i, ({"recency": i}, "none", 0., 0)) for i in range(100)]
        picks = select(tied, [], group, "uplift", 20)
        self.assertEqual(len(picks), 10)
        changed = [(i, (row[0], "men", 100., 1)) for i, row in group]
        self.assertEqual(select(tied, [], changed, "uplift", 20), picks)
