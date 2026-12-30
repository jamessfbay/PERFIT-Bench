"""Contract checks for the development-only path scorer."""
import hashlib
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

import engineering_paths as paths


ARMS = ("explicit", "frequency", "lexical", "structure", "hybrid")


def prediction(iid, names=()):
    return dict(id=iid, paths={arm: list(names) for arm in ARMS})


def cli(request, status=0):
    raw = request if isinstance(request, str) else json.dumps(request)
    proc = subprocess.run([sys.executable, "-I", paths.__file__], input=raw,
                          text=True, capture_output=True, check=False)
    if proc.returncode != status:
        raise AssertionError(f"unexpected exit {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout)


class EngineeringPathsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cli({"op": "prepare"})
        cls.tasks = cls.data["tasks"]

    def test_pinned_tasks_and_pilot_votes(self):
        self.assertEqual(set(self.data), {"tasks", "frequency"})
        self.assertEqual([t["split"] for t in self.tasks], ["pilot"] * 200 + ["holdout"] * 64)
        self.assertEqual(len({t["id"] for t in self.tasks}), 264)
        for task in self.tasks:
            self.assertEqual(set(task), {"id", "repo", "language", "base", "question", "split"})
            self.assertRegex(task["base"], r"^[0-9a-f]{40}$")
        remotion = {t["id"]: t["base"] for t in self.tasks if t["repo"] == "remotion-dev/remotion"}
        self.assertEqual(remotion, {
            "remotion-dev__remotion-5529": "e6563480623e4e48d23a2fd6b8060cd46f1a01e0",
            "remotion-dev__remotion-5532": "1a5b2c249083b4234afd8c7617ec35e1e91c6789",
        })
        freq = self.data["frequency"]
        self.assertEqual({lang: sum(v.values()) for lang, v in freq.items()}, {"rust": 311, "ts": 320})
        for lang, votes in freq.items():
            for name in votes:
                self.assertNotIn("/", name)
                self.assertTrue(name.endswith(paths.swe.EXTENSIONS[lang]))

    def test_subset_digest_and_order(self):
        tasks = [self.tasks[-1], self.tasks[200]]
        predictions = [prediction(t["id"], ["src/\u00e9.rs"]) for t in tasks]
        result = cli(dict(op="score", predictions=predictions))
        canonical = json.dumps(predictions, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        self.assertEqual(set(result), {"submission", "rows"})
        self.assertEqual(result["submission"], hashlib.sha256(canonical.encode()).hexdigest())
        for row, task in zip(result["rows"], tasks, strict=True):
            self.assertEqual(set(row), {"id", "group", "hits", "scorable"})
            self.assertEqual((row["id"], row["group"]), (task["id"], task["repo"]))
            self.assertIsInstance(row["scorable"], bool)
            self.assertEqual(tuple(row["hits"]), ARMS)
            self.assertEqual(row["hits"], dict.fromkeys(ARMS, 0))

    def test_exact_paths_and_non_scorable(self):
        tasks = [dict(id=i, repo="repo") for i in ("a", "b")]
        pred = prediction("a")
        pred["paths"].update(explicit=["entry.ts"], frequency=["other/entry.ts"],
                             lexical=["src/Entry.ts"], structure=["src/entry.ts"],
                             hybrid=["a.ts", "b.ts", "c.ts", "d.ts", "src/entry.ts"])
        with patch.object(paths.swe, "files_for", return_value={"a": ["src/entry.ts"], "b": []}):
            rows = paths.score(None, tasks, [pred, prediction("b")])["rows"]
        self.assertEqual(rows[0]["hits"], dict(zip(ARMS, [0, 0, 0, 1, 1])))
        self.assertIs(rows[0]["scorable"], True)
        self.assertEqual(rows[1]["hits"], dict.fromkeys(ARMS, 0))
        self.assertIs(rows[1]["scorable"], False)

    def test_invalid_predictions(self):
        for names in ([""], ["../a"], ["a/./b"], ["a//b"], ["a/"], ["/a"], ["C:/a"],
                      ["a\\b"], ["a\0b"], [1], ["a", "a"], list("abcdef")):
            with self.subTest(names=names), self.assertRaises(ValueError):
                paths.validate([prediction("x", names)], {"x"})
        for preds in ([], [prediction("x"), prediction("x")], [prediction("z")],
                      [dict(id="x", paths={})], [dict(prediction("x"), extra=True)]):
            with self.assertRaises(ValueError):
                paths.validate(preds, {"x"})
        for req in ('{"op":"prepare","op":"prepare"}', {"op": "prepare", "extra": 1},
                    dict(op="score", predictions=[prediction(self.tasks[0]["id"])])):
            self.assertEqual(set(cli(req, status=1)), {"error"})

    def test_pins_required_before_either_operation(self):
        with patch.dict(paths.swe.PINS, {"rust.parquet": "0" * 64}):
            for req in (dict(op="prepare"), dict(op="score", predictions=[])):
                with self.assertRaisesRegex(ValueError, "pin mismatch"):
                    paths.run(req)
