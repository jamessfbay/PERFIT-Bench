import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from perfit_bench import evaluate


class PublicScorerTests(unittest.TestCase):
    def setUp(self):
        self.cases = [dict(id=k, available=["a", "b", "c"], required=["a", "b"],
                           initial=["a"], groups=[k, "all-three"]) for k in "xyz"]
        self.baseline = [dict(id=k, ranked=["a", "b" if k == "x" else "c"]) for k in "xyz"]
        self.candidate = [dict(id=k, ranked=["a","b"]) for k in "zyx"]

    def test_matches_by_id_and_requires_all_evidence(self):
        result = evaluate(self.cases, self.baseline, self.candidate)
        self.assertEqual(result["overall"]["fixed"], 2)
        self.assertEqual(result["groups"]["all-three"], result["overall"])
        self.assertEqual(result["status"], "needs_blind_review")
        self.assertFalse(result["production_authorized"])

    def test_net_gain_hides_loss_and_cost(self):
        self.candidate[2]["ranked"] = ["a","c"]
        self.candidate[0]["ranked"].append("c")
        result = evaluate(self.cases, self.baseline, self.candidate)
        self.assertEqual(result["changes"]["lost"], ["x"])
        self.assertEqual(set(result["blockers"]), {"lost_cases","more_cost","regression:x"})

    def test_unresolved_reference_retained_and_zero_errors_defined(self):
        self.cases[0]["required"] = ["missing"]
        result = evaluate(self.cases, self.baseline, self.candidate)
        self.assertEqual(result["overall"]["n"], 3)
        self.assertIn("invalid_reference", result["blockers"])
        self.assertIsNone(evaluate(self.cases[1:], self.candidate[:2],
                                   self.candidate[:2])["overall"]["error_reduction"])

    def test_invalid_submissions(self):
        for bad in ([], self.candidate[:2], self.candidate * 2,
                    [*self.candidate, dict(id="unknown", ranked=[])]):
            with self.assertRaises(ValueError):
                evaluate(self.cases, self.baseline, bad)
        for ranking in (["a","b","b"], ["a","unknown"], ["b","a"], "ab", [], [1]):
            self.candidate[0]["ranked"] = ranking
            with self.assertRaises(ValueError):
                evaluate(self.cases, self.baseline, self.candidate)

    def test_cli_exit_codes(self):
        root = Path(__file__).resolve().parent
        def run(path):
            return subprocess.run([sys.executable, "-S", "-m", "perfit_bench",
                                   "examples/cases.jsonl", "examples/baseline.jsonl", path,
                                   "--check"], cwd=root, capture_output=True, text=True)
        ok = run("examples/candidate.jsonl")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(len(json.loads(ok.stdout)["input_sha256"]), 3)
        self.assertEqual(run("examples/baseline.jsonl").returncode, 1)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bad.jsonl"
            path.write_text('{"id":"x","id":"y","ranked":[]}')
            bad = run(path)
            self.assertEqual(bad.returncode, 2)
            self.assertIn("Duplicate JSON field", bad.stderr)
