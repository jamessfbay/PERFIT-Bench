import unittest

from accept_heuristics import acceptance, check_routes, grade
from heuristics import fold, fit, budgeted, threshold_for, SCOPES, ARMS


class ShadowTests(unittest.TestCase):
    def test_untrusted_predictions(self):
        row = dict(id="case", pre_text=["units"], post_text=[], table=[["year"], ["X"], ["Y"]],
                   qa={"question": "income"})
        preds = dict(numeric=["table_1"], legacy=["table_1"], gap_score=1, adjacent=["table_1", "table_2"],
                     portfolio=["table_1"], adaptive=["table_1", "text_0"])
        policy, old = dict(version=2, routes={"single":"keep"}), {"mixed":"keep"}
        check_routes(row, preds, policy, old)
        with self.assertRaises(ValueError):
            check_routes(row, preds | {"gap_score": 2}, policy, old)
        for mode in ["portfolio", "adjacent", "adaptive", "legacy"]:
            with self.assertRaises(ValueError):
                check_routes(row, preds | {mode: ["table_1", "table_0"]}, policy, old)

    def test_best_combination_under_total_budget(self):
        arms = dict(a={"keep":(0,0),"total":(4,5)}, b={"keep":(0,0),"lead":(3,4)})
        top = dict(a="total",b="lead")
        self.assertEqual(budgeted(arms, top, 9), top)
        self.assertEqual(budgeted(arms, top, 6), dict(a="total",b="keep"))
        self.assertEqual(budgeted(arms, top, 0), dict(a="keep",b="keep"))

    def test_recall_floor_prevents_cherry_picking(self):
        samples = [(0,True,4,True), (0,True,2,True), (1,False,3,False)]
        self.assertEqual(threshold_for(samples), 2)

    def test_reject_replace_duplicate_unknown_and_over_budget(self):
        valid = {"a", "b", "c"}
        for prediction in [["b"], ["a", "a"], ["a", "d"], ["a", "b", "c"]]:
            with self.assertRaises(ValueError):
                grade(["a"], prediction, {"b"}, valid)

    def test_fail_closed(self):
        group = dict(n=2, portfolio=2, numeric=1, adjacent=1, legacy=1, extra=1, adjacent_extra=1, invalid_labels=0)
        rows = dict.fromkeys(["all", "table", "text", "table+text", "other_issuers"], group)
        self.assertEqual(acceptance(rows), [])
        rows["all"] = group | dict(extra=2, invalid_labels=1)
        rows["table"] = group | dict(portfolio=0)
        del rows["text"]
        self.assertEqual(set(acceptance(rows)), {"regression:table", "missing:text",
                                               "more_cost_than_fixed", "unresolved_source_labels"})

    def test_fold_and_pair_order(self):
        self.assertEqual(fold("COMPANY/2010/page_5"), fold("COMPANY/2019/page_4"))
        cells = {g: {a: [dict(id=g, gain=0, cost=0)] for a in ARMS} for g in SCOPES}
        cells["single"]["adjacent"][0]["id"] = "other"
        with self.assertRaises(ValueError):
            fit(cells, dict.fromkeys(SCOPES, False))
