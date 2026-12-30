"""Historical offline screening. No messages, bids or budget changes."""
from collections import defaultdict
from datetime import date, timedelta
import io
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parent


def save(name, report):
    (ROOT / f"results/{name}.json").write_text(json.dumps(report, indent=2))
    print(name, report["summary"])


def retail(year=2011):
    from python_calamine import CalamineWorkbook

    sources = {2011: ("retail.zip", "Online Retail.xlsx"), 2010: ("retail-ii.zip", "online_retail_II.xlsx")}
    name, workbook = sources[year]
    with zipfile.ZipFile(ROOT / "data" / name) as archive:
        sheet = CalamineWorkbook.from_filelike(
            io.BytesIO(archive.read(workbook))
        ).get_sheet_by_index(0, load_merged_cells=False)
    customers = defaultdict(dict)
    rows = accepted = 0
    stream = sheet.iter_rows()
    next(stream)
    for invoice, _, _, qty, stamp, price, buyer, _ in stream:
        rows += 1
        if not buyer or qty <= 0 or price <= 0 or str(invoice).startswith("C"):
            continue
        customers[buyer][invoice] = stamp.date()
        accepted += 1
    history = {cid: sorted(orders.values()) for cid, orders in customers.items()}
    monthly = []
    for m in range(4, 12):
        start = date(year, m, 1)
        end = date(year, m+1, 1)
        ranks, future = {}, set()
        for cid, days in history.items():
            recent = [day for day in days if start - timedelta(days=90) <= day < start]
            if not recent:
                continue
            age = (start - recent[-1]).days
            ranks[cid] = (age, len(recent))
            if any(start <= day < end for day in days):
                future.add(cid)
        # Equal monthly budgets. A hit is a positive invoice line next month.
        base = sorted(ranks, key=lambda k: (ranks[k][0], k))[:100]
        alt = sorted(ranks, key=lambda k: (-ranks[k][1], ranks[k][0], k))[:100]
        frequency = sorted(ranks, key=lambda k: (-ranks[k][1], k))[:100]
        # Marginalize arbitrary customer-ID tie breaks at the cutoff.
        def expected(metric):
            cutoff = sorted(map(metric, ranks.values()))[99]
            tied = {cid for cid, item in ranks.items() if metric(item) == cutoff}
            top = {cid for cid, item in ranks.items() if metric(item) < cutoff}
            return len(top & future) + (100 - len(top)) * len(tied & future) / len(tied)
        adjusted = [expected(lambda r:r[0]), expected(lambda r:-r[1]),
                    expected(lambda r:(-r[1],r[0]))]
        assert len(base) == len(alt) == len(frequency) == 100
        monthly.append(dict(month=start.isoformat(), eligible=len(ranks), buyers=len(future), tie_adjusted=adjusted,
                            recency_hits=len(future.intersection(base)), frequency_hits=len(future.intersection(frequency)),
                            frequency_recency_hits=len(future.intersection(alt))))
    save("retail" if year == 2011 else "retail-2010", {"summary": dict(rows=rows, accepted_lines=accepted, customers=len(history),
        tie_adjusted=[round(sum(m["tie_adjusted"][i] for m in monthly), 3) for i in range(3)],
        slots=100*len(monthly), recency=sum(m["recency_hits"] for m in monthly),
        frequency=sum(m["frequency_hits"] for m in monthly),
        frequency_recency=sum(m["frequency_recency_hits"] for m in monthly),
        months_won=sum(m["frequency_recency_hits"] > m["recency_hits"] for m in monthly)),
        "months": monthly})


def opportunities():
    def key(row):
        return row["agency_name"].strip().upper(), row["pin"].strip().upper()

    def day(row):
        return date.fromisoformat(row["start_date"][:10])

    tech = re.compile(r"\b(software|digital|IT|cloud|website|automation|technology|data|analytics|platform|database|information system|management system|web|cybersecurity|artificial intelligence|application development|computer)\b", re.I)
    excluded = re.compile(r"\b(hardware|construction|boiler|building management|supply and install)\b", re.I)
    notices = json.loads((ROOT / "data/Solicitation.json").read_text())
    candidates = {}
    for row in sorted(notices, key=lambda r: (day(r), r["request_id"])):
        if (not tech.search(row["short_title"]) or excluded.search(row["short_title"])
                or not key(row)[1] or not row.get("due_date")
                or date.fromisoformat(row["due_date"][:10]) <= day(row)):
            continue
        candidates.setdefault(key(row), row)
    shortlist = list(candidates.values())[:20]
    awards = json.loads((ROOT / "data/Award.json").read_text())
    assert max(day(x) for x in awards) >= max(day(x) for x in shortlist) + timedelta(days=365)
    for r in shortlist:
        r["matches"] = [a["request_id"] for a in awards
                        if key(a) == key(r) and 0 < (day(a) - day(r)).days <= 365]
        # Exploratory only: suffixes were noticed after the exact-match run.
        agency, pin = key(r)
        r["unverified_suffix_candidates"] = [
            dict(id=a["request_id"], title=a["short_title"], days=(day(a) - day(r)).days)
            for a in awards if key(a)[0] == agency and len(pin) >= 7
            and re.fullmatch(re.escape(pin) + r"\d{3}", key(a)[1]) and day(a) > day(r)]
    save("opportunities", {"summary": dict(notices=len(notices), awards=len(awards),
          eligible=len(candidates), selected=len(shortlist),
          exact_agency_pin_matches=sum(bool(r["matches"]) for r in shortlist)),
          "shortlist": shortlist})


if __name__ == "__main__":
    retail()
    opportunities()
