"""Disposable synthetic authority only; no model, Oracle or Dot oracle access."""
import copy
import json
from hashlib import sha256
from pathlib import Path
import unittest
from unittest.mock import patch

import quality_exam_admission as q
from advisor_diagnostics import AdvisorFailure
from test_quality_exam_broker import QualityExamBrokerTests

ROOT=Path(__file__).parent


class V2SupplementTests(unittest.TestCase):
    def setUp(self):
        self.f=QualityExamBrokerTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f;f.candidate();first=f.execute();f.finish(first)
        c=f.config['cases'][q.IDS[0]]
        q.record_verdict(f.ledger,case=q.IDS[0],candidate_sha256=sha256(f.reply['patches'][0]['replacement'].encode()).hexdigest(),
            oracle_sha256=c['oracle_sha256'],evaluator_sha256=c['evaluator_sha256'],accepted=True,trusted_evaluator_channel=True)
        f.now+=61;f.exchange.side_effect=AdvisorFailure('http_error','http',http_status=400,provider_code='json_validate_failed')
        with self.assertRaises(ValueError):f.execute(q.IDS[1])
        self.before=f.rows();self.config=q.prepare_v2((ROOT/'reports/quality-009-dot-public-handoff-20261203.json').read_bytes())
        self.binding=q.enroll_v2(f.ledger,self.config,owner_approved=True)
        # A much later new attempt must not inherit the old case's deadline.
        f.now+=864000
        b=f.b
        self.proof={g:True for g in ('owner_inference_approved','four_total_attempts_approved',
            'single_case2_v2_attempt_approved','resume_after_stop_approved','custody_independently_reviewed',
            'v2_custody_confirmed','free_plan_confirmed','no_billing_enabled','oracle_inference_approved',
            'synthetic_only','tokenizer_verified','oracle_context_verified','reservation_accounting_approved',
            'evaluator_channel_verified','remaining_quotas_confirmed')}
        self.proof.update(model=q.PRIMARY,approval_scope=q.V2_SCOPE,scope_sha256=q.V2_CONFIG_SHA256,
            baseline_sha256=self.binding['baseline_sha256'],maximum_exam_calls=4,automatic_retries=0,
            automatic_fallback=False,accounting_policy_sha256=b.RESERVATION_POLICY_SHA256,
            expires_at=f.now+240,permission_receipt_sha256=q.permission_evidence(f.ledger)['receipt_sha256'],
            requests_remaining=2,tokens_remaining_minute=8000,tokens_remaining_day=14192)
        self.broker=b.ComparisonBroker(f.ledger,manifest=f.manifest,initial_envelopes=f.envelopes,counter=f.counter,
            key_provider=f.key,exchange=f.exchange,authorize=lambda model:copy.deepcopy(self.proof),clock=lambda:f.now).attach_exam(self.config)
        f.key.reset_mock();f.exchange.reset_mock()
        f.exchange.side_effect=lambda *a:{'model':q.PRIMARY,'usage':{'prompt_tokens':1000,'completion_tokens':100,'total_tokens':1100},
            'choices':[{'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(f.reply)}}]}

    def execute(self,case=q.IDS[1]):
        req=self.f.request(case);source=req.sources[0]
        self.f.reply={'status':'proposed_patch','hypotheses':[{'summary':'Protocol-only synthetic control','evidence_ids':['symptom_1']}],
            'requested_probes':[],'patches':[{'path':source.path,'original_sha256':source.sha256,
                'replacement':source.content+'\n# protocol-only control, not a repair proof\n'}]}
        packet=self.broker.reviewed_packet(req,q.PRIMARY)
        return self.broker.execute(packet,model=q.PRIMARY,case=case,turn=q.V2_TURNS[case])

    def finish(self,receipt,*,accepted=True):
        f=self.f;f.ledger.retain_response(receipt);self.broker.acknowledge(receipt)
        c=self.config['cases'][receipt['case_id']]
        q.record_v2_verdict(f.ledger,case=receipt['case_id'],turn=receipt['turn'],
            candidate_sha256=sha256(receipt['candidate']['patches'][0]['replacement'].encode()).hexdigest(),
            receipt_sha256=q.digest(receipt),oracle_sha256=c['oracle_sha256'],evaluator_sha256=c['evaluator_sha256'],
            accepted=accepted,trusted_evaluator_channel=True)

    def test_two_new_attempts_preserve_thirteen_rows_and_never_repeat_case1(self):
        first=self.execute();self.assertEqual(first['turn'],2);self.finish(first)
        self.f.now+=61
        last=self.execute(q.IDS[2]);self.finish(last)
        self.assertEqual(len(self.f.rows()),15);self.assertEqual(self.f.exchange.call_count,2)
        self.assertTrue(all(r in self.f.rows() for r in self.before))
        for case in q.V2_TURNS:
            with self.assertRaises(ValueError):self.execute(case)
        packet=self.broker.reviewed_packet(self.f.request(q.IDS[0]),q.PRIMARY)
        with self.assertRaises(ValueError):self.broker.execute(packet,model=q.PRIMARY,case=q.IDS[0],turn=1)
        self.assertEqual(self.f.exchange.call_count,2)

    def test_every_gate_missing_or_numeric_boolean_denies_before_key_or_reserve(self):
        for name,value in list(self.proof.items()):
            if value is True:
                for invalid in (False,1):
                    self.proof[name]=invalid
                    with self.subTest(name=name,value=invalid),self.assertRaises(ValueError):self.execute()
                self.proof[name]=True
        self.f.key.assert_not_called();self.f.exchange.assert_not_called();self.assertEqual(self.f.rows(),self.before)

    def test_unknown_quotas_old_ceiling_old_scope_and_bad_baseline_are_not_admitted(self):
        for field,value in (('maximum_exam_calls',3),('maximum_exam_calls',True),('approval_scope',q.SCOPE),
                ('baseline_sha256','a'*64),('tokens_remaining_day',7096),('requests_remaining',1),
                ('tokens_remaining_minute',None),('expires_at',float('nan')),('permission_receipt_sha256','a'*64)):
            old=self.proof[field];self.proof[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.execute()
            self.proof[field]=old
        self.f.key.assert_not_called();self.assertEqual(self.f.rows(),self.before)

    def test_first_error_consumes_third_attempt_and_stops_all_new_dispatch(self):
        self.f.exchange.side_effect=AdvisorFailure('http_error','http',http_status=400,provider_code='json_validate_failed')
        with self.assertRaises(ValueError):self.execute()
        self.assertEqual(len(self.f.rows()),14)
        self.f.now+=61
        for case in q.V2_TURNS:
            with self.assertRaises(ValueError):self.execute(case)
        self.assertEqual(self.f.exchange.call_count,1)
        self.assertTrue(all(r in self.f.rows() for r in self.before))

    def test_case3_requires_positive_exact_receipt_verdict(self):
        with self.assertRaises(ValueError):self.execute(q.IDS[2])
        receipt=self.execute();self.f.ledger.retain_response(receipt);self.broker.acknowledge(receipt)
        self.f.now+=61
        with self.assertRaises(ValueError):self.execute(q.IDS[2])
        self.finish(receipt,accepted=False)
        with self.assertRaises(ValueError):self.execute(q.IDS[2])
        self.assertEqual(self.f.exchange.call_count,1)
        with self.assertRaises(ValueError):self.finish(receipt,accepted=True)

    def test_ack_uncertainty_does_not_refund_or_release_case3(self):
        receipt=self.execute();self.f.ledger.retain_response(receipt);self.f.now+=61
        with self.assertRaises(ValueError):self.execute(q.IDS[2])
        self.assertEqual(len(self.f.rows()),14);self.assertEqual(self.f.exchange.call_count,1)

    def test_original_row_or_verdict_tampering_blocks_reopen(self):
        with self.f.ledger._connection() as db:db.execute("UPDATE calls SET started=started+1 WHERE case_id=? AND turn=1",(q.IDS[1],))
        with self.assertRaises(ValueError):self.execute()
        self.f.key.assert_not_called()

    def test_enrollment_is_keyless_idempotent_and_requires_explicit_approval(self):
        with self.assertRaises(ValueError):q.enroll_v2(self.f.ledger,self.config)
        self.assertEqual(q.enroll_v2(self.f.ledger,self.config,owner_approved=True),self.binding)
        self.assertEqual(self.f.rows(),self.before);self.f.key.assert_not_called()

    def test_wire_drift_is_refused_before_reserve_and_key(self):
        packet=self.broker.reviewed_packet(self.f.request(q.IDS[1]),q.PRIMARY)
        self.assertIs(json.loads(packet['body'])['include_reasoning'],False)
        p=json.loads(packet['body']);p['include_reasoning']=0
        packet.update(body=json.dumps(p).encode());packet['request_sha256']=sha256(packet['body']).hexdigest()
        with self.assertRaises(ValueError):self.broker.execute(packet,model=q.PRIMARY,case=q.IDS[1],turn=2)
        self.f.key.assert_not_called();self.assertEqual(self.f.rows(),self.before)

    def test_actual_dispatch_preparation_and_authority_handler_share_the_same_scope(self):
        from operations_quality_exam import v2_components, prepare_v2_operation
        from operations_oracle_groq_presence import process_comparison_request
        parts=v2_components();self.proof['source_bundle_sha256']=parts['bundle_sha256']
        command,raw=prepare_v2_operation(parts,action='execute',expected_calls=13,approval=self.proof,case=q.IDS[1])
        import shlex
        compile(shlex.split(command)[-1],'<actual reviewed v2 launcher>','exec')
        data=json.loads(raw)['request']
        # Configure a synthetic candidate through the fixture, not a real model.
        req=self.f.request(q.IDS[1]);source=req.sources[0]
        self.f.reply={'status':'proposed_patch','hypotheses':[{'summary':'Protocol-only','evidence_ids':['symptom_1']}],
            'requested_probes':[],'patches':[{'path':source.path,'original_sha256':source.sha256,
                'replacement':source.content+'\n# protocol-only\n'}]}
        receipt=process_comparison_request(self.f.b,data,expected_manifest_sha256=q.digest(parts['manifest']),
            expected_envelopes_sha256=q.digest(parts['initial_envelopes']),expected_renderer_sha256=None,
            journal_path=self.f.ledger.path,key_provider=self.f.key,exchange=self.f.exchange,
            authorize=lambda model:self.proof,clock=lambda:self.f.now,
            expected_reservation_policy_sha256=self.f.b.RESERVATION_POLICY_SHA256)
        self.assertEqual(receipt['turn'],2);self.assertEqual(self.f.exchange.call_count,1)
        self.assertEqual(self.f.ledger.recover_response(q.PRIMARY,q.IDS[1],2),receipt)

    def test_operator_missing_current_free_or_custody_stops_before_any_dispatch(self):
        import tempfile,os
        import operations_quality_exam_next_case as op
        from operations_quality_exam import v2_components
        from unittest.mock import Mock
        parts=v2_components();now=self.f.now
        request={g:True for g in ('owner_approved','four_total_attempts_approved',
            'single_case2_v2_attempt_approved','resume_after_stop_approved','free_plan_currently_verified',
            'no_billing_enabled','remaining_quotas_confirmed','v2_custody_confirmed','evaluator_channel_verified')}
        request.update(launch_authorization_consumed=False,maximum_exam_calls=4,maximum_calls_this_job=1,
            automatic_retries=0,automatic_fallback=False,budget_lei=0,case_id=q.IDS[1],scope_sha256=q.V2_CONFIG_SHA256,
            source_bundle_sha256=parts['bundle_sha256'],account_evidence_at=now,
            requests_remaining=2,tokens_remaining_minute=8000,tokens_remaining_day=14192)
        op.validate_v2_request(parts,request,now)
        for field in ('free_plan_currently_verified','v2_custody_confirmed','remaining_quotas_confirmed'):
            request[field]=False
            with self.assertRaises(ValueError):op.validate_v2_request(parts,request,now)
            request[field]=True
        with self.assertRaises(ValueError):op.validate_v2_request(parts,request,now+301)
        request['free_plan_currently_verified']=False
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'request.json';path.write_text(json.dumps(request));dispatch=Mock()
            with patch.dict(os.environ,{'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1',
                'GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}):
                with self.assertRaises(ValueError):op.run_v2(path,output=Path(tmp)/'result.json',dispatch=dispatch,clock=lambda:now)
            dispatch.assert_not_called();self.assertFalse((Path(tmp)/'result.json').exists())

    def run_operator(self, fail=None, *, unknown=False, dispatch_error=None):
        import os,tempfile
        import operations_quality_exam_next_case as op
        from operations_quality_exam import v2_components
        from unittest.mock import Mock
        parts=v2_components();now=self.f.now
        request={g:True for g in ('owner_approved','four_total_attempts_approved',
            'single_case2_v2_attempt_approved','resume_after_stop_approved','free_plan_currently_verified',
            'no_billing_enabled','remaining_quotas_confirmed','v2_custody_confirmed','evaluator_channel_verified')}
        request.update(launch_authorization_consumed=False,maximum_exam_calls=4,maximum_calls_this_job=1,
            automatic_retries=0,automatic_fallback=False,budget_lei=0,case_id=q.IDS[1],scope_sha256=q.V2_CONFIG_SHA256,
            source_bundle_sha256=parts['bundle_sha256'],account_evidence_at=now,
            requests_remaining=2,tokens_remaining_minute=8000,tokens_remaining_day=14192)
        if unknown:
            request.update(quota_admission_policy='owner-approved-unknown-balance-v1',
                unknown_balance_owner_approved=True,remaining_quotas_confirmed=False,
                requests_remaining=None,tokens_remaining_minute=None,tokens_remaining_day=None,
                configured_requests_per_minute=30,configured_requests_per_day=1000,
                configured_tokens_per_minute=8000,configured_tokens_per_day=200000)
        first=json.loads((ROOT/'reports/quality-009-live-case1-20261203.json').read_text())
        events=[]
        # Protocol-only mock authority receipt, never an evaluator verdict/repair.
        receipt={'status':'received-awaiting-client-ack','model':q.PRIMARY,'case_id':q.IDS[1],'turn':2,
            'candidate':{'status':'proposed_patch','patches':[]},'response_sha256':'a'*64}
        def dispatch(command,raw):
            body=json.loads(raw)
            self.assertEqual(body['admission'].get('manifest_sha256'),q.digest(parts['manifest']))
            self.assertIs(body['admission']['remaining_quotas_confirmed'],not unknown)
            action=body['request']['action'];events.append(action)
            if action==fail:raise dispatch_error or TimeoutError('synthetic delivery uncertainty')
            if action=='exam-v2-enroll':return {'baseline_sha256':self.binding['baseline_sha256']}
            if action=='exam-v2-status':return {'scope_sha256':q.V2_CONFIG_SHA256,'baseline_sha256':self.binding['baseline_sha256'],
                'ledger':{'reserved_calls':13},'first_case_permission_evidence':{'receipt_sha256':first['receipt_sha256']}}
            if action=='execute':return receipt
            if action=='ack':return {'status':'comparison-response-acknowledged'}
            raise AssertionError('Unexpected operation')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'request.json';path.write_text(json.dumps(request));output=Path(tmp)/'result.json'
            with patch.dict(os.environ,{'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1',
                'GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}):
                if fail:
                    with self.assertRaises(ValueError):op.run_v2(path,output=output,dispatch=dispatch,clock=lambda:now)
                else:
                    op.run_v2(path,output=output,dispatch=dispatch,clock=lambda:now)
                    before=list(events)
                    with self.assertRaises(ValueError):op.run_v2(path,output=output,dispatch=dispatch,clock=lambda:now)
                    self.assertEqual(events,before)
            return events,json.loads(output.read_text())

    def test_operator_performs_one_exchange_retains_ack_and_waits_for_Dot(self):
        events,result=self.run_operator()
        self.assertEqual(events,['exam-v2-enroll','exam-v2-status','execute','ack'])
        self.assertEqual(result['confirmed_new_attempts'],1);self.assertEqual(result['total_exam_attempts'],3)
        self.assertEqual(result['status'],'awaiting-independent-Dot-verdict')
        self.assertFalse(result['next_case_authorized'])

    def test_operator_durable_json_failure_keeps_charge_and_stops_without_ack(self):
        from operations_oracle_ssh_probe import ComparisonDispatchHeld
        events,result=self.run_operator('execute',dispatch_error=ComparisonDispatchHeld('authority_json_rejection','reserved_failed'))
        self.assertEqual(events,['exam-v2-enroll','exam-v2-status','execute'])
        self.assertEqual(result['confirmed_new_attempts'],1);self.assertEqual(result['total_exam_attempts'],3)
        self.assertFalse(result['next_case_authorized']);self.assertFalse(result['automatic_recovery_or_retry'])
        self.assertEqual(result['status'],'stopped-v2-no-retry')

    def test_operator_unknown_delivery_keeps_uncertainty_without_replay(self):
        events,result=self.run_operator('execute')
        self.assertEqual(events.count('execute'),1);self.assertNotIn('ack',events)
        self.assertIsNone(result['confirmed_new_attempts']);self.assertFalse(result['automatic_recovery_or_retry'])

    def test_operator_failed_ack_retains_receipt_and_consumed_attempt(self):
        events,result=self.run_operator('ack')
        self.assertEqual(events.count('execute'),1);self.assertEqual(result['confirmed_new_attempts'],1)
        self.assertEqual(result['receipt_sha256'],q.digest(result['receipt']))

    def test_native_v2_launcher_admits_only_exact_owner_scope_before_credential_parent(self):
        import io,shlex,types
        from operations_quality_exam import v2_components, prepare_v2_operation
        parts=v2_components()
        for unknown in (False,True):
            for valid in (False,True):
                proof={**self.proof,'source_bundle_sha256':parts['bundle_sha256'],
                    'manifest_sha256':q.digest(parts['manifest']),'free_plan_confirmed':valid}
                if unknown:
                    proof.update(quota_admission_policy='owner-approved-unknown-balance-v1',
                        unknown_balance_owner_approved=True,remaining_quotas_confirmed=False,
                        requests_remaining=None,tokens_remaining_minute=None,tokens_remaining_day=None,
                        configured_requests_per_minute=30,configured_requests_per_day=1000,
                        configured_tokens_per_minute=8000,configured_tokens_per_day=200000)
                command,raw=prepare_v2_operation(parts,action='execute',expected_calls=13,approval=proof,case=q.IDS[1])
                source=shlex.split(command)[-1].rsplit('try:main()',1)[0]
                ns={};exec(compile(source,'<actual native v2 guard>','exec'),ns)
                with patch('os.geteuid',return_value=0),patch('signal.alarm'),patch('resource.setrlimit'),patch('os.umask'), \
                        patch('pwd.getpwnam',return_value=types.SimpleNamespace(pw_uid=999,pw_gid=999)), \
                        patch('sys.stdin',types.SimpleNamespace(buffer=io.BytesIO(raw))), \
                        patch('os.open',side_effect=AssertionError('No credential access')) as opened, \
                        patch('os.lstat',side_effect=RuntimeError('credential-parent-check-reached')) as stat:
                    if valid:
                        with self.assertRaisesRegex(RuntimeError,'credential-parent-check-reached'):ns['main']()
                        stat.assert_called_once()
                    else:
                        with self.assertRaisesRegex(ValueError,'Live admission held'):ns['main']()
                        stat.assert_not_called()
                    opened.assert_not_called()

    def test_generated_launcher_preserves_committed_failure_state_without_raw_error(self):
        import contextlib,io,shlex
        from operations_quality_exam import v2_components,prepare_v2_operation
        from operations_oracle_ssh_probe import comparison_hold_report
        parts=v2_components();proof={**self.proof,'source_bundle_sha256':parts['bundle_sha256']}
        command,_=prepare_v2_operation(parts,action='exam-v2-status',expected_calls=13,approval=proof)
        source=shlex.split(command)[-1];prefix,footer=source.rsplit('try:main()',1)
        ns={};exec(compile(prefix,'<reviewed launcher definitions>','exec'),ns)
        for message,expected in (('Durable reserved JSON rejection; no retry','reserved_failed'),
                                 ('private-secret-that-must-not-leak','unknown')):
            def fail():raise ValueError(message)
            ns['main']=fail;out=io.StringIO()
            with contextlib.redirect_stdout(out),patch('os.open',side_effect=AssertionError('No key')),patch('socket.socket',side_effect=AssertionError('No network')):
                with self.assertRaises(SystemExit):exec('try:main()'+footer,ns)
            held=comparison_hold_report(out.getvalue());self.assertEqual(held.dispatch_state,expected)
            self.assertNotIn('private-secret',out.getvalue())

    def unknown_balance(self):
        self.proof.update(quota_admission_policy='owner-approved-unknown-balance-v1',
            unknown_balance_owner_approved=True,remaining_quotas_confirmed=False,
            requests_remaining=None,tokens_remaining_minute=None,tokens_remaining_day=None,
            configured_requests_per_minute=30,configured_requests_per_day=1000,
            configured_tokens_per_minute=8000,configured_tokens_per_day=200000)

    def test_existing_unknown_balance_consent_never_expands_four_total_ceiling(self):
        self.unknown_balance()
        self.test_two_new_attempts_preserve_thirteen_rows_and_never_repeat_case1()

    def test_unknown_balance_cannot_replace_free_plan_or_invent_quota(self):
        self.unknown_balance()
        for field,value in (('free_plan_confirmed',False),('unknown_balance_owner_approved',False),
                ('tokens_remaining_day',200000),('configured_tokens_per_minute',7095),
                ('configured_tokens_per_day',14191),('maximum_exam_calls',5)):
            old=self.proof[field];self.proof[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.execute()
            self.proof[field]=old
        self.f.key.assert_not_called();self.assertEqual(self.f.rows(),self.before)

    def test_operator_retains_explicit_unknown_balance_without_claiming_verified_quotas(self):
        events,result=self.run_operator(unknown=True)
        self.assertEqual(events.count('execute'),1);self.assertEqual(result['confirmed_new_attempts'],1)


def load_tests(loader, tests, pattern):
    return loader.loadTestsFromTestCase(V2SupplementTests)
