"""Synthetic isolation, accounting, replay and arithmetic checks for hillstrom_ab."""
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import hillstrom_ab as ab


def group(offset, spend=1, action="men"):
    return [(offset + i*13, ({"x": i}, action, float(spend), 1)) for i in range(31)]


class ProtocolTests(unittest.TestCase):
    def test_practice_preserves_indices_and_profiles(self):
        data = group(700) + group(900)
        a, b = ab.practice(data)
        self.assertCountEqual(a+b, data)
        self.assertFalse({r[0]["x"] for _, r in a} & {r[0]["x"] for _, r in b})
        changed = [(i, (r[0], "none", 99., 0)) for i, r in data]
        self.assertEqual([i for i, _ in a], [i for i, _ in ab.practice(changed)[0]])

    def test_all_reachable_menus_and_ties(self):
        states = {(ab.START, ab.STEP)}
        for _ in range(3):
            next_states = set()
            for parent, factor in states:
                options = ab.menu(parent, factor)
                self.assertEqual(len({parent, *options}), 7)
                self.assertTrue(all(s > 0 for _, s in options))
                keep = ab.choose(parent, factor, options, [1, 0], {-1: 1, 1: 1, 0: 1})
                self.assertEqual((keep["policy"], keep["factor"]), (parent, max(2, factor-1)))
                next_states.add((keep["policy"], keep["factor"]))
                for j in ab.IDS:
                    other = (j+1) % 6
                    win = ab.choose(parent, factor, options, [other, j], {-1: 0, j: 1, other: 1})
                    self.assertEqual(win["policy"], options[min(j, other)])
                    self.assertEqual(win["factor"], min(5, factor+1))
                    next_states.add((options[j], win["factor"]))
            states = next_states

    def test_rank_sum_and_lower_id_ties(self):
        pairs = ab.ranks([dict(spend=i//2, conversion=-i) for i in ab.IDS])
        self.assertEqual(pairs, [[5, 1], [5, 2], [3, 3], [3, 4], [1, 5], [1, 6]])
        self.assertEqual(ab.shortlist(pairs), [0, 2])
        self.assertEqual(ab.shortlist([[1, 6], [6, 1], [2, 2], [3, 3], [4, 4], [5, 5]]),
                         [2, 3])

    def test_cluster_arithmetic_and_actions(self):
        rows = group(100)
        rows[1] = (113, (rows[0][1][0], "none", 2., 0))
        picks = {100: "men", 113: "women", 126: "men"}
        grade = ab.grade(rows, {"A": picks})
        self.assertEqual(grade["profiles"], 30)
        self.assertEqual(grade["allocation"], {"A": {"men": 2, "women": 1}})
        self.assertEqual(set(grade["spend"]), {"A"})
        spend = grade["spend"]["A"]
        self.assertAlmostEqual(spend["estimate"], 0.)
        # Scaled contributions [31, -62, 31, 0, ...]. First two share a profile.
        self.assertAlmostEqual(spend["se"]**2, 2 * 30/29)
        self.assertAlmostEqual(spend["lower"], -1.96 * spend["se"])
        self.assertAlmostEqual(spend["upper"], 1.96 * spend["se"])

    def test_bad_allocations_rejected(self):
        for picks in ({100: "men"}, {100: "men", 113: "men", 999: "men"},
                      {100: "men", 113: "men", 126: "none"}):
            with self.assertRaisesRegex(ValueError, "invalid frozen allocation"):
                ab.grade(group(100), {"A": picks})

    def test_receipt_integrity(self):
        with tempfile.TemporaryDirectory(dir=ab.ROOT) as directory, \
                patch.object(ab, "TARGET", Path(directory) / "target"):
            first = ab.Receipts()
            first.emit("results", {"value": 1})
            seal = first.finish()
            with self.assertRaisesRegex(ValueError, "wrong manifest seal"):
                ab.Receipts(first.path, "0"*64)
            with self.assertRaisesRegex(ValueError, "replay mismatch"):
                ab.Receipts(first.path, seal).emit("results", {})
            replay = ab.Receipts(first.path, seal)
            replay.emit("results", {"value": 1})
            (first.path / "extra").touch()
            with self.assertRaisesRegex(ValueError, "unexpected receipt files"):
                replay.finish()
            (first.path / "results.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "changed results"):
                ab.Receipts(first.path, seal).emit("results", {})
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                ab.decode(b'{"x":1,"x":2}')

    def test_freezes_budget_outcome_isolation_and_replay(self):
        train = [({"x": 0}, "women", 0., 0)]
        early, late, holdout = group(1000, action="women"), group(2000), group(3000)
        original_measure, original_grade = ab.trial.measure, ab.grade

        def score(training, features, *, mode, smoothing):
            self.assertIs(training, train)
            self.assertEqual(features, [{"x": i} for i in range(31)])
            return [(0., "men" if mode == "response" else "women") for _ in features]

        def simulate(book, practice, test):
            calls = []

            def measure(rows, *args):
                if rows is practice:
                    path = book.path / f"round-{len(calls)//3+1}-plans.json"
                    self.assertEqual(set(ab.decode(path.read_bytes())), {"A"})
                    calls.append(args)
                else:
                    self.assertIs(rows, early)
                return original_measure(rows, *args)

            def grade(rows, maps):
                self.assertIs(rows, test)
                self.assertEqual(len(calls), 9)
                self.assertEqual(set(maps), {"A"})
                frozen = (book.path / "predictions.json").read_bytes()
                self.assertEqual(frozen, ab.encode(maps) + b"\n")
                for picks in maps.values():
                    self.assertTrue(picks.keys() <= {i for i, _ in rows})
                return original_grade(rows, maps)

            with patch.object(ab.trial, "measure", measure), patch.object(ab, "grade", grade):
                result = ab.experiment(book, score, train, early, practice, test, Counter())
            return result, book.finish()

        with tempfile.TemporaryDirectory(dir=ab.ROOT) as directory, \
                patch.object(ab, "TARGET", Path(directory)):
            first = ab.Receipts()
            result, seal = simulate(first, late, holdout)
            self.assertEqual(result["costs"], {"A": dict(
                early=18, late=9, holdout=1, training_rows=28, scored_rows=28*31,
                slots=28*3, measure_calls=45, measured_rows=45*31, graded_rows=31, contrasts=3)})
            self.assertEqual(len(result["history"]), 3)
            for step in result["history"]:
                self.assertEqual(set(step), {"A"})
                self.assertEqual(step["A"]["shortlist"], [3, 4])
                self.assertEqual(step["A"]["policy"], ("response", 200))
            replay = ab.Receipts(first.path, seal)
            self.assertEqual(simulate(replay, late, holdout), (result, seal))

            new, _ = simulate(ab.Receipts(), late, group(3000, 77))
            self.assertNotEqual(new["grades"], result["grades"])
            self.assertEqual(new["history"], result["history"])
            self.assertEqual(new["predictions_sha256"], result["predictions_sha256"])

            # A strict late gain changes the next menu, never the already frozen plan.
            alternative = ab.Receipts()
            other, _ = simulate(alternative, group(2000, action="women"), holdout)
            self.assertEqual(first.hashes["round-1-plans.json"],
                             alternative.hashes["round-1-plans.json"])
            self.assertEqual(other["history"][0]["A"]["policy"], ("uplift", 66))
            plan = ab.decode(alternative.read("round-2-plans.json"))["A"]
            self.assertEqual((plan["parent"], plan["factor"]), (["uplift", 66], 4))
            self.assertEqual(plan["options"][0], ["response", 16])
            self.assertNotEqual(other["predictions_sha256"], result["predictions_sha256"])
