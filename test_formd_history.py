import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import formd_history as history


def filing(day, serial, cik, kind="D"):
    return dict(filing_date=day, accession_number=serial, cik=cik, form_type=kind,
                industry_group="software", more_than_one_year="false", total_offering_indefinite="true")


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.cik = next(str(n) for n in range(1, 100)
                        if hashlib.sha256(f"formd-v1/{n}".encode()).hexdigest()[0] in "01234567")
        self.begin = filing("2023-01-01","first",self.cik)
        self.last = filing("2026-12-23","end","991111")

    def test_exact_horizon_and_same_issuer(self):
        for day, expected in [("2023-01-07",0), ("2023-01-08",1), ("2023-04-07",1), ("2023-04-08",0)]:
            with self.subTest(day=day):
                amended = filing(day, "event", "0"+self.cik, "D/A")
                sample, _ = history.build([self.begin,amended,self.last])
                self.assertEqual(len(sample),1)
                self.assertEqual(sample[0][-1], expected)
        other = filing("2023-01-08","other","991222","D/A")
        self.assertEqual(history.build([self.begin,other,self.last])[0][0][-1],0)

    def test_repeated_issuer_never_crosses_windows(self):
        later = filing("2024-02-01","second",self.cik)
        sample,_ = history.build([self.begin,later,self.last])
        self.assertEqual(len(sample),1)
        self.assertEqual(sample[0][2],"2023-01-07")
        with self.assertRaisesRegex(ValueError,"repeated"):
            history.split(sample*2,2023)

    def test_bad_order_duplicate_or_truncated_history(self):
        for rows in ([self.last,self.begin],[self.begin,self.begin,self.last],[self.begin]):
            with self.assertRaises(ValueError):
                history.build(rows)

    def test_cooldown_and_late_training_labels(self):
        from datetime import date, timedelta
        for year in history.YEARS:
            start = date(year,1,1)
            last = start+timedelta(days=39*7-1)
            self.assertEqual(history.cohort(last,True),(38,last))
            self.assertIsNone(history.cohort(last+timedelta(days=1),True))
            self.assertLess(last+timedelta(days=90),date(year+1,1,1))
        with self.assertRaisesRegex(ValueError,"late training"):
            history.split([[False,4045,"2022-12-01","2023-03-01","k",["a","b"],0]],2023)

    def test_corrupt_cache_rejected(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"offerings.csv.gz"
            p.write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                history.verified(p)
