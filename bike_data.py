"""Offline chronological splits for the UCI hourly bike-sharing data."""

import csv
from datetime import date
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile


SHA256 = "b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401"
_PATH = Path(__file__).resolve().parent / "data" / "uci-bike.zip"
_REQUIRED = {"dteday", "hr", "workingday", "weekday", "mnth", "cnt"}


def _number(row, field):
    value = row[field]
    if not value.isascii() or not value.isdecimal():
        raise ValueError(f"invalid {field}")
    return int(value)


def load() -> dict[str, list[tuple[dict[str, str], int, str]]]:
    """Return (calendar features, demand >= 400, ISO day) in day/hour order."""
    raw = _PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("bike: SHA256 mismatch")

    with ZipFile(io.BytesIO(raw)) as archive:
        text = archive.read("hour.csv").decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    header = reader.fieldnames or []
    if not _REQUIRED.issubset(header) or len(header) != len(set(header)):
        raise ValueError("bike: invalid CSV header")

    splits = {"train": [], "validation": [], "test": []}
    seen = set()
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"bike: incorrect row width at line {reader.line_num}")
        day = date.fromisoformat(row["dteday"])
        if day.isoformat() != row["dteday"] or day.year not in (2011, 2012):
            raise ValueError(f"bike: invalid date at line {reader.line_num}")
        hour = _number(row, "hr")
        working = _number(row, "workingday")
        weekday = _number(row, "weekday")
        month = _number(row, "mnth")
        # UCI numbers Sunday as zero and encodes 2011 as year zero.
        if (hour > 23 or working > 1 or weekday != day.isoweekday() % 7
                or month != day.month
                or ("yr" in row and _number(row, "yr") != day.year - 2011)):
            raise ValueError(f"bike: invalid calendar fields at line {reader.line_num}")
        if (day, hour) in seen:
            raise ValueError(f"bike: duplicate hour {day} {hour}")
        seen.add((day, hour))

        features = {
            "hour": str(hour), "workingday": str(working),
            "weekday": str(weekday), "month": str(month),
        }
        label = int(_number(row, "cnt") >= 400)
        split = "test" if day.year == 2012 else "train" if month <= 9 else "validation"
        splits[split].append((features, label, day.isoformat()))

    for records in splits.values():
        records.sort(key=lambda record: (record[2], int(record[0]["hour"])))
    return splits
