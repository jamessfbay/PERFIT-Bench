import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from hotel_drift import attribute, weights
from hotel_trial import FIELDS, panel, save


class TransferTests(unittest.TestCase):
    def test_ties_keep_the_original_global_budget(self):
        self.assertEqual(weights([0.5, 0.5, 0.8, 0.1], 2), [0.5, 0.5, 1, 0])
        labels = [0, 1, 1, 0]
        rows = [({"hotel": k}, y, "2017-04-01") for k, y in zip("ABAB", labels)]
        inputs = dict(baseline=[0.5, 0.5, 0.8, 0.1], candidate=[0, 1, 1, 0],
                      labels=labels, divisor=2)
        report = dict(baseline=dict(slots=2, hits=1.5), candidate=dict(slots=2, hits=2))
        audit = SimpleNamespace(verify=lambda *a: True)
        slices = attribute(inputs, rows, report, audit)
        self.assertEqual(slices["hotel"]["B"]["baseline"], [0.5, 0.5])
        self.assertEqual(slices["month"]["2017-04"]["candidate"], [2, 2])
        report["baseline"]["hits"] = 1
        with self.assertRaisesRegex(ValueError, "attribution"):
            attribute(inputs, rows, report, audit)

    def test_future_categories_are_unknown_and_cannot_change_training(self):
        def row(value, stamp, label):
            return dict.fromkeys(FIELDS, value), label, stamp
        train = [row("A", "2015-08-01", 0), row("B", "2016-02-01", 1)]
        test = [row("C", "2017-04-01", 0), row("D", "2017-05-01", 1)]

        def hierarchical(training, rows, **kwargs):
            self.assertNotEqual(training[0][0]["hotel"].bit_length(),
                                training[1][0]["hotel"].bit_length())
            self.assertEqual(rows[0], rows[1])
            return [0.5, 0.5]

        def ensemble(x, y, target):
            self.assertEqual(y, [0, 1])
            self.assertEqual(len(target[0]), 3 * len(FIELDS))
            self.assertEqual(target[0], target[1])
            self.assertNotIn(target[0], x)
            return [0.5, 0.5]

        rank, model = SimpleNamespace(fit_predict=hierarchical), SimpleNamespace(predict=ensemble)
        panel(train, test, rank, model)
        with self.assertRaisesRegex(ValueError, "overlapping"):
            panel(train, train, rank, model)

    def test_existing_receipts_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            body = {"production_authorized": False}
            pin = save(path, body)
            self.assertEqual(save(path, body), pin)
            (path / (pin + ".json")).write_text("{}")
            with self.assertRaisesRegex(ValueError, "drift"):
                save(path, body)
