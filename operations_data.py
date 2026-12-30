"""Offline, pinned UCI operational features; no fitting or preprocessing.

Only the explicitly selected operational columns enter the returned dictionaries.
Archive hashes cover all source bytes, including unused columns. Validation
errors identify the contract that failed and never include source row contents.
"""

import csv
import hashlib
import io
from pathlib import Path
import zipfile


DIGESTS = {
    "bank": "e0bf5f5de5b846e2f18e9d90606637267d46dfa260e0f17bb12e605db5efbeb4",
    "churn": "696c3a1812267980751f30d19193a1b430ac4ad76172bb089e664c96813ead66",
}
_DATA = Path(__file__).resolve().parent / "data"
_BANK_PATH = "bank-additional/bank-additional-full.csv"
_CHURN_PATH = "Customer Churn.csv"
_HEADERS = {
    "bank": (
        "age", "job", "marital", "education", "default", "housing", "loan",
        "contact", "month", "day_of_week", "duration", "campaign", "pdays",
        "previous", "poutcome", "emp.var.rate", "cons.price.idx", "cons.conf.idx",
        "euribor3m", "nr.employed", "y",
    ),
    "churn": (
        "Call  Failure", "Complains", "Subscription  Length", "Charge  Amount",
        "Seconds of Use", "Frequency of use", "Frequency of SMS",
        "Distinct Called Numbers", "Age Group", "Tariff Plan", "Status", "Age",
        "Customer Value", "Churn",
    ),
}
_COUNTS = {"bank": (41188, 4640), "churn": (3150, 495)}
_CHURN_FIELDS = (
    ("complaints", "Complains", 0, 1),
    ("failures", "Call  Failure", 0, 36),
    ("tenure", "Subscription  Length", 3, 47),
    ("seconds", "Seconds of Use", 0, 17090),
    ("calls", "Frequency of use", 0, 255),
    ("sms", "Frequency of SMS", 0, 522),
    ("distinct", "Distinct Called Numbers", 0, 97),
)
_PDAYS = frozenset(range(23)) | {25, 26, 27, 999}


def _member(raw: bytes, path: str) -> bytes:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.namelist().count(path) != 1:
            raise ValueError("Expected exactly one archive member: " + path)
        return archive.read(path)


def _integer(value: str, field: str, low: int, high: int) -> int:
    # Reject signs, whitespace, decimals, Unicode digits and alternate spellings.
    if not value or not value.isascii() or not value.isdecimal() or len(value) > 10:
        raise ValueError("Invalid integer domain: " + field)
    number = int(value)
    if str(number) != value or not low <= number <= high:
        raise ValueError("Invalid integer domain: " + field)
    return number


def _parse(name: str, raw: bytes) -> list[tuple[dict[str, int], int]]:
    reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""),
                        delimiter=";" if name == "bank" else ",", strict=True)
    header = _HEADERS[name]
    if tuple(next(reader, ())) != header:
        raise ValueError(name + ": unexpected CSV headers")
    result = []
    positives = 0
    count, expected_positives = _COUNTS[name]
    for values in reader:
        if len(values) != len(header):
            raise ValueError(name + ": unexpected CSV row width")
        row = dict(zip(header, values))
        if name == "bank":
            previous = _integer(row["previous"], "previous", 0, 7)
            pdays = _integer(row["pdays"], "pdays", 0, 999)
            if pdays not in _PDAYS:
                raise ValueError("Invalid integer domain: pdays")
            if row["poutcome"] not in ("success", "failure", "nonexistent"):
                raise ValueError("Invalid categorical domain: poutcome")
            if row["y"] not in ("yes", "no"):
                raise ValueError("Invalid target domain: y")
            features = {"previous": previous, "pdays": pdays,
                        "success": int(row["poutcome"] == "success"),
                        "failure": int(row["poutcome"] == "failure")}
            label = int(row["y"] == "yes")
        else:
            features = {key: _integer(row[column], column, low, high)
                        for key, column, low, high in _CHURN_FIELDS}
            label = _integer(row["Churn"], "Churn", 0, 1)
        result.append((features, label))
        positives += label
        if len(result) > count:
            raise ValueError(name + ": unexpected row count")
    if len(result) != count:
        raise ValueError(name + ": unexpected row count")
    if positives != expected_positives:
        raise ValueError(name + ": unexpected target counts")
    return result


def load(name: str) -> list[tuple[dict[str, int], int]]:
    """Load bank or churn in source order, rejecting any pinned-data drift.

    Paths are relative to this module, independent of the working directory.
    Unknown names and invalid data raise ValueError; file I/O errors propagate.
    Bank pdays retains the source's 999 sentinel; labels are yes=1/no=0 and
    Churn=1/0, respectively. No Status or demographic features are returned.
    """
    if not isinstance(name, str) or name not in DIGESTS:
        raise ValueError("Unknown dataset name; expected bank or churn")
    raw = (_DATA / ("uci-" + name + ".zip")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGESTS[name]:
        raise ValueError(name + ": SHA256 mismatch")
    try:
        if name == "bank":
            raw = _member(_member(raw, "bank-additional.zip"), _BANK_PATH)
        else:
            raw = _member(raw, _CHURN_PATH)
        return _parse(name, raw)
    except (zipfile.BadZipFile, UnicodeError, csv.Error, RuntimeError,
            NotImplementedError):
        raise ValueError(name + ": invalid archive or CSV encoding") from None
