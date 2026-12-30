"""Contract tests against the local frozen SWE inputs and synthetic predictions."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import transfer_swe as swe


def cli(request, status=0):
    proc = subprocess.run([sys.executable, "-I", str(Path(swe.__file__))],
                          input=json.dumps(request), capture_output=True, text=True, check=False)
    if proc.returncode != status:
        raise AssertionError(f"unexpected exit code {proc.returncode}")
    return json.loads(proc.stdout)


def prediction(iid, names=()):
    return {"id": iid, "paths": {arm: list(names) for arm in swe.ARMS}}


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cli({"op": "prepare"})

    def test_prepare(self):
        data = self.data
        self.assertEqual(set(data), {"train", "holdout", "files", "files_by_id", "pins"})
        self.assertEqual(data["pins"], swe.PINS)
        train, holdout = data["train"], data["holdout"]
        self.assertEqual((len(train), len(holdout)), (200, 64))
        self.assertEqual(len({t["id"] for t in train + holdout}), 264)
        self.assertEqual(len({t["question"] for t in train + holdout}), 264)
        for t in train + holdout:
            self.assertEqual(set(t), {"id", "group", "question", "language", "repo"})
            self.assertTrue(t["group"] == t["repo"] and t["group"] and t["id"])
        pilot = json.loads((swe.DATA / "swe-200.json").read_bytes())
        self.assertEqual([t["id"] for t in train], [t["id"] for t in pilot])
        self.assertEqual(set(data["files_by_id"]), {t["id"] for t in train})
        for lang, count in (("rust", 321), ("ts", 342)):
            vocab = set()
            for t in train:
                if t["language"] == lang:
                    paths = data["files_by_id"][t["id"]]
                    self.assertTrue(paths == sorted(set(paths)))
                    self.assertTrue(all(p.endswith(swe.EXTENSIONS[lang]) for p in paths))
                    vocab.update(paths)
            self.assertEqual(len(vocab), count)
            self.assertTrue(data["files"][lang] == sorted(vocab))

    def test_grade_complete_splits(self):
        for split, count in (("train", 187), ("holdout", 60)):
            tasks = self.data[split][::-1]
            predictions = [prediction(t["id"]) for t in tasks]
            for pred in predictions:
                paths = self.data["files_by_id"].get(pred["id"])
                if paths:
                    pred["paths"]["hybrid"] = [paths[0].split("/")[-1]]
            predictions[0]["paths"]["coverage"] = ["unseen-\u00e9.ts"]
            result = cli(dict(op="grade", split=split, predictions=predictions))
            self.assertEqual(set(result), {"rows", "scorable", "submission"})
            canonical = json.dumps(predictions, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            self.assertEqual(result["submission"], hashlib.sha256(canonical.encode()).hexdigest())
            self.assertEqual(result["scorable"], count)
            for row, task, pred in zip(result["rows"], tasks, predictions, strict=True):
                self.assertEqual(list(row["hits"]), ["baseline", "lexical", "structure", "hybrid", "coverage"])
                hits = dict.fromkeys(swe.ARMS, 0)
                hits["hybrid"] = int(bool(pred["paths"]["hybrid"]))
                self.assertEqual(row, dict(id=task["id"], group=task["repo"], hits=hits))

    def test_patch_filter_and_unseen_basename(self):
        diff = "--- a/old.rs\n+++ b/src/new.rs\r\n+++ b/a.ts\tstamp\n+++ b/a.ts\n+++ b/a.tsx\n+++ b/x.js"
        self.assertEqual(swe.patch_paths(diff, "rust"), ["src/new.rs"])
        self.assertEqual(swe.patch_paths(diff, "ts"), ["a.ts", "a.tsx"])
        with patch.object(swe, "files_for", return_value={"x": ["dir/novel.ts"], "y": []}):
            tasks = [dict(id=k, group="opaque") for k in ("x", "y")]
            result = swe.grade(None, tasks, [prediction(k, ["novel.ts"]) for k in ("x", "y")])
            self.assertEqual(result["scorable"], 1)
            self.assertEqual(result["rows"][0]["hits"], dict.fromkeys(swe.ARMS, 1))
            self.assertEqual(result["rows"][1]["hits"], dict.fromkeys(swe.ARMS, 0))

    def test_invalid_submissions(self):
        for names in ([""], ["a/b"], ["a\\b"], ["a", "a"], [1], list("abcdef")):
            with self.assertRaises(ValueError):
                swe.validate([prediction("x", names)], {"x"})
        for invalid in ([], [prediction("x"), prediction("x")], [prediction("x"), prediction("z")],
                        [prediction("x"), {"id": "y", "paths": {}}]):
            with self.assertRaises(ValueError):
                swe.validate(invalid, {"x", "y"})
        error = cli(dict(op="grade", split="holdout", predictions=[]), status=1)
        self.assertEqual(set(error), {"error"})

    def test_pin_mismatch(self):
        for name in swe.PINS:
            with patch.dict(swe.PINS, {name: "0" * 64}), self.assertRaisesRegex(ValueError, "pin mismatch"):
                swe.run({"op": "prepare"})
