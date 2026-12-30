"""Offline contract tests; no source rows are printed on failure."""

import csv
import hashlib
import io
import unittest
from unittest.mock import patch
import warnings
import zipfile

import operations_data as data


def csv_bytes(name, rows, header=None):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";" if name == "bank" else ",")
    writer.writerow(data._HEADERS[name] if header is None else header)
    writer.writerows(rows)
    return stream.getvalue().encode()


def sample(name, **changes):
    row = dict.fromkeys(data._HEADERS[name], "0")
    if name == "bank":
        row.update(previous="0", pdays="999", poutcome="nonexistent", y="no")
    else:
        row["Subscription  Length"] = "3"
    row.update(changes)
    return [row[key] for key in data._HEADERS[name]]


def archive(entries):
    stream = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(stream, "w") as target:
            for path, raw in entries:
                target.writestr(path, raw)
    return stream.getvalue()


class OperationsDataTests(unittest.TestCase):
    @unittest.skipUnless(all((data._DATA / f"uci-{name}.zip").is_file() for name in data.DIGESTS),
                         "requires the optional UCI archives")
    def test_current_downloads_and_complete_ordered_projection(self):
        expected_counts = {"bank": (41188, 4640), "churn": (3150, 495)}
        for name in expected_counts:
            with self.subTest(name=name):
                raw = (data._DATA / ("uci-" + name + ".zip")).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), data.DIGESTS[name])
                if name == "bank":
                    raw = data._member(data._member(raw, "bank-additional.zip"),
                                       "bank-additional/bank-additional-full.csv")
                else:
                    raw = data._member(raw, "Customer Churn.csv")
                source = list(csv.DictReader(io.StringIO(raw.decode()),
                                            delimiter=";" if name == "bank" else ","))
                result = data.load(name)
                self.assertEqual((len(result), sum(y for _, y in result)),
                                 expected_counts[name])
                for row, (features, label) in zip(source, result):
                    if name == "bank":
                        expected = dict(previous=int(row["previous"]),
                                        pdays=int(row["pdays"]),
                                        success=int(row["poutcome"] == "success"),
                                        failure=int(row["poutcome"] == "failure"))
                        expected_label = int(row["y"] == "yes")
                    else:
                        expected = dict(zip(
                            ("complaints", "failures", "tenure", "seconds", "calls", "sms", "distinct"),
                            (int(row[c]) for c in (
                                "Complains", "Call  Failure", "Subscription  Length",
                                "Seconds of Use", "Frequency of use", "Frequency of SMS",
                                "Distinct Called Numbers"))))
                        expected_label = int(row["Churn"])
                    self.assertTrue(features == expected and label == expected_label,
                                    "Ordered feature/label projection differs")
                    self.assertTrue(all(type(v) is int for v in features.values()))
                    self.assertIs(type(label), int)

    def test_unknown_names_before_io(self):
        with patch.object(data.Path, "read_bytes") as read:
            for name in ("BANK", "", "../bank", None, []):
                with self.assertRaises(ValueError):
                    data.load(name)
            read.assert_not_called()

    def test_hash_rejected_before_archive_parsing(self):
        for name in ("bank", "churn"):
            with patch.object(data.Path, "read_bytes", return_value=b"changed"), \
                    patch.object(data, "_member") as member:
                with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                    data.load(name)
                member.assert_not_called()

    def test_exact_unique_archive_paths(self):
        for path in ("bank-additional.zip", data._BANK_PATH, data._CHURN_PATH):
            for entries in ([("wrong/" + path, b"")], [(path, b""), (path, b"")]):
                with self.assertRaisesRegex(ValueError, "exactly one archive member"):
                    data._member(archive(entries), path)

    def test_headers_width_and_counts(self):
        for name in ("bank", "churn"):
            header = list(data._HEADERS[name])
            for altered in (header[::-1], header[:-1], header + ["extra"],
                            [h.replace("  ", " ") + " " for h in header]):
                with self.assertRaisesRegex(ValueError, "headers"):
                    data._parse(name, csv_bytes(name, [], altered))
            for row in (sample(name)[:-1], sample(name) + ["extra"], []):
                with self.assertRaisesRegex(ValueError, "row width"):
                    data._parse(name, csv_bytes(name, [row]))
            for rows in ([], [sample(name)]):
                with self.assertRaisesRegex(ValueError, "row count"):
                    data._parse(name, csv_bytes(name, rows))

    def test_invalid_selected_values(self):
        fields = {
            "bank": {"previous": "8", "pdays": "23", "poutcome": "unknown", "y": "1"},
            "churn": {"Complains": "2", "Call  Failure": "37",
                      "Subscription  Length": "2", "Seconds of Use": "17091",
                      "Frequency of use": "256", "Frequency of SMS": "523",
                      "Distinct Called Numbers": "98", "Churn": "2"},
        }
        for name, columns in fields.items():
            for column, outside in columns.items():
                for value in (outside, "", "-1", "1.0", " 1", "1 ", "+1", "01", "１", "NaN"):
                    with self.subTest(name=name, column=column), \
                            self.assertRaisesRegex(ValueError, "domain"):
                        data._parse(name, csv_bytes(name, [sample(name, **{column: value})]))

    def test_target_counts_and_excess_rows(self):
        for name in ("bank", "churn"):
            count = data._COUNTS[name][0]
            for size, message in ((count, "target counts"), (count + 1, "row count")):
                with self.assertRaisesRegex(ValueError, message):
                    data._parse(name, csv_bytes(name, [sample(name)] * size))

    def test_public_loader_rejects_bad_zip_and_csv(self):
        payloads = [b"not a zip", archive([(data._CHURN_PATH, b"\xff")]),
                    archive([(data._CHURN_PATH, b'"unterminated')]),
                    archive([("wrong.csv", b"")])]
        for raw in payloads:
            with patch.object(data.Path, "read_bytes", return_value=raw), \
                    patch.dict(data.DIGESTS, churn=hashlib.sha256(raw).hexdigest()):
                with self.assertRaises(ValueError):
                    data.load("churn")


if __name__ == "__main__":
    unittest.main()
