"""Contract checks for the offline Go panel and its isolated CLI."""
import hashlib
import json
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import go_paths as go


ARMS = ("lexical", "hybrid", "structure", "rrf", "anchor")


def prediction(iid):
    return dict(id=iid, paths={arm: [] for arm in ARMS})


def cli(request, status=0):
    raw = request if isinstance(request, str) else json.dumps(request)
    proc = subprocess.run([sys.executable, "-I", go.__file__], input=raw,
                          text=True, capture_output=True, check=False)
    if proc.returncode != status:
        raise AssertionError(f"unexpected exit {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


class GoPathsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cli({"op": "prepare"})
        cls.tasks = cls.data["tasks"]

    def test_prepare_only_eligible_public_fields(self):
        self.assertEqual(set(self.data), {"tasks", "pin"})
        self.assertEqual(self.data["pin"],
                         "76d2b5dff0f3fac8303d30fa85495539e487d25974ad7c21cd21a545cb4756e2")
        with go.duckdb.connect(":memory:") as db:
            eligible = db.execute(go.swe.ELIGIBLE, [str(go.SOURCE)]).fetchall()
            bases = dict(db.execute("SELECT instance_id, base_commit FROM read_parquet(?)",
                                    [str(go.SOURCE)]).fetchall())
        self.assertEqual(len(self.tasks), 136)
        self.assertEqual(self.tasks, [
            dict(id=iid, repo=repo, language="go", question=issue, base=bases[iid])
            for iid, repo, issue in eligible
        ])

    def test_score_complete_ordered_panel_and_digest(self):
        predictions = [prediction(task["id"]) for task in self.tasks]
        predictions[0]["paths"]["rrf"] = ["unseen/\u00e9.go"]
        result = cli(dict(op="score", predictions=predictions))
        canonical = json.dumps(predictions, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        self.assertEqual(set(result), {"submission", "rows"})
        self.assertEqual(result["submission"], hashlib.sha256(canonical.encode()).hexdigest())
        self.assertEqual(sum(row["scorable"] for row in result["rows"]), 130)
        for row, task in zip(result["rows"], self.tasks, strict=True):
            self.assertEqual(set(row), {"id", "group", "scorable", "hits"})
            self.assertEqual((row["id"], row["group"]), (task["id"], task["repo"]))
            self.assertIsInstance(row["scorable"], bool)
            self.assertEqual(tuple(row["hits"]), ARMS)
            self.assertEqual(row["hits"], dict.fromkeys(ARMS, 0))
            self.assertTrue(all(type(hit) is int for hit in row["hits"].values()))

    def test_only_exact_go_headers_hit(self):
        task = dict(id="x", repo="repo")
        pred = prediction("x")
        pred["paths"].update(lexical=["file.go"], hybrid=["src/File.go"],
                             structure=["other/file.go", "src/file.GO", "README"],
                             rrf=["main.go"], anchor=["a", "b", "c", "d", "src/file.go"])
        diff = "--- a/file.go\n+++ /dev/null\n+++ b/README\n+++ b/src/file.GO\n"
        row = go.grade_row(task, pred, diff)
        self.assertIs(row["scorable"], False)
        self.assertEqual(row["hits"], dict.fromkeys(ARMS, 0))
        row = go.grade_row(task, pred, diff + "+++ b/src/file.go\tstamp\n+++ b/main.go\r\n")
        self.assertIs(row["scorable"], True)
        self.assertEqual(row["hits"], dict(zip(ARMS, [0, 0, 0, 1, 1])))

    def test_invalid_panels_rejected_before_label_query(self):
        db = Mock()
        a, b = [prediction(t["id"]) for t in self.tasks[:2]]
        for panel in (None, [], [a], [a, b, a], [b, a], [a, a], [a, prediction("unknown")],
                      [a, None], [a, dict(b, extra=True)], [a, dict(b, paths={})],
                      [a, dict(b, paths=dict(b["paths"], extra=[]))]):
            with self.subTest(panel=panel), self.assertRaises(ValueError):
                go.score(db, self.tasks[:2], panel)
        db.execute.assert_not_called()

    def test_invalid_paths(self):
        pred = prediction(self.tasks[0]["id"])
        for names in ("a.go", [None], [""], [" "], ["../a"], ["a/./b"], ["a//b"], ["a/"],
                      ["/a"], ["C:/a"], ["a\\b"], ["a\0b"], ["a\nb"], ["a", "a"], list("abcdef")):
            pred["paths"]["anchor"] = names
            with self.subTest(names=names), self.assertRaises(ValueError):
                go.validate([pred], self.tasks[:1])

    def test_cli_fails_closed(self):
        for req in ("{", '{"op":"prepare","op":"prepare"}', {"op": "prepare", "extra": 1},
                    {"op": "score", "predictions": [prediction(self.tasks[0]["id"])]}):
            self.assertEqual(set(cli(req, status=1)), {"error"})

    def test_pin_required_for_both_operations(self):
        with patch.object(go, "PIN", "0" * 64):
            for request in (dict(op="prepare"), dict(op="score", predictions=[])):
                with self.assertRaisesRegex(ValueError, "pin mismatch"):
                    go.run(request)
