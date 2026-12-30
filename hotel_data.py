"""Offline booking-date splits for TidyTuesday 2020-02-11 hotels.csv."""

import csv
from datetime import date, timedelta
import hashlib
import io
from pathlib import Path


_MONTHS = {name: i for i, name in enumerate((
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
), 1)}
_WINDOWS = {
    "train": (date(2015, 7, 1), date(2016, 6, 30)),
    "validation": (date(2016, 10, 1), date(2016, 12, 31)),
    "test": (date(2017, 4, 1), date(2017, 6, 30)),
}
_REQUIRED = {
    "hotel", "is_canceled", "lead_time", "arrival_date_year",
    "arrival_date_month", "arrival_date_day_of_month",
    "stays_in_week_nights", "stays_in_weekend_nights", "reservation_status_date",
}


def _integer(row, field):
    value = row[field]
    digits = value.removeprefix("-") if field == "lead_time" else value
    if not digits.isascii() or not digits.isdecimal():
        raise ValueError(f"invalid {field}")
    return int(value)


def load(path: str | Path, expected_sha256: str) -> dict[str, list[tuple[dict[str, str], int, str]]]:
    """Verify the file, then return (features, cancellation, booking date) in source order."""
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("hotels: SHA256 mismatch")

    splits = {name: [] for name in _WINDOWS}
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    try:
        header = reader.fieldnames or []
        if not _REQUIRED.issubset(header) or len(header) != len(set(header)):
            raise ValueError("invalid CSV header")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("incorrect row width")
            if not row["hotel"].strip():
                raise ValueError("missing hotel")
            if row["is_canceled"] not in ("0", "1"):
                raise ValueError("invalid binary label is_canceled")
            month = row["arrival_date_month"]
            if month not in _MONTHS:
                raise ValueError("invalid arrival_date_month")
            arrival = date(_integer(row, "arrival_date_year"), _MONTHS[month],
                           _integer(row, "arrival_date_day_of_month"))
            lead = _integer(row, "lead_time")
            nights = (_integer(row, "stays_in_week_nights")
                      + _integer(row, "stays_in_weekend_nights"))
            if not 0 <= lead <= 60 or nights == 0:
                continue

            booking = arrival - timedelta(days=lead)
            known = date.fromisoformat(row["reservation_status_date"])
            if known < booking:
                continue
            for name, (start, end) in _WINDOWS.items():
                if start <= booking <= end:
                    cutoff = {"train": "validation", "validation": "test"}.get(name)
                    if cutoff and known >= _WINDOWS[cutoff][0]:
                        break
                    features = {
                        "hotel": row["hotel"],
                        "arrival_month": month,
                        "weekday": str(arrival.weekday()),
                        "lead_band": "0-7" if lead <= 7 else "8-30" if lead <= 30 else "31-60",
                        "stay_band": "1" if nights == 1 else "2-3" if nights <= 3 else "4+",
                    }
                    splits[name].append((features, int(row["is_canceled"]), booking.isoformat()))
                    break
    except (csv.Error, ValueError, OverflowError) as exc:
        raise ValueError(f"hotels: line {reader.line_num}: {exc}") from exc
    for records in splits.values():
        records.sort(key=lambda row: row[2])
    return splits
