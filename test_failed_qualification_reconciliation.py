import importlib.util
from pathlib import Path
import tempfile
import unittest
from test_ai_comparison_corpus import module

spec = importlib.util.spec_from_file_location('reconciliation', Path(__file__).parent / 'deployment/reconcile_failed_qualification.py')
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.b = module('budget')
        self.path = Path(self.tmp.name) / 'journal.sqlite'
        self.ledger = self.b.ComparisonLedger(self.path, manifest_sha256=r.MANIFEST, initialize=True)
        self.ledger.reserve(self.b.MODELS[0], 'calibration', 1, 'b'*64,
                            now=1000, admitted=True, input_tokens=3000)

    def test_idempotent_restart_keeps_unknown_usage_charge_and_send_hold(self):
        with self.assertRaises(ValueError):
            self.ledger.finish(self.b.MODELS[0], 'calibration', 1)
        before = self.ledger.summary()
        self.assertEqual(r.reconcile(self.path), r.reconcile(self.path))
        reopened = self.b.ComparisonLedger(self.path, manifest_sha256=r.MANIFEST)
        self.assertEqual(reopened.summary(), before)
        self.assertEqual(reopened.accounting_summary(now=2000)['rolling_token_charge'], 7096)
        with self.assertRaises(ValueError):
            reopened.reserve(self.b.MODELS[1], 'calibration', 1, 'c'*64,
                             now=2000, admitted=True, input_tokens=3000)
        with reopened._connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM failure_reconciliation_audit').fetchone(), (1,))

    def test_uncertain_reservation_is_not_reclassified_as_failure(self):
        with self.assertRaises(ValueError):
            r.reconcile(self.path)
        self.assertEqual(self.ledger.summary()['reserved_calls'], 1)

    def test_missing_journal_is_not_created(self):
        missing = self.path.parent / 'missing.sqlite'
        with self.assertRaises(FileNotFoundError):
            r.reconcile(missing)
        self.assertFalse(missing.exists())
