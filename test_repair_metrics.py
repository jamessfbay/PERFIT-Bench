"""Offline tests for descriptive repair metrics."""

import copy
import unittest

from repair_metrics import summarize


def row(index=1, **changes):
    result = {
        "case": f"case-{index}", "repo": "owner/repo", "language": "go",
        "outcome": "first", "evidence": f"{index:064x}", "scope": "package",
        "failure_tags": [],
    }
    result.update(changes)
    return result


class RepairMetricsTests(unittest.TestCase):
    def test_counts_rates_groups_and_no_mutation(self):
        outcomes = ("first", "model_retry", "assisted_retry", "failed", "unverified")
        rows = [row(i, outcome=value, language="go" if i < 2 else "rust")
                for i, value in enumerate(outcomes)]
        original = copy.deepcopy(rows)
        result = summarize(rows)
        self.assertEqual(set(result), {"overall", "languages"})
        metrics = result["overall"]
        self.assertEqual(set(metrics), {"total", *outcomes, "autonomous_rate",
                                       "first_rate", "verified_rate", "autonomous_interval"})
        self.assertEqual(metrics["total"], 5)
        for key in ("total", *outcomes):
            self.assertIs(type(metrics[key]), int)
        for outcome in outcomes:
            self.assertEqual(metrics[outcome], 1)
        self.assertEqual(metrics["autonomous_rate"], 0.4)
        self.assertEqual(metrics["first_rate"], 0.2)
        self.assertEqual(metrics["verified_rate"], 0.6)
        self.assertAlmostEqual(metrics["autonomous_interval"][0], 0.11762077423264783)
        self.assertAlmostEqual(metrics["autonomous_interval"][1], 0.769275718723987)
        self.assertEqual(result["languages"]["go"]["autonomous_rate"], 1.0)
        self.assertEqual(result["languages"]["rust"]["autonomous_rate"], 0.0)
        self.assertEqual(rows, original)

    def test_singleton_interval_boundaries(self):
        for outcome, expected in (("first", [0.20654931437723745, 1.0]),
                                  ("unverified", [0.0, 0.7934506856227626])):
            with self.subTest(outcome=outcome):
                result = summarize([row(outcome=outcome)])
                self.assertEqual(set(result["languages"]), {"go"})
                interval = result["overall"]["autonomous_interval"]
                self.assertIsInstance(interval, list)
                for actual, bound in zip(interval, expected):
                    self.assertAlmostEqual(actual, bound)

    def test_global_duplicates(self):
        for language in ("go", "rust"):
            for changes in ({"case": "case-1"}, {"evidence": f"{1:064x}"}):
                with self.subTest(language=language, changes=changes):
                    with self.assertRaises(ValueError):
                        summarize([row(), row(2, language=language, **changes)])

    def test_invalid_containers_and_keys(self):
        for value in (None, [], (), [None], [dict(row(), extra=1)],
                      [{key: value for key, value in row().items() if key != "scope"}]):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    summarize(value)

    def test_invalid_fields(self):
        invalid = {
            "case": ("", "  ", 1),
            "repo": ("owner", "/repo", "owner/", "a/b/c", "a /b", None),
            "language": ("python", "Go", []),
            "outcome": ("success", "FIRST", []),
            "evidence": ("a" * 63, "A" * 64, "g" * 64, 1),
            "scope": ("all", [], "Package"),
            "failure_tags": ((), "tag", ["Bad"], ["a-b"], [""], ["a__b"],
                             ["a", "a"], [1], [[]]),
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError):
                        summarize([row(**{field: value})])

    def test_valid_scopes_and_tags(self):
        rows = [row(i, scope=scope, failure_tags=["compile_error", "timeout"])
                for i, scope in enumerate(("package", "subset", "repository"))]
        self.assertEqual(summarize(rows)["overall"]["total"], 3)


if __name__ == "__main__":
    unittest.main()
