"""No Oracle/network/model; prove the new one-shot operator does not retry."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import operations_quality_exam_case1 as op
import quality_exam_admission as q


class OneShotOperatorTests(unittest.TestCase):
    def exercise(self, fail=None, candidate='proposed_patch', dispatch_error=None):
        from hashlib import sha256
        from operations_quality_exam import components,prepare_operation
        parts=components();command,_=prepare_operation(parts,action='exam-enroll',expected_calls=11)
        events=[]
        def dispatch(command,payload):
            d=json.loads(payload)['request'];action=d['action'];events.append(action)
            if action==fail:raise dispatch_error or TimeoutError('synthetic delivery error')
            if action=='exam-enroll':return {'scope_sha256':q.CONFIG_SHA256,'historical_calls_sha256':'a'*64}
            if action=='exam-status':return {'scope_sha256':q.CONFIG_SHA256,'historical_calls_sha256':'a'*64,'ledger':{'reserved_calls':11}}
            if action=='execute':return {'status':'received-awaiting-client-ack','model':q.PRIMARY,
                'case_id':q.IDS[0],'turn':1,'response_sha256':'b'*64,'candidate':{'status':candidate}}
            if action=='ack':return {'status':'comparison-response-acknowledged'}
            raise AssertionError('No other operation')
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{
                'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1',
                'GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}), \
                patch('socket.socket',side_effect=AssertionError('No network')), \
                patch.object(op,'BUNDLE',parts['bundle_sha256']), \
                patch.object(op,'COMMAND',sha256(command.encode()).hexdigest()):
            # Test-only reviewed pins exercise the changed runtime. Production
            # constants remain frozen and MUST NOT silently authorize new code.
            path=Path(tmp)/'report.json'
            if fail:
                with self.assertRaises(ValueError):op.run(path,dispatch=dispatch,clock=lambda:1000000)
            else:op.run(path,dispatch=dispatch,clock=lambda:1000000)
            return events,json.loads(path.read_text())

    def test_exactly_one_execute_then_stop_for_dot(self):
        events,r=self.exercise()
        self.assertEqual(events,['exam-enroll','exam-status','execute','ack'])
        self.assertEqual(r['confirmed_new_attempts'],1)
        self.assertEqual(r['status'],'awaiting-independent-Dot-verdict')
        self.assertFalse(r['next_case_authorized']);self.assertIsNone(r['evaluator_verdict'])

    def test_keyless_failure_confirms_zero_new_attempts(self):
        events,r=self.exercise(fail='exam-enroll')
        self.assertEqual(events,['exam-enroll']);self.assertEqual(r['confirmed_new_attempts'],0)

    def test_uncertain_execute_does_not_claim_zero_or_retry(self):
        events,r=self.exercise(fail='execute')
        self.assertEqual(events.count('execute'),1);self.assertIsNone(r['confirmed_new_attempts'])
        self.assertFalse(r['automatic_recovery_or_retry'])

    def test_ack_failure_preserves_received_candidate_without_reinference(self):
        events,r=self.exercise(fail='ack')
        self.assertEqual(events.count('execute'),1)
        self.assertEqual(r['receipt_sha256'],q.digest(r['receipt']))
        self.assertEqual(r['confirmed_new_attempts'],1)

    def test_explicit_not_reserved_hold_retains_safe_reason_without_retry(self):
        from operations_oracle_ssh_probe import ComparisonDispatchHeld
        events,r=self.exercise(fail='execute',dispatch_error=ComparisonDispatchHeld('authority_packet_rejected','not_reserved'))
        self.assertEqual(r['confirmed_new_attempts'],0)
        self.assertEqual(r['failure_code'],'authority_packet_rejected')
        self.assertFalse(r['automatic_recovery_or_retry']);self.assertEqual(events.count('execute'),1)

    def test_ack_not_reserved_error_never_refunds_the_completed_inference(self):
        from operations_oracle_ssh_probe import ComparisonDispatchHeld
        _,r=self.exercise(fail='ack',dispatch_error=ComparisonDispatchHeld('authority_history_mismatch','not_reserved'))
        self.assertEqual(r['confirmed_new_attempts'],1);self.assertIn('receipt',r)

    def test_abstention_stops_without_another_case(self):
        events,r=self.exercise(candidate='abstain')
        self.assertEqual(events.count('execute'),1);self.assertEqual(r['status'],'stopped-non-candidate')

    def test_missing_live_authorization_never_dispatches(self):
        with patch.dict('os.environ',{},clear=True):
            with self.assertRaises(ValueError):op.run(dispatch=lambda *a:self.fail('Unexpected dispatch'))

    def test_frozen_production_source_pin_blocks_changed_runtime_before_dispatch(self):
        with patch.dict('os.environ',{'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1',
                'GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}), \
                patch.object(op,'BUNDLE','0'*64):
            with self.assertRaisesRegex(ValueError,'CI-validated source'):
                op.run(dispatch=lambda *a:self.fail('Source drift must not dispatch'))
