"""Synthetic fixtures only; no local dataset required."""

import csv
from datetime import date
import calendar
import hashlib
from pathlib import Path
import tempfile
import unittest

from hotel_data import load


def row(year=2016, month="June", day=1, lead=0, week=1, weekend=0, label=0):
    try:
        status = date(year, list(calendar.month_name).index(month), day).isoformat()
    except (ValueError, TypeError):
        status = "invalid"
    return {
        "reservation_status_date": status,
        "hotel": "City Hotel", "is_canceled": label, "lead_time": lead,
        "arrival_date_year": year, "arrival_date_month": month,
        "arrival_date_day_of_month": day, "stays_in_week_nights": week,
        "stays_in_weekend_nights": weekend, "reservation_status": "ignored",
    }


class HotelDataTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "hotels.csv"

    def fixture(self, *rows):
        with self.path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=row().keys())
            writer.writeheader()
            writer.writerows(rows)
        return load(self.path, hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_hash_checked_before_decoding(self):
        self.path.write_bytes(b"\xff")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            load(self.path, "0" * 64)

    def test_labels_must_be_observable_before_next_window(self):
        result = self.fixture(dict(row(), reservation_status_date="2016-10-01"),
                              dict(row(2016, "October"), reservation_status_date="2017-04-01"),
                              dict(row(), reservation_status_date="2015-01-01"))
        self.assertFalse(any(result.values()))

    def test_booking_windows_include_endpoints_and_exclude_gaps(self):
        result = self.fixture(
            row(2015, "July", 1, 1), row(2015, "July", 1),
            row(2016, "July", 1, 1), row(2016, "July", 1),
            row(2016, "October", 1, 1), row(2016, "October", 1),
            row(2017, "January", 1, 1), row(2017, "January", 1),
            row(2017, "April", 1, 1), row(2017, "April", 1),
            row(2017, "July", 1, 1), row(2017, "July", 1),
        )
        dates = {name: [stamp for _, _, stamp in rows] for name, rows in result.items()}
        self.assertEqual(dates, {
            "train": ["2015-07-01", "2016-06-30"],
            "validation": ["2016-10-01", "2016-12-31"],
            "test": ["2017-04-01", "2017-06-30"],
        })

    def test_ordered_features_use_arrival_not_booking_date(self):
        result = self.fixture(row(2017, "July", 3, 8, 2, 2, 1))
        (features, label, stamp), = result["test"]
        self.assertEqual(list(features.items()), [
            ("hotel", "City Hotel"), ("arrival_month", "July"), ("weekday", "0"),
            ("lead_band", "8-30"), ("stay_band", "4+"),
        ])
        self.assertIs(type(label), int)
        self.assertEqual((label, stamp), (1, "2017-06-25"))

    def test_band_edges_and_exclusions(self):
        result = self.fixture(row(lead=-1), row(lead=61), row(week=0),
                              row(lead=0), row(lead=7, week=0, weekend=2),
                              row(lead=8, week=2, weekend=1), row(lead=30, week=4),
                              row(lead=31), row(lead=60))
        self.assertEqual([(f["lead_band"], f["stay_band"], label)
                          for f, label, _ in reversed(result["train"])], [
            ("0-7", "1", 0), ("0-7", "2-3", 0), ("8-30", "2-3", 0),
            ("8-30", "4+", 0), ("31-60", "1", 0), ("31-60", "1", 0),
        ])
        self.assertEqual(result["validation"], [])
        self.assertEqual(result["test"], [])

    def test_rejects_invalid_dates_numbers_and_labels(self):
        for invalid in (
            row(month="Jun"), row(2015, "February", 29), row(year="bad"),
            row(day=0), row(lead="1.5"), row(week=-1), row(weekend=""),
            row(label=2), row(label="0.0"), row(label=""),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.fixture(invalid)


if __name__ == "__main__":
    unittest.main()
