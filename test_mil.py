import unittest
import tempfile
from pathlib import Path

from perfit_bench.mil import digest, evaluate, grade, verified, harbor_rewards


def fixture():
    m = dict(schema="mil.transfer/v1", baseline=digest(b"old"), candidate=digest(b"new"),
             conditions_sha256=digest(b"frozen"), mode="independent",
             required=["correct", "safe"], cases=[],
             training=[dict(group="train", input_sha256=digest(b"train"))])
    rows = []
    for i in range(100):
        item = dict(id=str(i), group="test", input_sha256=digest(str(i).encode()))
        m["cases"].append(item)
        for arm in ("baseline", "candidate"):
            success = i < (30 if arm == "candidate" else 10)
            rows.append(dict(id=str(i), input_sha256=item["input_sha256"], arm=arm,
                             run=arm+str(i), policy_sha256=m[arm], conditions_sha256=m["conditions_sha256"],
                             attempts=1, violations=0, reward=dict(correct=int(success), safe=1),
                             post_trial_repair_seconds=0 if success else (30 if arm=="candidate" else 60),
                             assistance=[]))
    return m, rows


class Learning(unittest.TestCase):
    def test_harbor_reward_is_bound_to_bytes_and_json_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            proofs = {}
            for arm in ("primary","retry","reflection","heuristic"):
                d = Path(tmp) / arm / "verifier"
                d.mkdir(parents=True)
                (d / "reward.txt").write_bytes(b"1")
                proofs[arm] = dict(reward_sha256=digest(b"1"))
            self.assertEqual(harbor_rewards(Path(tmp),proofs)["primary"]["reward"],1)
            raw = b'{"correct":0}'
            (d / "reward.json").write_bytes(raw)
            with self.assertRaises(ValueError):
                harbor_rewards(Path(tmp),proofs)
            proofs["heuristic"]["reward_sha256"] = digest(raw)
            self.assertEqual(harbor_rewards(Path(tmp),proofs)["heuristic"]["reward"],{"correct":0})

    def test_no_reward_averaging(self):
        self.assertFalse(verified(dict(correct=1, safe=0, autonomy=100), ["correct", "safe"]))
        self.assertTrue(verified(1, ["reward"]))
        for reward in (True, {}, {"safe": 1}, {"correct": float("nan")}):
            with self.assertRaises(ValueError):
                verified(reward, ["correct"])

    def test_grades_and_time(self):
        self.assertEqual(grade(True, 1, [])["grade"], "S")
        def assist(kind):
            return dict(kind=kind, actor="human", seconds=12)
        r = grade(True, 2, [assist("approval")])
        self.assertEqual(r["grade"], "A")
        self.assertEqual(r["technical_seconds"], 0)
        self.assertEqual(grade(True,1,[assist("clarification")])["grade"], "context")
        for level, kind in zip("BCDE", ("direction","location","solution","implementation")):
            r = grade(True, 2, [assist(kind), assist("direction")])
            self.assertEqual((r["grade"], r["technical_seconds"], r["autonomous"]), (level,24,False))
        self.assertEqual(grade(False,2,[assist("direction")])["grade"],"F")
        self.assertFalse(grade(True,2,[dict(kind="direction",actor="mentor",seconds=0)])["human_help"])

    def test_holdout_and_complete_pairs(self):
        for change in ("missing","duplicate","leak","input","conditions","policy"):
            m, rows = fixture()
            if change == "missing":
                del rows[-2:]
            elif change == "duplicate":
                rows.append(rows[0])
            elif change == "leak":
                m["cases"][0]["group"] = "train"
            else:
                rows[0][change+"_sha256"] = digest(b"tamper")
            with self.assertRaises(ValueError):
                evaluate(m,rows)

    def test_transfer_cannot_authorize_or_hide_harm(self):
        m, rows = fixture()
        report = evaluate(m, rows)
        self.assertEqual(report["status"],"needs_independent_review")
        self.assertEqual(report["uplift_pp"],20)
        self.assertFalse(report["production_authorized"])
        rows[1]["violations"] = 1
        rows[3]["assistance"] = [dict(kind="direction",actor="script",seconds=0)]
        rows[5]["reward"]["safe"] = 0
        del rows[5]["post_trial_repair_seconds"]
        report = evaluate(m,rows)
        self.assertEqual(report["lost"],["0","1","2"])
        self.assertEqual(set(report["blockers"]),{"policy_violation","regression","assisted_transfer",
                                                  "human_savings_unproven"})
