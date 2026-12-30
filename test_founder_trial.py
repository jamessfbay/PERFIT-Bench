import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from founder_trial import ROOT, component, replay

GATE = Path(os.getenv("NOX_DIR", ROOT.parent / "NOX")) / "tools/operations/founder_gate.py"
WIDGET = Path(os.getenv("BI_DIR", ROOT.parent / "BI")) / "landing/founder-check.js"


@unittest.skipUnless(GATE.is_file(), "requires sibling NOX founder gate")
class FounderTrials(unittest.TestCase):
    def setUp(self):
        self.gate = component(GATE)
        self.rows = [(f"2011-03-{d:02}", 100, 25) for d in (7, 14, 21, 28)]
        self.rows += [(f"2011-04-{d:02}", 100, 10) for d in (4, 11, 18, 25)]

    def test_six_week_lag_and_boundary(self):
        self.rows[1] = ("2011-03-14", 100, 50)
        self.rows[-1] = ("2011-04-25", 100, 25)
        result = replay(self.rows, self.gate)
        self.assertEqual(result["point"], dict(flagged=2, confirmed=1, false_flags=1, missed=0))
        self.assertEqual(result["conservative"], dict(flagged=1, confirmed=1, false_flags=0, missed=0))
        self.assertFalse(result["commercial_validation"])
        self.assertFalse(result["production_authorized"])

    def test_missing_week_does_not_change_horizon(self):
        with self.assertRaises(ValueError):
            replay(self.rows[:2] + self.rows[3:], self.gate)
        self.rows[0] = ("2011-03-07", 0, 0)
        self.assertEqual(replay(self.rows, self.gate)["skipped"], 1)

    @unittest.skipUnless(WIDGET.is_file() and shutil.which("node"), "requires BI widget and node")
    def test_widget_parity(self):
        cases = [dict(eligible=n, repeat=k, gross=300000, refunds=20000, costs=cost)
                 for n in (0, 1, 10, 30, 100, 500) for k in range(n + 1)
                 for cost in (None, 180000, 280000)]
        js = """const {evaluate} = require(process.argv[1]);
        const rows = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
        console.log(JSON.stringify(rows.map(evaluate)));"""
        output = subprocess.run(["node", "-e", js, str(WIDGET.resolve())],
                                input=json.dumps(cases), capture_output=True, text=True,
                                check=True, timeout=30)
        for case, actual in zip(cases, json.loads(output.stdout), strict=True):
            expected = self.gate.evaluate(case)
            for key, value in expected.items():
                if isinstance(value, float):
                    self.assertAlmostEqual(actual[key], value, places=12)
                else:
                    self.assertEqual(actual[key], value)
