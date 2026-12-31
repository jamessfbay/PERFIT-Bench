import unittest
from unittest.mock import patch

import meta_panel as panel


class PanelTest(unittest.TestCase):
    def test_incomplete_day_is_not_a_negative(self):
        rows = [(dict(hour=str(h), workingday="1", weekday="1", month="1"),
                 int(h == 7), "2012-01-02") for h in range(24)]
        partial = [(x, y, "2012-01-03") for x, y, _ in rows[:7]]
        with patch.object(panel.bike_data, "load", return_value=dict(train=[], validation=[], test=rows+partial)):
            study = panel.build()
            self.assertEqual(study["excluded"], ["2012-01-03"])
            record, = study["records"]
            self.assertEqual(record["rewards"].index(1), 7)
            self.assertNotIn("hour", record["context"])
            self.assertEqual(record["settled_at"] - record["observed_at"], 86399)
            self.assertFalse(record["production_authorized"])
            rows[2][0]["workingday"] = "0"
            with self.assertRaises(ValueError):
                panel.build()
