"""Contract tests for evaluator-only storage and restricted submissions."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from perfit_bench import suite


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples" / "decisions"


def example(name):
    return [json.loads(line) for line in (EXAMPLES / f"{name}.jsonl").read_text().splitlines()]


class SuiteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "private.sqlite"
        self.cases = example("cases")
        self.base = example("baseline")
        self.tasks = example("tasks")
        self.good = example("candidate")
        self.bad = example("wrong-action")

    def freeze(self, **kwargs):
        return suite.freeze(self.db, self.cases, self.base, self.tasks, **kwargs)

    def test_projection_and_minimal_receipt(self):
        pin = self.freeze()
        for row in suite.export(self.db, pin):
            self.assertEqual(set(row), {"id","available","initial","max_extra",
                                        "actions","documents","query"})
        receipt = suite.submit(self.db, pin, self.good)
        self.assertEqual(set(receipt), {"schema","trial","status","candidate_sha256",
                                        "review_sha256","production_authorized"})
        self.assertFalse(receipt["production_authorized"])
        self.assertEqual(receipt["status"], "needs_blind_review")
        self.assertEqual(suite.audit(self.db, pin, 1)["receipt"], receipt)

    def test_action_and_evidence_must_both_pass(self):
        pin = self.freeze(trials=2)
        self.assertEqual(suite.submit(self.db, pin, self.bad)["status"], "hold")
        result = suite.audit(self.db, pin, 1)["review"]
        self.assertEqual(result["evidence"]["overall"]["candidate"], 2)
        self.assertIn("wrong_actions", result["blockers"])
        self.good[0]["ranked"] = ["order"]
        self.assertEqual(suite.submit(self.db, pin, self.good)["status"], "hold")
        self.assertEqual(suite.audit(self.db, pin, 2)["review"]["decisions"]["candidate"], 1)

    def test_external_agent_consumes_export_only(self):
        pin = self.freeze()
        payload = "".join(json.dumps(row) + "\n" for row in suite.export(self.db, pin))
        run = subprocess.run([sys.executable, "-I", "-S", EXAMPLES / "agent.py"],
                             cwd=self.db.parent, input=payload, capture_output=True,
                             text=True, check=True)
        predictions = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual(predictions, self.good)
        self.assertEqual(suite.submit(self.db, pin, predictions)["status"], "needs_blind_review")

    def test_action_only_improvement(self):
        self.base = self.bad
        pin = self.freeze()
        result = suite.submit(self.db, pin, self.good)
        self.assertEqual(result["status"], "needs_blind_review")

    def test_budget_and_retries(self):
        pin = self.freeze()
        first = suite.submit(self.db, pin, self.bad)
        self.assertEqual(first, suite.submit(self.db, pin, reversed(self.bad)))
        with self.assertRaisesRegex(ValueError, "exhausted"):
            suite.submit(self.db, pin, self.good)
        with self.assertRaises(FileExistsError):
            self.freeze()

    def test_no_self_grading_or_invalid_labels(self):
        self.tasks[0]["expected"] = "invented"
        with self.assertRaises(ValueError):
            self.freeze()
        self.tasks = example("tasks")
        pin = self.freeze()
        for change in ({"expected":"escalate"}, {"action":"other"}, {"score":1}):
            with self.assertRaises(ValueError):
                suite.submit(self.db, pin, [self.good[0] | change, self.good[1]])
        self.assertEqual(suite.submit(self.db, pin, self.good)["trial"], 1)

    def test_per_case_cap_even_when_aggregate_budget_matches(self):
        pin = self.freeze()
        self.good[0]["ranked"].append("dispatch")
        self.good[1]["ranked"] = ["order"]
        suite.submit(self.db, pin, self.good)
        self.assertIn("case_budget", suite.audit(self.db, pin, 1)["review"]["blockers"])

    def test_concurrent_submissions_share_one_budget(self):
        pin = self.freeze()
        def run(rows):
            try:
                return suite.submit(self.db, pin, rows)["trial"]
            except ValueError as error:
                return str(error)

        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(run, [self.good, self.bad]))
        self.assertCountEqual(outcomes, [1, "Submission budget exhausted"])

    def test_pin_and_replay_tampering(self):
        pin = self.freeze()
        with self.assertRaisesRegex(ValueError, "mismatch"):
            suite.submit(self.db, "0" * 64, self.good)
        suite.submit(self.db, pin, self.good)
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        with db:
            db.execute("UPDATE trials SET predictions = '[]'")
        with self.assertRaisesRegex(ValueError, "prediction mismatch"):
            suite.audit(self.db, pin, 1)
        with db:
            db.execute("UPDATE suite SET spec = '{}'")
        with self.assertRaisesRegex(ValueError, "pin"):
            suite.export(self.db, pin)

    def test_evidence_only_cli(self):
        def run(operation, *args):
            return subprocess.run([sys.executable, "-S", "-m", "perfit_bench",
                                   "suite", operation, self.db, *args], cwd=ROOT,
                                  capture_output=True, text=True)

        result = run("freeze", "examples/cases.jsonl", "examples/baseline.jsonl")
        self.assertEqual(result.returncode, 0, result.stderr)
        pin = result.stdout.strip()
        public = run("export", "--pin", pin)
        self.assertEqual(len(public.stdout.splitlines()), 3)
        self.assertNotIn("required", public.stdout)
        held = run("submit", "examples/baseline.jsonl", "--pin", pin, "--check")
        self.assertEqual(held.returncode, 1, held.stderr)
        audit = run("audit", "1", "--pin", pin)
        self.assertEqual(json.loads(audit.stdout)["receipt"], json.loads(held.stdout))
        self.assertEqual(run("submit", "examples/candidate.jsonl", "--pin", pin).returncode, 2)
