import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from dev_probe_judge import judge


def encode(value):
    return json.dumps(value, indent=2).encode() + b"\n"


def fixture():
    scopes = ("available_total", "none", "single", "pair", "dense_context", "dense")
    policies = [dict.fromkeys(scopes, "adaptive") for _ in range(3)]
    policies[1]["pair"] = "lead"
    policies[2]["pair"] = "keep"
    paths = {"keep": ["table_0"], "adaptive": ["table_0", "text_0"],
             "lead": ["table_0", "text_1"], "total": ["table_0"],
             "adjacent": ["table_0"], "lexical": ["table_0", "text_1"]}
    plan = {"scope": "pair", "paths": paths,
            "submitted": [paths[p["pair"]] for p in policies]}
    return {"indices": [1], "plans": [plan], "policies": policies}


class DevProbeJudge(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(pre_text=["a"], post_text=[], table=[["b"]],
                 qa={"gold_inds": {"table_0": "b"}}),
            dict(pre_text=["a"], post_text=["c"] * 5, table=[["b"]],
                 qa={"gold_inds": {"table_0": "b", "text_1": "c"}}),
        ]
        self.dataset = encode(self.rows)
        self.pin = hashlib.sha256(self.dataset).hexdigest()

    def invoke(self, raw, pin):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "finqa.json"
            path.write_bytes(self.dataset)
            script = Path(__file__).with_name("dev_probe_judge.py")
            return subprocess.run([sys.executable, "-I", script, path, pin],
                                  input=raw, capture_output=True)

    def test_cli_scores_all_paths_in_panel_order_and_hashes_raw_input(self):
        packet = fixture()
        packet["indices"].append(0)
        packet["plans"].append(dict(scope="none", paths=dict.fromkeys(
            packet["plans"][0]["paths"], ["table_0"]), submitted=[["table_0"]] * 3))
        raw = encode(packet)
        result = self.invoke(raw, self.pin)
        self.assertEqual(result.returncode, 0, result.stderr)
        hits = dict(keep=0, adaptive=0, lead=1, total=0, adjacent=0, lexical=1)
        self.assertEqual(json.loads(result.stdout), {
            "submission": hashlib.sha256(raw).hexdigest(),
            "rows": [dict(scope="pair", arms=[0, 1, 0], hits=hits),
                     dict(scope="none", arms=[1, 1, 1], hits=dict.fromkeys(hits, 1))]})

    def test_cli_rejects_changed_pin_or_ambiguous_json_without_receipt(self):
        raw = encode(fixture())
        duplicate = b'{"indices":[1],' + raw[1:]
        for data, pin in [(raw, "0" * 64), (duplicate, self.pin), (raw + raw, self.pin)]:
            result = self.invoke(data, pin)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")

    def reject(self, packet):
        with self.assertRaises(ValueError):
            judge(self.dataset, self.pin, encode(packet))

    def test_indices_are_unique_in_range_integers(self):
        for indices in ([], [1, 1], [True], [1.0], ["1"], [-1], [2], "1"):
            packet = fixture()
            packet["indices"] = indices
            packet["plans"] *= len(indices)
            self.reject(packet)
        self.reject(dict(fixture(), plans=[]))

    def test_exact_fields_and_domains_including_unused_routes(self):
        packet = fixture()
        self.reject(dict(packet, hits={}))
        self.reject(dict(packet, policies=packet["policies"][:2]))
        for field, value in [("scope", "unknown"), ("scope", []), ("arms", [1, 1, 1])]:
            packet = fixture()
            packet["plans"][0][field] = value
            self.reject(packet)
        for field, value in [("unknown", "lead"), ("dense", "unknown"), ("dense", True)]:
            packet = fixture()
            packet["policies"][2][field] = value
            self.reject(packet)
        packet = fixture()
        del packet["plans"][0]["paths"]["total"]
        self.reject(packet)

    def test_assignment_is_by_ranked_ids_even_for_equal_scores(self):
        packet = fixture()
        submitted = packet["plans"][0]["submitted"]
        submitted.reverse()
        self.reject(packet)
        submitted.pop()
        self.reject(packet)

    def test_validates_unassigned_paths_against_selected_row_and_prefix(self):
        for ranking in ([], "table_0", ["text_1"], ["table_0", 1], ["table_0", "table_0"],
                        ["table_0", "text_6"], ["table_0", "text_1", "text_2"]):
            packet = fixture()
            packet["plans"][0]["paths"]["total"] = ranking
            self.reject(packet)
        packet = fixture()
        packet["indices"] = [0]
        self.reject(packet)

    def test_five_baseline_ids_plus_one_probe(self):
        packet = fixture()
        plan = packet["plans"][0]
        prefix = [f"text_{i}" for i in range(5)]
        plan["paths"] = dict.fromkeys(plan["paths"], prefix + ["table_0"])
        plan["paths"]["keep"] = prefix
        plan["submitted"] = [plan["paths"]["adaptive"]] * 2 + [prefix]
        self.assertEqual(judge(self.dataset, self.pin, encode(packet))["rows"][0]["arms"],
                         [1, 1, 0])
        prefix.append("table_0")
        self.reject(packet)

    def test_only_selected_rows_need_valid_labels(self):
        for labels in ({}, {"table_1": "missing"}, ["text_0"]):
            self.rows[0]["qa"]["gold_inds"] = labels
            data = encode(self.rows)
            pin = hashlib.sha256(data).hexdigest()
            judge(data, pin, encode(fixture()))
            with self.assertRaisesRegex(ValueError, "evidence labels"):
                judge(data, pin, encode(dict(fixture(), indices=[0])))
