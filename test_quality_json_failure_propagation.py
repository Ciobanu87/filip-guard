"""Synthetic provider rejection and durable SQLite evidence; no network or keys."""
import json
import unittest
from unittest.mock import patch
import test_ai_comparison_corpus as h
from advisor_diagnostics import AdvisorFailure
from operations_oracle_groq_presence import persisted_json_rejection
from operations_oracle_ssh_probe import comparison_hold_report

class DurableJSONTests(unittest.TestCase):
    make_broker=h.ComparisonBrokerTests.make_broker
    setUp=h.ComparisonBrokerTests.setUp
    packet=h.ComparisonBrokerTests.packet
    response=h.ComparisonBrokerTests.response
    authority=h.ComparisonBrokerTests.authority
    authority_request=h.ComparisonBrokerTests.authority_request
    authority_packet=h.ComparisonBrokerTests.authority_packet

    def test_exact_persisted_rejection_propagates_consumed_failure_once(self):
        self.exchange.side_effect=AdvisorFailure('http_error','http',http_status=400,
            provider_code='json_validate_failed',provider_type='invalid_request_error')
        with self.assertRaisesRegex(ValueError,'Durable reserved JSON rejection; no retry'):
            self.authority(self.authority_packet())
        self.exchange.assert_called_once()
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)
        self.assertEqual(self.ledger.failure_diagnostic(self.model,self.case,1)['provider_code'],'json_validate_failed')
        with self.assertRaises(ValueError):self.authority(self.authority_packet())
        self.exchange.assert_called_once()  # No retry or refunded reservation.

    def test_unpersisted_or_wrong_slot_or_corrupt_evidence_stays_unknown(self):
        self.exchange.side_effect=AdvisorFailure('http_error','http',http_status=400,provider_code='json_validate_failed')
        packet=self.packet()
        with self.assertRaises(ValueError) as caught:self.broker.execute(packet,model=self.model,case=self.case,turn=1)
        args=(self.ledger,caught.exception,self.model,self.case,1,packet['request_sha256'])
        self.assertTrue(persisted_json_rejection(*args))
        self.assertFalse(persisted_json_rejection(*args[:-1],'f'*64))
        self.assertFalse(persisted_json_rejection(self.ledger,ValueError('Durable reserved JSON rejection; no retry'),*args[2:]))
        with self.ledger._connection() as db:db.execute("UPDATE failure_diagnostics SET body='{}'")
        self.assertFalse(persisted_json_rejection(*args))

    def test_non_json_provider_failure_is_not_misclassified(self):
        self.exchange.side_effect=AdvisorFailure('http_error','http',http_status=403,provider_code='invalid_api_key')
        with self.assertRaises(ValueError) as caught:self.authority(self.authority_packet())
        self.assertNotEqual(str(caught.exception),'Durable reserved JSON rejection; no retry')
        self.exchange.assert_called_once()

    def test_only_exact_failure_and_consumed_state_pair_is_accepted(self):
        report={'status':'comparison-held','automatic_retry_allowed':False,'key_exported':False,
            'failure_code':'authority_json_rejection','dispatch_state':'reserved_failed'}
        held=comparison_hold_report(json.dumps(report));self.assertEqual(held.dispatch_state,'reserved_failed')
        for change in ({'dispatch_state':'unknown'},{'dispatch_state':'not_reserved'},
                       {'failure_code':'authority_unknown_hold'},{'automatic_retry_allowed':True},
                       {'key_exported':True},{'message':'private'}):
            self.assertIsNone(comparison_hold_report(json.dumps({**report,**change})))

if __name__=='__main__':unittest.main()
