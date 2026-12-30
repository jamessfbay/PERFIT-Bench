"""Check conversion arithmetic without external data or the live ranker."""
import unittest

from ads_trial import interval, paired


class AdsTrialTests(unittest.TestCase):
    def test_same_budget(self):
        totals = {0:(100, 2), 1:(300, 12)}
        picks = {0:(10, 1), 1:(30, 6)}
        self.assertAlmostEqual(interval(totals, picks, 0)["estimate"], .10)
        self.assertAlmostEqual(interval(totals, picks, 1)["estimate"], .08)

    def test_paired_reuses_matched_observations(self):
        try:
            import duckdb
        except ImportError:
            self.skipTest("optional DuckDB experiment")
        with duckdb.connect() as db:
            db.execute("""CREATE TABLE cells AS SELECT i AS rid, (i%2)::INT AS arm,
                       2 AS part, (i IN (1,2,3,4,5))::INT AS y FROM range(100) t(i)""")
            db.execute("CREATE TABLE response_picks AS SELECT * FROM cells WHERE rid < 10")
            db.execute("CREATE TABLE picked AS SELECT * FROM response_picks")
            self.assertEqual(paired(db, 10), dict(shared=10, estimate=0, lower=0, upper=0))
            db.execute("CREATE OR REPLACE TABLE picked AS SELECT * FROM cells WHERE rid BETWEEN 2 AND 11")
            result = paired(db, 10)
            self.assertEqual(result["shared"], 8)
            self.assertAlmostEqual(result["estimate"], -.2)
            self.assertLess(result["lower"], result["estimate"])
            self.assertGreater(result["upper"], result["estimate"])
