import unittest
from unittest.mock import Mock
import decision_replay as replay


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.batch = replay.component(replay.ROOT.parent/"NOX/tools/operations/decision_batch.py").DecisionBatch()
        self.receipts,self.fixtures = replay.replay_adapters()
        self.pin = "a"*64
        self.row = dict(case="ads:test", scope="ads", recipient="local", receipt=self.pin,
                        expires_at=50, revoked=False)

    def test_expiry_and_exact_scope(self):
        fixtures = self.fixtures
        rules = [self.row,dict(self.row,expires_at=60)]
        snapshot = fixtures.snapshot(rules,self.batch.allowed)
        for key in ("case","scope","recipient","receipt",None):
            for now in (False,49,50,59,60):
                args = [v if k!=key else "wrong" for k,v in list(self.row.items())[:4]]
                case,scope,recipient,pin = args
                query = (case,scope,pin,recipient,now)
                self.assertEqual(fixtures.permits(snapshot,*query),self.batch.allowed(rules,*query))
        with self.assertRaises(TypeError):
            snapshot["bad"]=1

    def test_corrupt_or_revoked_fixture(self):
        for patch in [dict(revoked=True),dict(expires_at=True),dict(scope=""),dict(extra=1)]:
            with self.assertRaises(ValueError):
                self.fixtures.snapshot([self.row,dict(self.row,**patch)],self.batch.allowed)

    def test_exact_bytes_and_scope(self):
        import json
        body = dict(production_authorized=False)
        pin = replay.digest(body)
        raw = json.dumps(dict(body=body,receipt=pin)).encode()
        verify = Mock(wraps=self.batch.verify)
        read = self.receipts.reader(verify)
        self.assertEqual(read(raw,pin),body)
        self.assertEqual(read(raw,pin),body)
        self.assertEqual(verify.call_count,1)
        for bad,key in [(raw,self.pin),(raw+b"x",pin),(bytearray(raw),pin)]:
            with self.assertRaises(ValueError):
                read(bad,key)
        self.assertEqual(self.receipts.reader(verify)(raw,pin),body)
        self.assertEqual(verify.call_count,4)

    def test_no_implicit_grant(self):
        snap = self.fixtures.snapshot([],self.batch.allowed)
        self.assertFalse(self.fixtures.permits(snap,"ads:test","ads",self.pin,"local",10))
