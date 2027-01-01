from hashlib import sha256
import unittest
import formd_history as base
import formd_panel as panel


class PanelTests(unittest.TestCase):
    def test_exact_boundary_and_first_cik(self):
        cik = next(str(i) for i in range(1,100) if sha256(f"formd-v1/{i}".encode()).digest()[0] < 128)
        def filing(day, form, serial):
            return dict(filing_date=day, form_type=form, accession_number=serial, cik=cik, industry_group="x",
                        more_than_one_year="true", total_offering_indefinite="", total_amount_sold="1",
                        total_remaining="0", total_number_already_invested="1", entity_type="a",
                        first_sale_yet_to_occur="",investment_fund_type="",has_non_accredited_investors="")
        for day, result in [("2016-01-07",0),("2016-01-08",1),("2016-04-06",1),("2016-04-07",0)]:
            rows = [filing("2016-01-01","D","a"),filing(day,"D/A","b"),
                    filing("2017-01-02","D","c"),filing("2026-12-23","D","d")]
            data = panel.build(base,rows,panel.YEARS)
            self.assertEqual(len(data),1)
            self.assertEqual(data[0][-1],result)
            self.assertEqual(len(data[0][-2]),12)
            self.assertFalse(panel.build(base,[filing("2010-01-01","D","old")]+rows,panel.YEARS))
            with self.assertRaisesRegex(ValueError,"invalid case"):
                panel.split(base,data*2,2016)

    def test_fixed_partition(self):
        self.assertFalse(set(panel.DEV) & set(panel.YEARS))
        with self.assertRaises(ValueError):
            panel.build(base,[],(2026,))
        self.assertEqual([panel.bucket(x) for x in ("NaN","-1","","0","100")], ["?","?","?","0","6"])

    def test_training_closes_at_week_end(self):
        cik = next(str(i) for i in range(1,100) if sha256(f"formd-v1/{i}".encode()).digest()[0]>=128)
        d = dict(filing_date="2012-01-01",form_type="D",accession_number="a",cik=cik,industry_group="x",
                 more_than_one_year="", total_offering_indefinite="", total_amount_sold="1", total_remaining="2",
                 total_number_already_invested="3", entity_type="",first_sale_yet_to_occur="",
                 investment_fund_type="",has_non_accredited_investors="")
        data = panel.build(base,[d,dict(d,filing_date="2012-01-08",form_type="D/A",accession_number="b"),
                                 dict(d,filing_date="2026-12-23",accession_number="c")],panel.YEARS)
        self.assertEqual(data[0][2:4],["2012-01-07","2012-04-06"])
        self.assertEqual(data[0][-1],1)
