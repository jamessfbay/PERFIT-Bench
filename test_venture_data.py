import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import venture_data as data


class Acquisition(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        payload = io.BytesIO()
        csv = b"slug,cohort,isAI,verdict\na,2024-02,True,alive\n"
        with zipfile.ZipFile(payload, "w") as archive:
            archive.writestr("demo.csv", csv)
        self.raw = payload.getvalue()
        self.meta = dict(ref="example/demo", licenseName="example", currentVersionNumber=1,
                         lastUpdated="2024-06-01")
        spec = dict(slug="example/demo", version=1, updated="2024-06-01", license="example",
                    rows=1, member="demo.csv", bytes=len(csv), sha256=data.digest(self.raw),
                    csv_sha256=data.digest(csv))
        mocked = patch.dict(data.SOURCES, ph=spec)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.calls = []

    def fetch(self, url, dest, limit):
        self.calls.append(url)
        dest.write_bytes(json.dumps(self.meta).encode() if "/view/" in url else self.raw)

    def test_cache_then_metadata_check(self):
        self.assertEqual(data.acquire("ph", self.cache, get=self.fetch), "downloaded")
        self.assertEqual(data.acquire("ph", self.cache, get=self.fetch), "cached")
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(data.acquire("ph", self.cache, True, self.fetch), "current")
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(data.load("ph", self.cache)[1]["known"], 1)

    def test_mismatched_metadata_never_downloads(self):
        for key in self.meta:
            with self.subTest(key=key), patch.dict(self.meta, {key: "other"}):
                with self.assertRaisesRegex(ValueError, key):
                    data.acquire("ph", self.cache, get=self.fetch)
        self.assertTrue(all("/view/" in url for url in self.calls))
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_bad_archive_and_bad_csv_never_installed(self):
        with patch.dict(data.SOURCES["ph"], csv_sha256="0"*64):
            with self.assertRaisesRegex(ValueError, "CSV"):
                data.acquire("ph", self.cache, get=self.fetch)
        self.raw += b"extra"
        with self.assertRaisesRegex(ValueError, "archive"):
            data.acquire("ph", self.cache, get=self.fetch)
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_corrupt_cache_not_replaced(self):
        path = self.cache / "ph.zip"
        path.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            data.acquire("ph", self.cache, get=self.fetch)
        self.assertEqual(path.read_bytes(), b"bad")
        self.assertFalse(self.calls)


class Projection(unittest.TestCase):
    def test_duplicate_conflict_missing_and_unresolved(self):
        row = dict(permalink="a", founded_at="2021-01-01", category_list="Health|Other",
                   country_code="UK", status="operating")
        rows = [row, row, dict(row, permalink="b"), dict(row, permalink="B", status="ipo"),
                dict(row, permalink="c", founded_at="")]
        kept, stats = data.normalize("crunchbase", rows, 5)
        self.assertEqual((stats["distinct"], stats["conflicts"], stats["missing_cohort"]), (3, 1, 1))
        self.assertEqual(len(kept), 1)
        self.assertIsNone(kept[0][3])

    def test_only_approved_features(self):
        row = dict(slug="a", isAI="False", cohort="2024-01", verdict="parked", votes="9999")
        changed = dict(row, verdict="alive", votes="0")
        self.assertEqual(data.project("ph", row)[2], data.project("ph", changed)[2])
        self.assertIsNone(data.normalize("ph", [row], 1)[0][0][3])
        for bad in (dict(row, verdict="other"), dict(row, cohort="2024-13"), dict(row, slug="")):
            with self.assertRaises(ValueError):
                data.normalize("ph", [bad], 1)
