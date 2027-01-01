from datetime import date
from unittest import TestCase
from formd_reserve import inventory, partition, summarize, YEARS, STARTS, WIDTH


class ReserveTests(TestCase):
    def test_first_original_even_if_ineligible(self):
        cik = next(str(i) for i in range(1,100) if partition(date(2020,1,1),str(i)))
        def row(day):
            return dict(form_type="D",cik=cik,filing_date=day)
        self.assertFalse(inventory([dict(row("2019-01-01"),cik="00"+cik),row("2020-01-01")]))
        self.assertFalse(inventory([row("2020-05-01"),row("2020-07-05")]))
        self.assertEqual(list(inventory([{"form_type":"D/A"},row("2020-01-02")])),[(2020,0)])

    def test_support_overlap_and_cooldown(self):
        groups = {(y,w):[f"{y}/{w}/{n}" for n in range(10)]
                  for y in YEARS for s in STARTS for w in range(s,s+WIDTH)}
        panels = summarize(groups)["panels"]
        self.assertEqual(len(panels),6)
        self.assertTrue(all(a["settled"]<b["start"] for a,b in zip(panels,panels[1:])))
        with self.assertRaisesRegex(ValueError,"reuse"):
            summarize({**groups,(2022,0):groups[2020,0]})
        with self.assertRaisesRegex(ValueError,"support"):
            summarize({**groups,(2022,0):[]})
