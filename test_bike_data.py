"""Exercise the bike loader with in-memory archives."""

import csv
from datetime import date
import hashlib
import io
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import bike_data


def row(day="2011-09-30", hour=2, count=399):
    stamp = date.fromisoformat(day)
    return {
        "dteday": day, "yr": stamp.year - 2011, "mnth": stamp.month,
        "hr": hour, "weekday": stamp.isoweekday() % 7,
        "workingday": int(stamp.weekday() < 5), "cnt": count,
        "weathersit": 2, "temp": 0.4, "casual": 1, "registered": 398,
    }


def fixture(*rows):
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("hour.csv", text.getvalue())
    raw = data.getvalue()
    with patch.object(Path, "read_bytes", return_value=raw), \
            patch.object(bike_data, "SHA256", hashlib.sha256(raw).hexdigest()):
        return bike_data.load()


class BikeDataTests(unittest.TestCase):
    def test_hash_checked_before_opening_zip(self):
        with patch.object(Path, "read_bytes", return_value=b"not a zip"):
            with self.assertRaisesRegex(ValueError, "SHA256"):
                bike_data.load()

    def test_split_boundaries_and_numeric_hour_order(self):
        result = fixture(
            row("2012-12-31", 23), row("2011-12-31", 23), row(hour=10),
            row("2012-02-29"), row("2011-01-01", 0), row(hour=2),
            row("2011-10-01", 0), row("2012-01-01", 0),
        )
        self.assertEqual({
            name: [(day, f["hour"]) for f, _, day in rows]
            for name, rows in result.items()
        }, {
            "train": [("2011-01-01", "0"), ("2011-09-30", "2"), ("2011-09-30", "10")],
            "validation": [("2011-10-01", "0"), ("2011-12-31", "23")],
            "test": [("2012-01-01", "0"), ("2012-02-29", "2"), ("2012-12-31", "23")],
        })

    def test_only_canonical_calendar_features_and_integer_labels(self):
        rows = fixture(dict(row(hour="02"), workingday="01", weekday="05", mnth="09"),
                       row(hour=3, count=400))["train"]
        self.assertEqual(rows[0][0], {
            "hour": "2", "workingday": "1", "weekday": "5", "month": "9",
        })
        self.assertEqual([label for _, label, _ in rows], [0, 1])
        for _, label, _ in rows:
            self.assertIs(type(label), int)

    def test_rejects_duplicate_timestamp_after_normalization(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            fixture(row(), row(hour=3), row(hour="02", count=400))

    def test_rejects_invalid_dates_calendar_fields_and_counts(self):
        for field, values in {
            "dteday": ["2011-02-29", "20110930", "2010-01-01", "2013-01-01"],
            "hr": [-1, 24, "2.5"], "workingday": [-1, 2],
            "weekday": [4, 7], "mnth": [0, 8, 13], "yr": [1, 2],
            "cnt": [-1, "", "400.0", "4_00", "NaN"],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    fixture({**row(), field: value})

    def test_rejects_missing_count_column(self):
        record = row()
        del record["cnt"]
        with self.assertRaisesRegex(ValueError, "header"):
            fixture(record)


if __name__ == "__main__":
    unittest.main()
