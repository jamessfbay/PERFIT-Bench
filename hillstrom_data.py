"""Offline, pinned Hillstrom data loading without outcome analysis.

The TensorFlow Datasets digest covers CRLF bytes. LF and CRLF files are
equivalent; normalization happens only in memory. Errors never include rows.
"""

import csv
import hashlib
import io
import re
from pathlib import Path


SHA256 = "0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece"
_PATH = Path(__file__).resolve().parent / "data" / "hillstrom.csv"
_ROW_COUNT = 64000
_HEADER = (
    "recency", "history_segment", "history", "mens", "womens", "zip_code",
    "newbie", "channel", "segment", "visit", "conversion", "spend",
)
_ARMS = {"Mens E-Mail": "men", "Womens E-Mail": "women", "No E-Mail": "none"}
_LABELS = {
    "history_segment": {
        "1) $0 - $100", "2) $100 - $200", "3) $200 - $350",
        "4) $350 - $500", "5) $500 - $750", "6) $750 - $1,000",
        "7) $1,000 +",
    },
    "zip_code": {"Urban", "Surburban", "Rural"},  # Source spelling.
    "channel": {"Phone", "Web", "Multichannel"},
    "segment": set(_ARMS),
}


def _integer(value: str, field: str, low: int, high: int) -> int:
    if not re.fullmatch(r"0|[1-9][0-9]?", value):
        raise ValueError("hillstrom: invalid integer: " + field)
    number = int(value)
    if not low <= number <= high:
        raise ValueError("hillstrom: invalid integer: " + field)
    return number


def _cents(value: str, field: str) -> int:
    # Parse decimal money directly into cents, avoiding binary float rounding.
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,2})?", value):
        raise ValueError("hillstrom: invalid money: " + field)
    dollars, _, fraction = value.partition(".")
    return int(dollars) * 100 + int(fraction.ljust(2, "0"))


def _parse(raw: bytes) -> list[tuple[dict[str, int], str, float, int]]:
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
        if tuple(next(reader, ())) != _HEADER:
            raise ValueError("hillstrom: unexpected CSV columns")
        result = []
        for values in reader:
            if len(values) != len(_HEADER):
                raise ValueError("hillstrom: unexpected CSV row width")
            if len(result) >= _ROW_COUNT:
                raise ValueError("hillstrom: incorrect row count")
            row = dict(zip(_HEADER, values))
            for field, allowed in _LABELS.items():
                if row[field] not in allowed:
                    raise ValueError("hillstrom: invalid label: " + field)
            features = {
                "recency": _integer(row["recency"], "recency", 1, 12),
                "history_cents": _cents(row["history"], "history"),
                "mens": _integer(row["mens"], "mens", 0, 1),
                "womens": _integer(row["womens"], "womens", 0, 1),
                "newbie": _integer(row["newbie"], "newbie", 0, 1),
            }
            _integer(row["visit"], "visit", 0, 1)
            conversion = _integer(row["conversion"], "conversion", 0, 1)
            spend = _cents(row["spend"], "spend") / 100
            result.append((features, _ARMS[row["segment"]], spend, conversion))
        if len(result) != _ROW_COUNT:
            raise ValueError("hillstrom: incorrect row count")
        return result
    except (UnicodeError, csv.Error):
        raise ValueError("hillstrom: invalid CSV encoding or syntax") from None


def load() -> list[tuple[dict[str, int], str, float, int]]:
    """Validate local data/hillstrom.csv and return records in source order.

    Features contain only recency, history_cents, mens, womens and newbie.
    Spend is in dollars; conversion is 0/1. Invalid data raises ValueError;
    missing files and other local I/O failures propagate. No downloads occur.
    """
    raw = _PATH.read_bytes()
    normalized = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    if hashlib.sha256(normalized).hexdigest() != SHA256:
        raise ValueError("hillstrom: SHA256 mismatch")
    return _parse(normalized)
