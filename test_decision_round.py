import unittest
from types import SimpleNamespace

from decision_round import compare


class RoutingLockTests(unittest.TestCase):
    def setUp(self):
        self.panel = dict(baseline=[0.1, 0.9], candidate=[0.9, 0.1],
                          labels=[1, 0], divisor=2)
        self.data = dict(dataset="a" * 64, validation=self.panel, test=dict(self.panel))
        self.audit = SimpleNamespace(verify=lambda *args: True)
        self.pairs = SimpleNamespace(compare=lambda **panel: {})
        self.router = SimpleNamespace(select=lambda report: {
            "selected": max(("baseline", "candidate"), key=lambda k: report[k]["hits"])})

    def evaluate(self):
        return compare("pilot", self.data, self.audit, self.pairs, self.router)

    def test_flipping_test_outcomes_never_changes_selection(self):
        first = self.evaluate()
        self.assertEqual(first, self.evaluate())
        self.data["test"]["labels"] = [0, 1]
        second = self.evaluate()
        self.assertEqual(first["lock"], second["lock"])
        self.assertEqual(second["choice"]["selected"], "candidate")
        self.assertNotEqual(first["test"], second["test"])

    def test_audit_must_explicitly_agree(self):
        self.audit.verify = lambda *args: None
        with self.assertRaisesRegex(ValueError, "audit disagreement"):
            self.evaluate()

    def test_router_must_not_change_validation(self):
        def mutate(report):
            report["candidate"]["hits"] = 0
            return dict(selected="baseline")

        self.router.select = mutate
        with self.assertRaisesRegex(ValueError, "invalid routing"):
            self.evaluate()
