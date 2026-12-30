import unittest

from perfit_bench import evaluate
from perfit_bench.efficiency import compare
from system_trial import protect


class EfficiencyTests(unittest.TestCase):
    def setUp(self):
        cases = [dict(id=k, available=["fact","noise"], required=["fact"],
                      initial=[], groups=["mixed"]) for k in "abc"]
        self.baseline = [dict(id=k, ranked=["fact" if k == "a" else "noise"]) for k in "abc"]
        self.perfect = [dict(id=k, ranked=["fact"]) for k in "abc"]
        self.cases = cases

    def test_effective_rate_and_speed_are_different(self):
        result = compare(evaluate(self.cases, self.baseline, self.perfect), [1,2,200], [1,1,3])
        self.assertEqual(result["speedup"], 2)
        self.assertEqual(result["effective_speedup"], 6)
        self.assertFalse(result["target_met"])

    def test_fast_but_incorrect_is_not_a_win(self):
        self.perfect[0]["ranked"] = ["noise"]
        result = compare(evaluate(self.cases, self.baseline, self.perfect), [200]*3, [1]*3)
        self.assertIn("lost_cases", result["blockers"])
        self.assertGreater(result["effective_speedup"], 100)
        self.assertFalse(result["target_met"])

    def test_no_division_by_zero_or_unpaired_timings(self):
        self.baseline[0]["ranked"] = ["noise"]
        report = evaluate(self.cases, self.baseline, self.perfect)
        self.assertIsNone(compare(report, [1]*3, [1]*3)["effective_speedup"])
        for samples in ([1,2], [1,0,1], [1,1,float("inf")]):
            with self.assertRaises(ValueError):
                compare(report, [1]*3, samples)

    def test_prose_guard_keeps_budget_and_removes_duplicates(self):
        prior = ["table_3", "text_1", "text_2"]
        learned = ["text_2", "table_4", "text_3"]
        self.assertEqual(protect(prior, learned), ["text_1", "text_2", "table_4"])
        self.assertEqual(protect([], learned), [])
        self.assertEqual(protect(prior, []), ["text_1", "text_2", "table_3"])
