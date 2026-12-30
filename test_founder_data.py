"""Synthetic cohort semantics and optional pinned-local-data integration."""

from datetime import date, datetime, timedelta
import unittest
from unittest.mock import patch

import founder_data as data


def row(customer, day, invoice="1", quantity=1, price=1):
    return (invoice, "sku", "item", quantity, day, price, customer, "UK")


class CohortTests(unittest.TestCase):
    def test_week_boundaries_and_full_file_first_purchase(self):
        rows = [
            row("old", date(2010, 12, 1)),
            row("old", data.START),
            row("before", data.START - timedelta(days=1)),
            row("monday", data.START),
            row("sunday", data.START + timedelta(days=6)),
            row("next", data.START + timedelta(days=7)),
            row("last", date(2011, 11, 6)),
            row("last", date(2011, 12, 6)),
            row("outside", date(2011, 11, 7)),
        ]
        result = data._cohorts(reversed(rows))
        self.assertEqual(len(result), 35)
        self.assertEqual(result[0], ("2011-03-07", 2, 0))
        self.assertEqual(result[1], ("2011-03-14", 1, 0))
        self.assertEqual(result[-1], ("2011-10-31", 1, 1))
        self.assertEqual(sum(item[1] for item in result), 4)
        for i, (stamp, _, _) in enumerate(result):
            self.assertEqual(date.fromisoformat(stamp), data.START + timedelta(weeks=i))

    def test_repeat_day_boundaries_and_duplicate_lines(self):
        rows = []
        for offset in (0, 1, 30, 31):
            first = row(str(offset), datetime(2011, 3, 7, 9))
            later = row(str(offset), datetime(2011, 3, 7, 17) + timedelta(days=offset), "2")
            rows.extend([first, first, later, later])
        # Multiple repeat days and invoices still count this customer only once.
        rows.extend([row("1", date(2011, 3, 9), "3"),
                     row("1", date(2011, 3, 9), "4")])
        self.assertEqual(data._cohorts(rows)[0], ("2011-03-07", 4, 2))

    def test_only_positive_dated_purchases_affect_first_and_repeat(self):
        invalid = [
            dict(quantity=0), dict(quantity=-1), dict(price=0), dict(price=-1),
            dict(invoice="C123"), dict(invoice="c123"),
        ]
        rows = [row("buyer", date(2011, 3, 6), **kw) for kw in invalid]
        rows += [row("buyer", None), row("buyer", "2011-03-06"),
                 row(None, data.START), row("", data.START), row("buyer", data.START)]
        rows += [row("buyer", date(2011, 3, 8), **kw) for kw in invalid]
        self.assertEqual(data._cohorts(rows)[0], ("2011-03-07", 1, 0))

    def test_empty_input_retains_all_weeks(self):
        result = data._cohorts([])
        self.assertEqual(len(result), 35)
        self.assertTrue(all(eligible == repeat == 0 for _, eligible, repeat in result))

    def test_load_rejects_unpinned_bytes(self):
        with patch.object(data, "ARCHIVE") as archive:
            archive.read_bytes.return_value = b"not the pinned archive"
            with self.assertRaisesRegex(ValueError, "SHA256"):
                data.load()

    @unittest.skipUnless(data.ARCHIVE.is_file(), "optional local retail.zip is absent")
    def test_local_pinned_integration(self):
        result = data.load()
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 35)
        self.assertEqual(result[0][0], "2011-03-07")
        self.assertEqual(result[-1][0], "2011-10-31")
        self.assertGreater(sum(eligible for _, eligible, _ in result), 0)
        for item in result:
            self.assertIsInstance(item, tuple)
            stamp, eligible, repeat = item
            self.assertEqual(date.fromisoformat(stamp).weekday(), 0)
            self.assertIsInstance(eligible, int)
            self.assertIsInstance(repeat, int)
            self.assertTrue(0 <= repeat <= eligible)


if __name__ == "__main__":
    unittest.main()
