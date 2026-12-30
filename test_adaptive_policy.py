"""Integration tests on tiny label-flip sequences; no public data or network needed."""
from copy import deepcopy
import os
from pathlib import Path
from types import SimpleNamespace
import unittest

import adaptive_policy
from email_trial import ROOT, component, digest
from outcome_trial import sensitivity

BI = Path(os.getenv("BI_DIR", ROOT.parent / "BI"))
NOX = Path(os.getenv("NOX_DIR", ROOT.parent / "NOX"))
CTO = Path(os.getenv("CTO_DIR", ROOT.parent / "CTOLoopRust"))
MODULES = {
    "guard": BI / "services/api/app/capacity_guard.py",
    "audit": CTO / "tools/allocation_audit.py",
    "kee": ROOT.parent / "LLM-KEE/tools/adaptive_lesson.py",
    "rsi": ROOT.parent / "PERFITRSI/tools/walkforward_audit.py",
    "nox": NOX / "tools/operations/adaptive_review.py",
    "gate": NOX / "tools/operations/outcome_gate.py",
}


def periods():
    return [(f"2025-{i:02d}", dict(baseline=[1., 0., 0.5], candidate=[0., 1., 0.5],
                                    groups=["A"]*3, slots=1, outcomes=[0, 1, 0]))
            for i in range(1, 11)]


@unittest.skipUnless(all(p.is_file() for p in MODULES.values()), "ecosystem checkouts required")
class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.e = SimpleNamespace(**{k: component(p) for k, p in MODULES.items()})

    def replay(self, batches):
        run = adaptive_policy.walk
        return dict(**run(self.e, "a"*64, batches, "baseline", warmup=3),
                    cold=run(self.e, "a"*64, batches[3:], "baseline"))

    def review(self, study):
        result = self.e.nox.review(study, "a"*64, "baseline", self.e.kee, self.e.rsi)
        self.assertFalse(result["production_authorized"])
        return result

    def test_current_labels_do_not_route_current_period_and_loss_rolls_back(self):
        batches = periods()
        original = self.replay(batches)
        batches[4][1]["outcomes"] = [1, 0, 0]
        revised = self.replay(batches)
        self.assertEqual(original["events"][:4], revised["events"][:4])
        self.assertEqual(original["events"][4]["proposal"], revised["events"][4]["proposal"])
        self.assertEqual(revised["rows"][4]["selected"], "guarded")
        self.assertEqual(revised["rows"][5]["selected"], "baseline")
        self.assertIn("recent_decline", revised["events"][5]["proposal"]["tags"])
        self.assertIn("group_regression", self.review(revised)["blockers"])

    def test_prehistory_does_not_inflate_evaluation(self):
        study = self.replay(periods())
        self.assertEqual(study["summary"]["slots"], study["cold"]["summary"]["slots"])
        self.assertEqual(study["summary"]["slots"], 7)
        self.assertEqual(self.review(study)["decision"], "replicate")
        study["rows"][3]["evidence"].append(study["rows"][4]["receipt"])
        self.assertEqual(self.review(study)["blockers"], ["invalid_study"])

    def test_changed_events_and_totals_fail_closed(self):
        original = self.replay(periods())
        for location in ("next", "score", "summary", "evidence"):
            study = deepcopy(original)
            if location == "next":
                study["next"]["production_authorized"] = True
            if location == "score":
                study["events"][-1]["score"]["groups"]["A"]["guarded"]["hits"] = 9
                study["rows"][-1]["receipt"] = digest(study["events"][-1])
            if location == "summary":
                study["cold"]["summary"]["slots"] += 1
            if location == "evidence":
                study["rows"][2]["evidence"] = []
            self.assertEqual(self.review(study)["blockers"], ["invalid_study"])

    def test_loss_vs_stronger_static_policy_blocks_replication(self):
        batches = periods()
        for _, queue in batches:
            queue["groups"] = ["original", "alternative", "alternative"]
        def candidate(warmup):
            return adaptive_policy.walk(self.e, "a"*64, batches[3-warmup:],
                                        "candidate", warmup=warmup)
        study = dict(**candidate(3), cold=candidate(0))
        result = self.e.nox.review(study, "a"*64, "candidate", self.e.kee, self.e.rsi)
        self.assertIn("monthly_loss_vs_static", result["blockers"])
        self.assertNotIn("monthly_regression", result["blockers"])

    def test_independent_rejection_is_fatal(self):
        self.e.audit = SimpleNamespace(verify=lambda *args: False)
        with self.assertRaisesRegex(ValueError, "not certified"):
            self.replay(periods())

    def test_predictions_never_authorize_contact(self):
        report = dict(absolute={}, advantage={}, metric="predictive_ranking")
        observation = sensitivity(self.e.gate, "email", report, 1, 0)
        self.assertEqual(observation["result"]["decision"], "hold")
        self.assertIsNone(observation["result"]["net_absolute"])
