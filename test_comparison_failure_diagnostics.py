"""Offline error durability and redaction; no network, keys or Oracle access."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import test_ai_comparison_corpus as helpers
module=helpers.module

class FailureDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.b=module('budget');self.path=Path(self.tmp.name)/'journal.sqlite'
        self.ledger=self.b.ComparisonLedger(self.path,manifest_sha256='a'*64,initialize=True)
        self.model=self.b.MODELS[0]
        self.ledger.reserve(self.model,'calibration',1,'b'*64,now=1000,admitted=True,input_tokens=500)

    def test_restart_preserves_only_allowlisted_diagnostic_and_charge(self):
        secret='gsk_'+'DO_NOT_SAVE'*8
        self.ledger.fail(self.model,'calibration',1,diagnostic={'stage':'http','code':'http_error',
            'http_status':403,'provider_code':'model_permission_blocked_org',
            'provider_type':'permissions_error','authorization':secret,'message':secret,'traceback':secret})
        reopened=self.b.ComparisonLedger(self.path,manifest_sha256='a'*64)
        result=reopened.failure_diagnostic(self.model,'calibration',1)
        self.assertEqual(result,{'stage':'http','code':'http_error','http_status':403,
            'provider_code':'model_permission_blocked_org','provider_type':'permissions_error'})
        self.assertNotIn(secret,self.path.read_bytes().decode('latin1'))
        self.assertEqual(reopened.summary()['reserved_calls'],1)
        self.assertEqual(reopened.summary()['unresolved_or_failed'],1)
        with self.assertRaises(ValueError):reopened.reserve(self.b.MODELS[1],'calibration',1,'c'*64,
            now=2000,admitted=True,input_tokens=500)
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)

    def test_arbitrary_stage_and_provider_code_cannot_smuggle_secrets(self):
        bad='gsk_'+'x'*30
        self.ledger.fail(self.model,'calibration',1,diagnostic={'stage':bad,'code':bad,
            'provider_code':bad,'http_status':True,'tokens_per_minute_remaining':bad})
        self.assertEqual(self.ledger.failure_diagnostic(self.model,'calibration',1),
            {'stage':'unknown','code':'unknown'})

    def test_malformed_values_are_sanitized_without_serializing_them(self):
        for value in (None,[],{'stage':[], 'code':{},'message':'private'},True):
            self.assertEqual(self.b.sanitized_failure_diagnostic(value),{'stage':'unknown','code':'unknown'})

    def test_storage_failure_rolls_back_failure_transition_and_never_refunds(self):
        with self.ledger._connection() as db:db.execute('DROP TABLE failure_diagnostics')
        with self.assertRaises(sqlite3.OperationalError):
            self.ledger.fail(self.model,'calibration',1,diagnostic={'stage':'read','code':'timeout'})
        with self.ledger._connection() as db:
            self.assertEqual(db.execute('SELECT state FROM calls').fetchone()[0],'reserved')
        self.assertEqual(self.ledger.summary()['reserved_calls'],1)

    def test_legacy_upgrade_is_explicit_and_never_invents_historical_error(self):
        with self.ledger._connection() as db:
            db.execute('DROP TABLE failure_diagnostics')
            db.execute("UPDATE calls SET state='failed'")
        reopened=self.b.ComparisonLedger(self.path,manifest_sha256='a'*64)
        before=reopened.summary()
        self.assertIsNone(reopened.failure_diagnostic(self.model,'calibration',1))
        with self.assertRaises(sqlite3.OperationalError):reopened.diagnostic_storage_ready()
        with self.assertRaises(ValueError):reopened.provision_diagnostic_storage()
        reopened.provision_diagnostic_storage(owner_approved=True)
        reopened.provision_diagnostic_storage(owner_approved=True)
        self.assertIsNone(reopened.failure_diagnostic(self.model,'calibration',1))
        self.assertEqual(reopened.summary(),before)

    def test_tampered_diagnostic_is_rejected_without_returning_it(self):
        self.ledger.fail(self.model,'calibration',1,diagnostic={'stage':'read','code':'timeout'})
        with self.ledger._connection() as db:db.execute("UPDATE failure_diagnostics SET body='{}'")
        with self.assertRaises(ValueError):self.ledger.failure_diagnostic(self.model,'calibration',1)

class BrokerDiagnosticIntegrationTests(unittest.TestCase):
    make_broker=helpers.ComparisonBrokerTests.make_broker
    response=helpers.ComparisonBrokerTests.response
    packet=helpers.ComparisonBrokerTests.packet
    def setUp(self):helpers.ComparisonBrokerTests.setUp(self)

    def test_provider_403_is_durable_after_broker_exception_without_second_exchange(self):
        from advisor_diagnostics import AdvisorFailure
        self.exchange.side_effect=AdvisorFailure('http_error','http',http_status=403,
            provider_code='model_permission_blocked_project')
        with self.assertRaises(ValueError) as caught:
            self.broker.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.assertTrue(caught.exception.diagnostic_persisted)
        reopened=self.budget.ComparisonLedger(self.ledger.path,manifest_sha256=self.ledger.manifest)
        self.assertEqual(reopened.failure_diagnostic(self.model,self.case,1)['provider_code'],
            'model_permission_blocked_project')
        self.exchange.assert_called_once()
        self.assertEqual(reopened.summary()['reserved_calls'],3)

    def test_unavailable_diagnostic_storage_blocks_before_key_or_reservation(self):
        with self.ledger._connection() as db:db.execute('DROP TABLE failure_diagnostics')
        with self.assertRaises(sqlite3.OperationalError):
            self.broker.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.key.assert_not_called();self.exchange.assert_not_called()
        self.assertEqual(self.ledger.summary()['reserved_calls'],2)
