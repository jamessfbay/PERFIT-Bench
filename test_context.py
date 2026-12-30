import unittest

from check_context import blockers
from context_reports import page


class ContextTests(unittest.TestCase):
    def test_no_lead_in_from_after_table_or_blank(self):
        for pre in ([], ["notes", "  "]):
            query = page(dict(pre_text=pre, post_text=["after"], table=[["year"], ["42"]]), [])
            self.assertIsNone(query["tables"][0]["lead_in_id"])

    def test_no_labels_sent(self):
        row = dict(pre_text=["units"], post_text=["note"], table=[["year"], ["42"]],
                   qa={"answer": "42", "gold_inds": {"text_0": "units"}})
        self.assertEqual(page(row, ["table_1"]), dict(
            ranked=["table_1"], prose_ids=["text_0", "text_1"],
            tables=[dict(header_id="table_0", row_ids=["table_1"], lead_in_id="text_0")]))

    def test_aggregate_gain_cannot_mask_regression_or_missing_slice(self):
        gain = dict(n=10, numeric=3, context=6)
        result = dict(numeric=9, context=18, other_issuers=gain,
                      groups={g: gain for g in ("text", "table", "table+text")})
        self.assertEqual(blockers(result), [])
        result["groups"]["text"] = dict(gain, context=2)
        del result["other_issuers"]
        self.assertEqual(blockers(result), ["regression:text", "missing:other_issuers"])
