"""Development-only booking cohorts with explicit label maturity."""
import calendar
import csv
from datetime import date, timedelta
from hashlib import sha256
import io
import json
from pathlib import Path
from typing import NamedTuple

SOURCE = "7c2ae42a7353905ea136e5c2287f17c92c5435826598bfbb8491c6f0c7b1fc06"
HOTELS = ("City Hotel", "Resort Hotel")
MONTHS = {m:i for i,m in enumerate(calendar.month_name) if i}
FIRST = 2016*12+8
PERIODS = tuple(range(FIRST, FIRST+10))


def start(month):
    return date(month//12, month%12+1, 1)


class Booking(NamedTuple):
    line: int
    source: str
    day: int
    settled: int
    features: tuple
    label: int


def load(path=Path(__file__).parent/"data/hotels.csv"):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != SOURCE:
        raise ValueError("archive mismatch")
    grouped = {}
    for i,row in enumerate(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True), 2):
        lead = int(row["lead_time"])
        stay = int(row["stays_in_weekend_nights"])+int(row["stays_in_week_nights"])
        if not 0 <= lead <= 60 or not 1 <= stay <= 21:
            continue
        arrival = date(int(row["arrival_date_year"]), MONTHS[row["arrival_date_month"]],
                       int(row["arrival_date_day_of_month"]))
        booking = arrival-timedelta(days=lead)
        month = booking.year*12+booking.month-1
        if not 2015*12+6 <= month <= PERIODS[-1]:
            continue
        settled = date.fromisoformat(row["reservation_status_date"])
        if not booking <= settled <= arrival+timedelta(days=stay) or row["is_canceled"] not in ("0","1"):
            raise ValueError("inconsistent outcome")
        # Keys from the same five booking fields as hotel_trial, plus finer calendar bins.
        x = (HOTELS.index(row["hotel"]), int(lead>7)+int(lead>30), int(stay>1)+int(stay>3),
             arrival.weekday(), arrival.month, lead, stay, arrival.day, booking.weekday())
        source = sha256(json.dumps(row, sort_keys=True, separators=(",",":")).encode()).hexdigest()
        grouped.setdefault(month, []).append(Booking(i, source, booking.toordinal(),
                                                     settled.toordinal(), x, int(row["is_canceled"])))
    return grouped


def split(groups, month):
    cutoff = start(month).toordinal()
    train = [r for m in sorted(groups) if m+4 <= month for r in groups[m]]
    queries = groups[month]
    if not train or not queries or any(not r.day <= r.settled < cutoff for r in train):
        raise ValueError("immature training batch")
    if any(not cutoff <= r.day < start(month+1).toordinal() for r in queries):
        raise ValueError("misdated inquiry")
    return train, queries
