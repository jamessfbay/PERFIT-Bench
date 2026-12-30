"""Synthetic-only contract tests for source_grade."""
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import source_grade as grade


class SourceGradeTests(unittest.TestCase):
    def setUp(self):
        self.tasks = [dict(id=f"task-{i:03}", repo="synthetic/repo") for i in range(136)]
        self.predictions = [dict(id=t["id"], paths={arm: [] for arm in grade.ARMS})
                            for t in self.tasks]
        self.records = [(t["id"], "+++ b/src/main.go\n") for t in self.tasks]
        self.db = Mock()
        self.db.execute.return_value.fetchall.return_value = self.records

    def test_score_contract_and_canonical_digest(self):
        self.predictions[0]["paths"]["semantic"] = ["\u00e9.go", "src/main.go"]
        self.records[1] = (self.tasks[1]["id"], "+++ b/README\n--- a/deleted.go\n")
        result = grade.score(self.db, self.tasks, self.predictions)
        self.assertEqual(set(result), {"submission", "rows", "ranks"})
        canonical = json.dumps(self.predictions, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=True)
        self.assertEqual(result["submission"], hashlib.sha256(canonical.encode()).hexdigest())
        self.assertEqual(len(result["ranks"]), 136)
        self.assertEqual(len(result["rows"]), 136)
        for task, row, ranks in zip(self.tasks, result["rows"], result["ranks"]):
            self.assertEqual(set(row), {"id", "group", "scorable", "hits"})
            self.assertEqual((row["id"], row["group"]), (task["id"], task["repo"]))
            self.assertIs(type(row["scorable"]), bool)
            self.assertEqual(set(row["hits"]), set(grade.ARMS))
            self.assertEqual(set(ranks), set(grade.ARMS))
            self.assertTrue(all(type(v) is int and v in (0, 1) for v in row["hits"].values()))
        self.assertEqual(result["ranks"][0]["semantic"], 2)
        self.assertFalse(result["rows"][1]["scorable"])
        self.assertEqual(result["rows"][1]["hits"], dict.fromkeys(grade.ARMS, 0))
        self.assertEqual(result["ranks"][1], dict.fromkeys(grade.ARMS, 0))

    def test_exact_headers_and_first_match_all_ranks(self):
        pred = self.predictions[0]
        for rank, arm in enumerate(grade.ARMS[:5], 1):
            pred["paths"][arm] = [f"miss/{i}.go" for i in range(rank - 1)] + ["src/main.go"]
        pred["paths"]["routed"] = ["main.go", "src/Main.go", "other.go"]
        diff = "--- a/other.go\n+++ /dev/null\n +++ b/other.go\n+++ b/src/main.go\tstamp\r\n"
        row, ranks = grade.grade_row(self.tasks[0], pred, diff)
        self.assertEqual(list(ranks.values()), [1, 2, 3, 4, 5, 0])
        projected = dict(paths={arm: pred["paths"]["anchor"] for arm in grade.go.ARMS})
        expected = grade.go.grade_row(self.tasks[0], projected, diff)
        self.assertEqual(row["hits"]["anchor"], expected["hits"]["anchor"])
        pred["paths"]["routed"] = ["src/main.go", "second.go"]
        self.assertEqual(grade.grade_row(self.tasks[0], pred, diff + "+++ b/second.go\n")[1]["routed"], 1)

    def test_invalid_panels_before_label_query(self):
        panels = [None, [], self.predictions[:-1], self.predictions[::-1]]
        for change in (None, {}, dict(id=3, paths={}), dict(self.predictions[0], extra=1),
                       dict(self.predictions[0], paths={}), self.predictions[1]):
            panels.append([change] + self.predictions[1:])
        for panel in panels:
            with self.subTest(panel_type=type(panel)), self.assertRaises(ValueError):
                grade.score(self.db, self.tasks, panel)
        self.db.execute.assert_not_called()

    def test_invalid_paths_and_arms(self):
        for names in (None, "a.go", [None], [1], [""], ["a.py"], ["a.GO"], ["/a.go"],
                      ["../a.go"], ["a/./b.go"], ["a//b.go"], ["C:/a.go"], ["a\\b.go"],
                      ["a\x00.go"], ["a\n.go"], ["a\x7f.go"], ["a.go"] * 2,
                      [f"{i}.go" for i in range(6)]):
            predictions = copy.deepcopy(self.predictions)
            predictions[0]["paths"]["graph"] = names
            with self.subTest(names=names), self.assertRaises(ValueError):
                grade.validate(predictions, self.tasks)
        self.predictions[0]["paths"]["extra"] = []
        with self.assertRaises(ValueError):
            grade.validate(self.predictions, self.tasks)

    def test_missing_duplicate_and_invalid_labels(self):
        for records in (self.records[:-1], self.records + self.records[:1],
                        [("unknown", "")] + self.records[1:],
                        [(self.tasks[0]["id"], None)] + self.records[1:]):
            self.db.execute.return_value.fetchall.return_value = records
            with self.assertRaises(ValueError):
                grade.score(self.db, self.tasks, self.predictions)

    def test_run_synthetic_pin_and_panel(self):
        source = Mock()
        source.open.return_value = io.BytesIO(b"synthetic")
        connection = Mock()
        connection.__enter__ = Mock(return_value=self.db)
        connection.__exit__ = Mock(return_value=False)
        with patch.object(grade.go, "SOURCE", source), patch.object(
                grade.go, "PIN", hashlib.sha256(b"synthetic").hexdigest()), patch.object(
                grade.go, "tasks_for", return_value=self.tasks), patch.object(
                grade.go.duckdb, "connect", return_value=connection):
            self.assertEqual(len(grade.run(dict(predictions=self.predictions))["rows"]), 136)
            source.open.return_value = io.BytesIO(b"modified")
            with self.assertRaisesRegex(ValueError, "pin mismatch"):
                grade.run(dict(predictions=self.predictions))

    def test_isolated_cli_rejects_without_data_access(self):
        for raw in ('{', '{}', '[]', '{"predictions":[],"predictions":[]}',
                    '{"predictions":NaN}', '{"predictions":[],"extra":1}'):
            result = subprocess.run([sys.executable, "-I", str(Path(grade.__file__).resolve())],
                                    input=raw, text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(set(json.loads(result.stdout)), {"error"})
            self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
