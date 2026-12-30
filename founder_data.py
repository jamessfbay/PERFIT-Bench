"""Offline first-observed positive-purchase cohorts, not paid/net renewals.

Each tuple is (Monday ISO date, eligible customers, repeat customers).
The 35 nonoverlapping weeks run from March 7 through November 6, 2011;
all have 30 days of follow-up within the file ending December 9, 2011.
These counts make no claims about revenue or profit.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta
import hashlib
import io
from pathlib import Path
import zipfile


SHA256 = "f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b"
ARCHIVE = Path(__file__).resolve().parent / "data" / "retail.zip"
START = date(2011, 3, 7)
WEEKS = 35


def _cohorts(rows) -> list[tuple[str, int, int]]:
    """Aggregate data rows in business.py's retail sheet column order."""
    history = defaultdict(set)
    for invoice, _, _, quantity, stamp, price, customer, _ in rows:
        if (not customer or quantity <= 0 or price <= 0
                or str(invoice).strip().upper().startswith("C")
                or not isinstance(stamp, date)):
            continue
        day = stamp.date() if isinstance(stamp, datetime) else stamp
        # A set of days collapses duplicate lines and same-day purchases alike.
        history[customer].add(day)

    eligible = [0] * WEEKS
    repeat = [0] * WEEKS
    for days in history.values():
        first = min(days)
        week = (first - START).days // 7
        if 0 <= week < WEEKS:
            eligible[week] += 1
            repeat[week] += int(any(1 <= (day - first).days <= 30 for day in days))
    return [((START + timedelta(weeks=i)).isoformat(), eligible[i], repeat[i])
            for i in range(WEEKS)]


def load() -> list[tuple[str, int, int]]:
    """Verify the pinned local archive and return 35 weekly aggregate tuples."""
    payload = ARCHIVE.read_bytes()
    if hashlib.sha256(payload).hexdigest() != SHA256:
        raise ValueError("retail.zip SHA256 does not match the pinned dataset")

    from python_calamine import CalamineWorkbook

    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        workbook = CalamineWorkbook.from_filelike(
            io.BytesIO(archive.read("Online Retail.xlsx"))
        )
    sheet = workbook.get_sheet_by_index(0, load_merged_cells=False)
    rows = sheet.iter_rows()
    next(rows)  # InvoiceNo, StockCode, Description, Quantity, InvoiceDate,
    # UnitPrice, CustomerID, Country (same layout as business.py).
    return _cohorts(rows)
