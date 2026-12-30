"""Offline contract tests; assertions never display archive rows."""

import csv
from decimal import Decimal
import hashlib
import io
import unittest
from unittest.mock import patch

import hillstrom_data as data


def sample(**changes):
    row = dict(zip(data._HEADER, (
        "3", "1) $0 - $100", "12.34", "1", "0", "Urban", "1",
        "Web", "Mens E-Mail", "1", "1", "2.05",
    )))
    row.update(changes)
    return [row[key] for key in data._HEADER]


def csv_bytes(rows, header=None):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(data._HEADER if header is None else header)
    writer.writerows(rows)
    return stream.getvalue().encode()


class HillstromDataTests(unittest.TestCase):
    def parse_one(self, **changes):
        with patch.object(data, "_ROW_COUNT", 1):
            return data._parse(csv_bytes([sample(**changes)]))

    def test_pinned_digest(self):
        self.assertEqual(data.SHA256,
                         "0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece")

    def test_projection_order_and_types(self):
        rows = [sample(segment=arm, recency=str(i), history="0.29")
                for i, arm in enumerate(data._ARMS, 1)]
        with patch.object(data, "_ROW_COUNT", 3):
            result = data._parse(csv_bytes(rows))
        self.assertEqual([r[1] for r in result], ["men", "women", "none"])
        for i, (x, arm, spend, conversion) in enumerate(result, 1):
            self.assertEqual(x, dict(recency=i, history_cents=29, mens=1, womens=0, newbie=1))
            self.assertTrue(all(type(value) is int for value in x.values()))
            self.assertIs(type(arm), str)
            self.assertIs(type(spend), float)
            self.assertEqual(spend, 2.05)
            self.assertIs(type(conversion), int)
            self.assertEqual(conversion, 1)

    def test_invalid_numbers(self):
        for field in ("recency", "mens", "womens", "newbie", "visit", "conversion"):
            for value in ("", "-1", "1.0", "01", " 1", "１", "13", "NaN"):
                with self.subTest(field=field, case=value):
                    with self.assertRaises(ValueError):
                        self.parse_one(**{field: value})
        for field in ("mens", "womens", "newbie", "visit", "conversion"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.parse_one(**{field: "2"})
        with self.assertRaises(ValueError):
            self.parse_one(recency="0")
        for field in ("history", "spend"):
            for value in ("", "-0.01", "nan", "inf", "1e2", "0.001", " 1", "１", "9" * 400):
                with self.subTest(field=field, case=value):
                    with self.assertRaises(ValueError):
                        self.parse_one(**{field: value})

    def test_numeric_boundaries(self):
        for recency in ("1", "12"):
            result = self.parse_one(recency=recency, history="0", spend="0.00",
                                    mens="0", womens="1", newbie="0", visit="0", conversion="0")
            self.assertEqual(result[0][0]["history_cents"], 0)
            self.assertEqual(result[0][2:], (0.0, 0))

    def test_invalid_labels_do_not_leak_values(self):
        for field in data._LABELS:
            with self.subTest(field=field):
                with self.assertRaises(ValueError) as caught:
                    self.parse_one(**{field: "PRIVATE_SENTINEL"})
                self.assertNotIn("PRIVATE_SENTINEL", str(caught.exception))

    def test_columns_and_row_width(self):
        headers = [data._HEADER[:-1], (*data._HEADER, "extra"),
                   tuple(reversed(data._HEADER)), ("recency",) * len(data._HEADER)]
        for header in headers:
            with self.assertRaisesRegex(ValueError, "columns"):
                data._parse(csv_bytes([sample()], header))
        for row in (sample()[:-1], sample() + ["extra"], []):
            with self.assertRaisesRegex(ValueError, "row width"):
                data._parse(csv_bytes([row]))

    def test_row_count(self):
        with patch.object(data, "_ROW_COUNT", 1):
            for rows in ([], [sample(), sample()]):
                with self.assertRaisesRegex(ValueError, "row count"):
                    data._parse(csv_bytes(rows))

    def test_encoding_and_csv_errors_are_sanitized(self):
        for raw in (b"\xffPRIVATE_SENTINEL", csv_bytes([]) + b'"PRIVATE_SENTINEL'):
            with self.assertRaisesRegex(ValueError, "encoding or syntax") as caught:
                data._parse(raw)
            self.assertNotIn("PRIVATE_SENTINEL", str(caught.exception))
            self.assertTrue(caught.exception.__suppress_context__)

    def test_drift_rejected_before_parsing(self):
        with patch.object(data.Path, "read_bytes", return_value=b"PRIVATE_SENTINEL"), \
                patch.object(data, "_parse") as parse:
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                data.load()
            parse.assert_not_called()

    def test_missing_file_propagates(self):
        with patch.object(data.Path, "read_bytes", side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                data.load()

    def test_line_endings_normalized_in_memory(self):
        crlf = csv_bytes([sample()])
        for raw in (crlf, crlf.replace(b"\r\n", b"\n")):
            with patch.object(data.Path, "read_bytes", return_value=raw), \
                    patch.object(data, "SHA256", hashlib.sha256(crlf).hexdigest()), \
                    patch.object(data, "_ROW_COUNT", 1):
                self.assertEqual(len(data.load()), 1)
        with patch.object(data.Path, "read_bytes", return_value=crlf.replace(b"\r\n", b"\r")), \
                patch.object(data, "SHA256", hashlib.sha256(crlf).hexdigest()):
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                data.load()

    @unittest.skipUnless(data._PATH.is_file(), "requires optional local data/hillstrom.csv")
    def test_local_archive_complete_ordered_projection(self):
        raw = data._PATH.read_bytes()
        source = csv.DictReader(io.StringIO(raw.decode(), newline=""))
        result = data.load()
        self.assertEqual(len(result), 64000)
        for row, record in zip(source, result):
            x, arm, spend, conversion = record
            expected = {"recency": int(row["recency"]),
                        "history_cents": int(Decimal(row["history"]) * 100),
                        "mens": int(row["mens"]), "womens": int(row["womens"]),
                        "newbie": int(row["newbie"])}
            self.assertTrue(x == expected and arm == data._ARMS[row["segment"]]
                            and spend == float(row["spend"])
                            and conversion == int(row["conversion"]),
                            "Ordered projection differs")
            self.assertTrue(all(type(v) is int for v in x.values()))
            self.assertTrue(type(spend) is float and type(conversion) is int)
        self.assertTrue(data._PATH.read_bytes() == raw, "Local archive changed")


if __name__ == "__main__":
    unittest.main()
