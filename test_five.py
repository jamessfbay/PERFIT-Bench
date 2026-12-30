import unittest
from unittest.mock import patch

from audit_five import validate
from evolve_five import mask, mutate, ROUNDS
from five_policy import action_for


class EvolutionTests(unittest.TestCase):
    def test_no_change_for_bad_or_excessive_candidates(self):
        all_ids = mask([True] * 20)
        incumbent = (3, 0)
        for candidate in [(4, 0), (31, all_ids)]:
            change, result, _ = mutate(incumbent, all_ids, [all_ids],
                                       [({"single": True}, all_ids)], {"lead": candidate}, 10)
            self.assertIsNone(change)
            self.assertEqual(result, incumbent)

    def test_training_does_not_score_the_excluded_fold(self):
        train = mask([True] * 16)
        for holdout in (0, 1 << 16):
            rule, _, _ = mutate((0, 0), train, [train], [({"single": True}, train | (1 << 16))],
                                {"lead": (1 | holdout, 0)}, 5)
            self.assertIsNone(rule)

    def test_last_match_and_fallback(self):
        rules = [dict(when=dict(single=True), action=a) for a in ("lead", "keep")]
        self.assertEqual(action_for(dict(single=True), rules), "keep")
        self.assertEqual(action_for(dict(single=False), rules), "v2")

    def test_exact_limit(self):
        self.assertEqual(ROUNDS, 5)
        with patch("audit_five.audit.canonical", return_value="frozen"):
            for n in (4, 6):
                with self.assertRaises(ValueError):
                    validate(dict(history=[{}] * n), "frozen")
