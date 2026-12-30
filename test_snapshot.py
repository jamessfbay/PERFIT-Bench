from dataclasses import FrozenInstanceError
from pathlib import Path
import sqlite3
import tempfile
import unittest

from perfit_bench import suite
from perfit_bench.snapshot import VerifiedStream
from test_suite import example


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "trials.sqlite"
        self.pin = suite.freeze(self.path, example("cases"), example("baseline"),
                                example("tasks"), trials=2)
        self.stream = VerifiedStream(self.path, self.pin)
        self.rows = example("candidate")
        self.first = self.stream.submit(self.rows)
        self.parent = self.first["receipt"]["review_sha256"]

    def test_partial_update_matches_independent_full_replay(self):
        with self.assertRaises(FrozenInstanceError):
            self.stream.snapshot.cases[0].prefix = ()
        self.rows[0]["action"] = "monitor"
        result = self.stream.submit(self.rows[:1], parent=self.parent, delta=True)
        self.assertEqual(result["changed"], 1)
        self.assertEqual(result["audited"], 2)
        self.assertIn("wrong_actions",result["review"]["blockers"])
        self.assertEqual(result["receipt"],suite.submit(self.path,self.pin,self.rows))
        with self.assertRaisesRegex(ValueError,"Stale"):
            self.stream.submit([], parent=self.parent, delta=True)

    def test_bad_deltas_do_not_change_parent(self):
        for changes in ([self.rows[0]]*2,[dict(self.rows[0],id="unknown")],
                        [dict(self.rows[0],ranked=["invalid"])],[dict(self.rows[0],action="unknown")]):
            with self.assertRaises(ValueError):
                self.stream.submit(changes, parent=self.parent, delta=True)
        result = self.stream.submit(self.rows[::-1], parent=self.parent)
        self.assertEqual(result["receipt"],self.first["receipt"])
        self.assertEqual(result["changed"],0)

    def test_cache_hit_cannot_hide_tampering(self):
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        with db:
            db.execute("UPDATE trials SET predictions='[]'")
        with self.assertRaisesRegex(ValueError,"prediction mismatch"):
            self.stream.submit([],parent=self.parent,delta=True)
        with db:
            db.execute("UPDATE suite SET spec='{}'")
        with self.assertRaisesRegex(ValueError,"pin mismatch"):
            self.stream.submit([],parent=self.parent,delta=True)
