"""Synthetic continuation transport only; never execute Dot's private evaluator."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import operations_quality_exam_next_case as op
from operations_quality_exam import components
import quality_exam_admission as q

ROOT=Path(__file__).parent


class NextCaseOperatorTests(unittest.TestCase):
    def setUp(self):
        self.prior=json.loads((ROOT/'reports/quality-009-live-case1-20261203.json').read_text())
        self.verdict=json.loads((ROOT/'reports/quality-009-dot-case1-owner-relay-20261203.json').read_text())
        self.request={'case_id':q.IDS[1],'owner_approved':True,'owner_private_relay_verified':True,
            'launch_authorization_consumed':False,'maximum_exam_calls':3,'maximum_calls_this_job':1,
            'automatic_retries':0,'automatic_fallback':False,'budget_lei':0,
            'prior_receipt_path':str(ROOT/'reports/quality-009-live-case1-20261203.json')}

    def exercise(self,fail=None,break_verdict=False,dispatch_error=None):
        from hashlib import sha256
        from operations_quality_exam import prepare_operation
        parts=components();command,_=prepare_operation(parts,action='exam-enroll',expected_calls=11)
        events=[]
        def dispatch(command,payload):
            d=json.loads(payload)['request'];action=d['action'];events.append(action)
            self.assertNotEqual(d.get('case_id'),q.IDS[0]) if action=='execute' else None
            if action==fail:raise dispatch_error or TimeoutError('synthetic delivery error')
            state={'scope_sha256':q.CONFIG_SHA256,'historical_calls_sha256':self.prior['historical_calls_sha256'],
                'ledger':{'reserved_calls':12},'first_case_permission_evidence':{
                    'receipt_sha256':self.prior['receipt_sha256'],
                    'response_sha256':self.prior['receipt']['response_sha256']}}
            if action=='exam-status':return state
            if action=='exam-verdict':
                self.assertEqual(d['candidate_sha256'],self.verdict['candidate_sha256'])
                self.assertTrue(json.loads(payload)['admission']['trusted_evaluator_channel'])
                return state
            if action=='execute':
                self.assertEqual(d['expected_reserved_calls'],12)
                self.assertEqual(json.loads(payload)['admission']['permission_receipt_sha256'],self.prior['receipt_sha256'])
                return {'status':'received-awaiting-client-ack','model':q.PRIMARY,'case_id':q.IDS[1],
                    'turn':1,'response_sha256':'b'*64,'candidate':{'status':'proposed_patch'}}
            if action=='ack':
                self.assertEqual(d['expected_reserved_calls'],13)
                return {'status':'comparison-response-acknowledged'}
            raise AssertionError('No other operation')
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{
                'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1',
                'GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}), \
                patch('socket.socket',side_effect=AssertionError('No real network')), \
                patch.object(op,'BUNDLE',parts['bundle_sha256']), \
                patch.object(op,'COMMAND',sha256(command.encode()).hexdigest()):
            # Only synthetic tests accept new pins; stopped live approvals and
            # the real authority are never changed by this fixture.
            directory=Path(tmp);v=directory/'verdict.json'
            verdict=copy.deepcopy(self.verdict)
            if break_verdict:verdict['candidate_sha256']='a'*64
            v.write_text(json.dumps(verdict));self.request['owner_verdict_path']=str(v)
            path=directory/'request.json';path.write_text(json.dumps(self.request));out=directory/'result.json'
            if fail or break_verdict:
                with self.assertRaises(ValueError):op.run(path,output=out,dispatch=dispatch,clock=lambda:1000000)
            else:op.run(path,output=out,dispatch=dispatch,clock=lambda:1000000)
            return events,json.loads(out.read_text()) if out.exists() else None

    def test_registers_exact_owner_verdict_before_one_case2_exchange(self):
        events,result=self.exercise()
        self.assertEqual(events,['exam-status','exam-verdict','execute','ack'])
        self.assertTrue(result['prior_verdict_registered']);self.assertEqual(result['total_exam_attempts'],2)
        self.assertFalse(result['next_case_authorized']);self.assertIsNone(result['evaluator_verdict'])

    def test_mismatched_private_verdict_blocks_before_any_operation(self):
        events,result=self.exercise(break_verdict=True)
        self.assertEqual(events,[]);self.assertIsNone(result)

    def test_unregistered_verdict_never_allows_inference(self):
        events,result=self.exercise(fail='exam-verdict')
        self.assertEqual(events,['exam-status','exam-verdict'])
        self.assertEqual(result['confirmed_new_attempts'],0)

    def test_uncertain_inference_is_not_reported_zero_and_never_retried(self):
        events,result=self.exercise(fail='execute')
        self.assertEqual(events.count('execute'),1);self.assertIsNone(result['confirmed_new_attempts'])
        self.assertFalse(result['automatic_recovery_or_retry'])

    def test_ack_failure_preserves_the_new_receipt_without_another_send(self):
        events,result=self.exercise(fail='ack')
        self.assertEqual(events.count('execute'),1)
        self.assertEqual(result['receipt_sha256'],q.digest(result['receipt']))

    def test_explicit_pre_reservation_hold_does_not_invent_an_inference_attempt(self):
        from operations_oracle_ssh_probe import ComparisonDispatchHeld
        events,r=self.exercise(fail='execute',dispatch_error=ComparisonDispatchHeld('authority_history_mismatch','not_reserved'))
        self.assertEqual(r['confirmed_new_attempts'],0)
        self.assertEqual(r['failure_code'],'authority_history_mismatch')
        self.assertFalse(r['automatic_recovery_or_retry']);self.assertEqual(events.count('execute'),1)

    def test_ack_not_reserved_error_cannot_refund_the_received_attempt(self):
        from operations_oracle_ssh_probe import ComparisonDispatchHeld
        _,r=self.exercise(fail='ack',dispatch_error=ComparisonDispatchHeld('authority_history_mismatch','not_reserved'))
        self.assertEqual(r['confirmed_new_attempts'],1);self.assertIn('receipt',r)

    def test_case1_replay_and_consumed_grant_rejected_before_network(self):
        self.request['case_id']=q.IDS[0]
        with self.assertRaises(ValueError):self.exercise()
        self.request['case_id']=q.IDS[1];self.request['launch_authorization_consumed']=True
        with self.assertRaises(ValueError):self.exercise()

    def test_negative_or_wrong_seal_or_non_owner_verdict_is_not_admitted(self):
        parts=components()
        for field,value in (('accepted',False),('scope_sha256','a'*64),('receipt_sha256','a'*64),
                ('response_sha256','a'*64),('oracle_sha256','a'*64),('evaluator_sha256','a'*64)):
            v={**self.verdict,field:value}
            with self.subTest(field=field),self.assertRaises(ValueError):op.reviewed_verdict(parts,self.request,self.prior,v)
        self.request['owner_private_relay_verified']=False
        with self.assertRaises(ValueError):op.reviewed_verdict(parts,self.request,self.prior,self.verdict)
