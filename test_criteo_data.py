"""Small synthetic offline tests only; never open the real Criteo archive."""

import csv
import gzip
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    import duckdb
except ImportError:
    raise unittest.SkipTest("optional DuckDB experiment") from None

if duckdb.__version__ != "2.0.1":
    raise unittest.SkipTest("requires DuckDB 2.0.1 for stable hashes")

import criteo_data as data


def row():
    return [str(i + 0.125) for i in range(12)] + ["0", "1", "0", "1"]


class CriteoDataTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "synthetic.csv.gz"
        self.db = duckdb.connect()
        self.addCleanup(self.db.close)

    def attach(self, rows, *, header=None, count=None, raw=None, digest=None):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(data._HEADER if header is None else header)
        writer.writerows(rows)
        archive = gzip.compress(stream.getvalue().encode() if raw is None else raw)
        self.path.write_bytes(archive)
        with patch.object(data, "_PATH", self.path), \
                patch.object(data, "SHA256", digest or hashlib.sha256(archive).hexdigest()), \
                patch.object(data, "_ROW_COUNT", len(rows) if count is None else count):
            return data.attach(self.db)

    def test_pins(self):
        self.assertEqual(data.SHA256, "2716e1bf0fd157a93b5bf86924d9088419dfbac2022c6cd90030220634f616dc")
        self.assertEqual(data._ROW_COUNT, 13979592)
        self.assertEqual(data._HEADER, tuple(f"f{i}" for i in range(12)) +
                         ("treatment", "conversion", "visit", "exposure"))

    def test_schema_and_feature_only_stable_split(self):
        rows = [row(), row()]
        rows[1][12:] = ["1", "0", "1", "0"]
        self.assertIsNone(self.attach(rows))
        schema = self.db.execute("DESCRIBE temp.ads").fetchall()
        self.assertEqual([(r[0], r[1]) for r in schema],
                         [(name, "DOUBLE") for name in data._HEADER] + [("split", "INTEGER")])
        expected = self.db.execute(
            "SELECT CAST(hash(" + ",".join("CAST(? AS DOUBLE)" for _ in range(12)) +
            ") % 10 AS INTEGER)", [float(v) for v in row()[:12]],
        ).fetchone()[0]
        self.assertEqual(self.db.execute("SELECT split FROM ads").fetchall(), [(expected,)] * 2)
        self.attach(list(reversed(rows)))
        self.assertEqual(self.db.execute("SELECT split FROM ads").fetchall(), [(expected,)] * 2)
        self.assertTrue(0 <= expected <= 9)
        self.assertTrue(self.db.execute(
            "SELECT temporary FROM duckdb_tables() WHERE table_name='ads'"
        ).fetchone()[0])

    def test_all_features_used(self):
        rows = []
        for i in range(12):
            changed = row()
            changed[i] = str(100 + i)
            rows.append(changed)
        self.attach(rows)
        features = ",".join(data._FEATURES)
        self.assertEqual(self.db.execute(
            f"SELECT count(*) FROM ads WHERE split != hash({features}) % 10"
        ).fetchone()[0], 0)

    def test_temp_table_preserves_persistent_table(self):
        self.db.execute("CREATE TABLE ads AS SELECT 42 AS sentinel")
        self.attach([row()])
        self.db.execute("DROP TABLE temp.ads")
        self.assertEqual(self.db.execute("SELECT sentinel FROM ads").fetchone(), (42,))

    def test_invalid_values_and_nulls_roll_back(self):
        self.db.execute("CREATE TEMP TABLE ads AS SELECT 42 AS sentinel")
        for index in range(16):
            values = ["", "NaN", "inf", "-inf", "1e999", "PRIVATE_SENTINEL"]
            if index >= 12:
                values += ["-1", "2", "0.5", "1.0001"]
            for value in values:
                with self.subTest(column=index, value=value):
                    changed = row()
                    changed[index] = value
                    with self.assertRaises(ValueError) as caught:
                        self.attach([changed])
                    self.assertNotIn("PRIVATE_SENTINEL", str(caught.exception))
                    self.assertEqual(self.db.execute("SELECT sentinel FROM ads").fetchone(), (42,))

    def test_wrong_header_width_count_and_hash(self):
        for header in (data._HEADER[::-1], data._HEADER[:-1], (*data._HEADER, "extra")):
            with self.assertRaisesRegex(ValueError, "header"):
                self.attach([row()], header=header)
        for values in (row()[:-1], row() + ["PRIVATE_SENTINEL"]):
            with self.assertRaises(ValueError):
                self.attach([values])
        for count in (0, 2):
            with self.assertRaisesRegex(ValueError, "row count"):
                self.attach([row()], count=count)
        with self.assertRaisesRegex(ValueError, "SHA256"):
            self.attach([row()], digest="0" * 64)
        self.assertEqual(self.db.execute("SELECT count(*) FROM duckdb_tables() WHERE table_name='ads'").fetchone()[0], 0)

    def test_malformed_csv_is_sanitized(self):
        for tail in (b'"PRIVATE_SENTINEL', b"\xffPRIVATE_SENTINEL"):
            with self.assertRaises(ValueError) as caught:
                self.attach([row()], raw=",".join(data._HEADER).encode() + b"\n" + tail)
            self.assertNotIn("PRIVATE_SENTINEL", str(caught.exception))
            self.assertTrue(caught.exception.__suppress_context__)

    def test_existing_caller_transaction_is_not_rolled_back(self):
        self.db.execute("BEGIN")
        self.db.execute("CREATE TEMP TABLE caller_state AS SELECT 1 AS n")
        with self.assertRaises(ValueError):
            self.attach([row()])
        self.db.execute("COMMIT")
        self.assertEqual(self.db.execute("SELECT n FROM caller_state").fetchone(), (1,))

    def test_version_and_missing_file(self):
        with patch.object(data.duckdb, "__version__", "other"):
            with self.assertRaisesRegex(ValueError, "2.0.1"):
                data.attach(self.db)
        with patch.object(data, "_PATH", self.path):
            with self.assertRaises(FileNotFoundError):
                data.attach(self.db)


if __name__ == "__main__":
    unittest.main()
