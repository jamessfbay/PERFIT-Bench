import unittest

from recovery_audit import blockers, summarize
from recovery_policy import allocate, fit, predict


def page(name, gold):
    return dict(id=name, qa=dict(gold_inds=dict.fromkeys(gold)), table=[["x"],["33"]],
                pre_text=["first", "second"], post_text=[])


class RecoveryTests(unittest.TestCase):
    def test_deterministic_training_and_transfer(self):
        inputs = [[("text_0", ["lead"]), ("table_1", ["numeric"])]]
        labels = [{"table_1"}]
        model = fit(inputs, labels)
        self.assertEqual(model, fit(inputs, labels))
        result = predict([["table_0"]], [["table_0"]], inputs, model)
        self.assertEqual(result["extend"], [["table_0","table_1"]])
        self.assertEqual(result["control"], [["table_0","text_0"]])
        self.assertEqual(result["one"], [["table_0"]])

    def test_pooled_budget_can_repair_two_missing_ids(self):
        pool = [[(5,"text_1"),(4,"table_0")],[(3,"text_0")]]
        self.assertEqual(allocate([[],[]], pool, 2, 2), [["text_1","table_0"],[]])
        self.assertEqual(allocate([[],[]], pool, 1, 2), [["text_1"],["text_0"]])

    def test_rejects_replacement_out_of_page_duplicates_and_budget_overrun(self):
        rows = [page("a",["table_1"])]
        for bad in [["text_1"],["text_0","table_2"],["text_0","text_0"],["text_0","text_1"]]:
            outputs = dict(one=[["text_0"]], two=[bad], extend=[["text_0"]], control=[["text_0"]])
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                summarize(rows, [["text_0"]], [["text_0"]], outputs)

    def test_net_gain_cannot_hide_a_regression(self):
        rows = [page("a",["table_1"]), page("b",["table_1"]), page("c",["text_0"])]
        prior = [["text_0"] for _ in rows]
        selected = [["table_1"] for _ in rows]
        extended = [["text_0","table_1"] for _ in rows]
        output = dict(one=selected, two=selected, extend=extended, control=extended)
        report = summarize(rows, [[],[],[]], prior, output)
        self.assertEqual(report["groups"]["all"]["one"]["fixed"], 2)
        self.assertIn("lost_cases", blockers(report, "one"))
        self.assertIn("regression:text", blockers(report, "one"))
        self.assertEqual(blockers(report, "extend"), ["more_cost"])

    def test_control_must_spend_the_same_budget_per_question(self):
        with self.assertRaises(ValueError):
            summarize([page("a",["text_0"])],[[]],[[]],
                      dict(one=[[]],two=[[]],extend=[["text_0"]],control=[[]]))
