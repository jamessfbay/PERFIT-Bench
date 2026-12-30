"""Synthetic validation tests and optional local pinned-data integration."""

import csv
import hashlib
import io
from pathlib import Path
import tempfile
import traceback
import unittest
from unittest.mock import patch

import retention_data as data


def row():
    return [str(i + 0.125) for i in range(160)] + ["V1"] * 18 + ["0", "1"]


class RetentionDataTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "synthetic.csv"

    def load(self, rows, *, header=None, raw=None, count=None, treated=None, digest=None):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(data._HEADER if header is None else header)
        writer.writerows(rows)
        payload = stream.getvalue().encode() if raw is None else raw
        self.path.write_bytes(payload)
        with patch.object(data, "_PATH", self.path), \
                patch.object(data, "SHA256", digest or hashlib.sha256(payload).hexdigest()), \
                patch.object(data, "_ROW_COUNT", len(rows) if count is None else count), \
                patch.object(data, "_TREATED_COUNT", len(rows) if treated is None else treated):
            return data.load()

    def test_pins(self):
        self.assertEqual(data.SHA256, "1a4cc47345ffae2fdeb46de6dbeeba918d4a7ded02e98b8b7c2f3e3ae5c9740e")
        self.assertEqual((data._ROW_COUNT, data._TREATED_COUNT), (11896, 9010))
        self.assertEqual(data._HEADER, tuple(f"PC{i}" for i in range(1, 161))
                         + tuple(f"FACTOR{i}" for i in range(1, 19)) + ("y", "t"))
        self.assertEqual(data._PATH, Path(data.__file__).resolve().parent / "data" / "orange-retention.csv")

    def test_types_order_and_reversed_labels(self):
        first, second = row(), row()
        first[160:178] = [f"V{i}" for i in range(18)]
        second[0], second[-2], second[-1] = "-2.5e2", "1", "0"
        result = self.load([first, second], treated=1)
        self.assertIsInstance(result, list)
        self.assertEqual(result, [
            (tuple(float(v) for v in first[:160]) + tuple(first[160:178]), 1, 0),
            (tuple(float(v) for v in second[:160]) + tuple(second[160:178]), 0, 1),
        ])
        for entry in result:
            self.assertIs(type(entry), tuple)
            x, t, y = entry
            self.assertIs(type(x), tuple)
            self.assertEqual(len(x), 178)
            self.assertTrue(all(type(v) is float for v in x[:160]))
            self.assertTrue(all(type(v) is str for v in x[160:]))
            self.assertIs(type(t), int)
            self.assertIs(type(y), int)

    def test_invalid_features_and_labels(self):
        groups = [
            (range(160), ("", "NaN", "inf", "-inf", "1e999", "PRIVATE_SENTINEL")),
            (range(160, 178), ("", "V", "v1", "V-1", "V1.0", " V1", "V1 ", "V١", "V1\n")),
            (range(178, 180), ("", "-1", "2", "0.5", "1.0", "01", " 1", "1 ", "True")),
        ]
        for indices, values in groups:
            for index in indices:
                for value in values:
                    with self.subTest(index=index, value=value):
                        changed = row()
                        changed[index] = value
                        with self.assertRaises(ValueError) as caught:
                            self.load([changed])
                        rendered = "".join(traceback.format_exception(caught.exception))
                        self.assertNotIn("PRIVATE_SENTINEL", rendered)

    def test_header_and_width(self):
        for header in (data._HEADER[::-1], data._HEADER[:-1], (*data._HEADER, "extra"),
                       (*data._HEADER[:-2], "t", "y"), ("PC2", *data._HEADER[1:])):
            with self.subTest(header=header):
                with self.assertRaisesRegex(ValueError, "header"):
                    self.load([row()], header=header)
        for changed in (row()[:-1], row() + ["extra"], []):
            with self.assertRaisesRegex(ValueError, "width"):
                self.load([changed])

    def test_count_and_digest_drift(self):
        for count in (0, 2):
            with self.assertRaisesRegex(ValueError, "row count"):
                self.load([row()], count=count)
        for treated in (0, 2):
            with self.assertRaisesRegex(ValueError, "treated count"):
                self.load([row()], treated=treated)
        with self.assertRaisesRegex(ValueError, "SHA256"):
            self.load([row()], digest="0" * 64)
        with self.assertRaisesRegex(ValueError, "row count"):
            self.load([], count=11896)

    def test_malformed_input_is_sanitized(self):
        header = ",".join(data._HEADER).encode() + b"\n"
        for payload in (b"", b"\xef\xbb\xbf" + header,
                        header + b'"PRIVATE_SENTINEL', header + b"\xffPRIVATE_SENTINEL"):
            with self.assertRaises(ValueError) as caught:
                self.load([], raw=payload)
            self.assertNotIn("PRIVATE_SENTINEL", "".join(traceback.format_exception(caught.exception)))

    def test_missing_file(self):
        with patch.object(data, "_PATH", self.path):
            with self.assertRaises(FileNotFoundError):
                data.load()


class RetentionIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(data._PATH.exists(), "local Orange retention CSV missing")
    def test_pinned_local_campaign(self):
        rows = data.load()
        self.assertEqual(len(rows), 11896)
        self.assertEqual(sum(t for _, t, _ in rows), 9010)
        self.assertTrue(all(len(x) == 178 for x, _, _ in rows))


if __name__ == "__main__":
    unittest.main()
