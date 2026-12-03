"""Synthetic journal/provider tests only. Never run Dot's evaluator or repairs."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import quality_exam_admission as q
from test_ai_comparison_corpus import module

ROOT=Path(__file__).resolve().parent


class QualityExamBrokerTests(unittest.TestCase):
    def discovery(self):
        self.unknown_balance()
        self.proof.update(permission_admission_policy='first-case-authority-receipt-v1',
            first_case_permission_discovery_approved=True,model_permissions_confirmed=False,
            evaluator_channel_verified=True,permission_receipt_sha256=None)

    def candidate(self):
        source=self.request(q.IDS[0]).sources[0]
        self.reply={'status':'proposed_patch','hypotheses':[{'summary':'Protocol-only control',
            'evidence_ids':['symptom_1']}],'requested_probes':[],
            'patches':[{'path':source.path,'original_sha256':source.sha256,
                       'replacement':source.content+'\n# protocol-only candidate, not repair\n'}]}

    def test_discovery_requires_distinct_live_consent_and_private_channel(self):
        self.discovery()
        for field in ('first_case_permission_discovery_approved','evaluator_channel_verified',
                'owner_inference_approved','custody_independently_reviewed','free_plan_confirmed',
                'no_billing_enabled','unknown_balance_owner_approved'):
            self.proof[field]=False
            with self.subTest(field=field),self.assertRaises(ValueError):self.execute()
            self.proof[field]=True
        self.key.assert_not_called();self.exchange.assert_not_called()
        self.assertEqual(len(self.rows()),11)

    def test_discovery_rejects_fake_permission_unknown_policy_and_wrong_first_case(self):
        self.discovery()
        for field,value in (('model_permissions_confirmed',True),('permission_receipt_sha256','a'*64),
                ('permission_admission_policy','unreviewed'),('expires_at',self.now-1)):
            old=self.proof[field];self.proof[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.execute()
            self.proof[field]=old
        for case in q.IDS[1:]:
            with self.assertRaises(ValueError):self.execute(case)
        self.key.assert_not_called();self.assertEqual(len(self.rows()),11)

    def discovery_failure(self,error):
        self.discovery();self.exchange.side_effect=error
        with self.assertRaises(ValueError):self.execute()
        self.now+=61
        for case in q.IDS:
            with self.assertRaises(ValueError):self.execute(case,self.reopen())
        with self.assertRaises(ValueError):q.permission_evidence(self.ledger)
        self.assertEqual(self.exchange.call_count,1)
        self.assertEqual(len(self.rows()),12)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],7096)

    def test_discovery_403_stops_globally_and_retains_attempt(self):
        from advisor_diagnostics import AdvisorFailure
        self.discovery_failure(AdvisorFailure('http_error','http',http_status=403))

    def test_discovery_429_is_not_permission_evidence_or_retry_permission(self):
        from advisor_diagnostics import AdvisorFailure
        self.discovery_failure(AdvisorFailure('http_error','http',http_status=429))

    def test_discovery_timeout_stays_uncertain_after_restart(self):
        self.discovery_failure(TimeoutError('synthetic interrupted exchange'))

    def test_discovery_wrong_provider_model_never_releases_permission(self):
        self.discovery();original=self.exchange.side_effect
        self.exchange.side_effect=lambda *args:{**original(*args),'model':'openai/gpt-oss-20b'}
        with self.assertRaises(ValueError):self.execute()
        with self.assertRaises(ValueError):q.permission_evidence(self.ledger)
        self.now+=61
        with self.assertRaises(ValueError):self.execute(q.IDS[1],self.reopen())
        self.assertEqual(self.exchange.call_count,1)

    def test_discovery_abstention_or_invalid_response_cannot_release_next_case(self):
        self.discovery();report=self.execute();self.finish(report)
        with self.assertRaises(ValueError):q.permission_evidence(self.ledger)
        self.now+=61
        with self.assertRaises(ValueError):self.execute(q.IDS[1],self.reopen())
        self.assertEqual(self.exchange.call_count,1)

    def test_discovery_receipt_requires_retention_ack_exact_hash_and_independent_verdict(self):
        self.discovery();self.candidate();report=self.execute()
        with self.assertRaises(ValueError):q.permission_evidence(self.ledger)
        self.ledger.retain_response(report)
        with self.assertRaises(ValueError):q.permission_evidence(self.ledger)
        self.broker.acknowledge(report);evidence=q.permission_evidence(self.ledger)
        self.assertEqual(evidence['receipt_sha256'],q.digest(report))
        self.now+=61
        for pin in (None,'a'*64,evidence['receipt_sha256']):
            self.proof['permission_receipt_sha256']=pin
            with self.subTest(pin=pin),self.assertRaises(ValueError):self.execute(q.IDS[1],self.reopen())
        self.assertEqual(self.exchange.call_count,1)  # Correct pin still lacks independent verdict.
        c=self.config['cases'][q.IDS[0]]
        q.record_verdict(self.ledger,case=q.IDS[0],candidate_sha256=sha256(self.reply['patches'][0]['replacement'].encode()).hexdigest(),
            oracle_sha256=c['oracle_sha256'],evaluator_sha256=c['evaluator_sha256'],accepted=False,trusted_evaluator_channel=True)
        with self.assertRaises(ValueError):self.execute(q.IDS[1],self.reopen())

    def test_discovery_three_case_protocol_uses_authority_evidence_without_extra_calls(self):
        self.discovery()
        self.test_exact_three_case_authority_protocol_reuses_transport_and_retains_fourteen_calls()

    def test_discovery_invalid_success_is_retained_but_never_permission_evidence(self):
        self.discovery();original=self.exchange.side_effect
        def malformed(*args):
            result=original(*args)
            result['choices'][0]['message']['content']='not valid JSON'
            return result
        self.exchange.side_effect=malformed
        report=self.execute();self.finish(report)
        self.assertEqual(report['outcome'],'protocol-error')
        with self.assertRaises(ValueError):q.permission_evidence(self.ledger)
        self.now+=61
        for case in q.IDS:
            with self.assertRaises(ValueError):self.execute(case,self.reopen())
        self.assertEqual(self.exchange.call_count,1)

    def test_discovery_early_second_call_never_sends_or_reads_key_again(self):
        self.discovery();self.candidate();report=self.execute();self.finish(report)
        self.proof['permission_receipt_sha256']=q.permission_evidence(self.ledger)['receipt_sha256']
        c=self.config['cases'][q.IDS[0]]
        q.record_verdict(self.ledger,case=q.IDS[0],candidate_sha256=sha256(self.reply['patches'][0]['replacement'].encode()).hexdigest(),
            oracle_sha256=c['oracle_sha256'],evaluator_sha256=c['evaluator_sha256'],accepted=True,trusted_evaluator_channel=True)
        self.now+=60
        with self.assertRaises(ValueError):self.execute(q.IDS[1],self.reopen())
        self.assertEqual(self.exchange.call_count,1);self.assertEqual(self.key.call_count,1)

    def test_actual_generated_launcher_discovery_gate_without_credential_access(self):
        import io,shlex,types
        from operations_quality_exam import components,prepare_operation
        self.discovery();parts=components()
        self.proof.update(source_bundle_sha256=parts['bundle_sha256'],manifest_sha256=q.digest(parts['manifest']))
        for approved in (False,True):
            self.proof['first_case_permission_discovery_approved']=approved
            command,raw=prepare_operation(parts,action='execute',case=q.IDS[0],expected_calls=11,approval=self.proof)
            source=shlex.split(command)[-1].rsplit('try:main()',1)[0]
            ns={};exec(compile(source,'<actual generated launcher>','exec'),ns)
            with patch('os.geteuid',return_value=0),patch('signal.alarm'),patch('resource.setrlimit'),patch('os.umask'), \
                    patch('pwd.getpwnam',return_value=types.SimpleNamespace(pw_uid=999,pw_gid=999)), \
                    patch('sys.stdin',types.SimpleNamespace(buffer=io.BytesIO(raw))), \
                    patch('os.open',side_effect=AssertionError('No credential access')) as opened, \
                    patch('os.lstat',side_effect=RuntimeError('Reached credential-parent validation')) as stat:
                if approved:
                    with self.assertRaisesRegex(RuntimeError,'Reached credential-parent'):ns['main']()
                    stat.assert_called_once()
                else:
                    with self.assertRaisesRegex(ValueError,'Live admission held'):ns['main']()
                    stat.assert_not_called()
                opened.assert_not_called()

    def unknown_balance(self):
        self.proof.update(quota_admission_policy='owner-approved-unknown-balance-v1',
            unknown_balance_owner_approved=True,remaining_quotas_confirmed=False,
            requests_remaining=None,tokens_remaining_minute=None,tokens_remaining_day=None,
            configured_requests_per_minute=30,configured_requests_per_day=1000,
            configured_tokens_per_minute=8000,configured_tokens_per_day=200000)

    def test_unknown_balance_requires_its_own_approval_without_inventing_quota(self):
        self.unknown_balance();self.proof['unknown_balance_owner_approved']=False
        with self.assertRaises(ValueError):self.execute()
        self.key.assert_not_called();self.assertEqual(len(self.rows()),11)
        self.proof['unknown_balance_owner_approved']=True
        receipt=self.execute();self.assertEqual(receipt['status'],'received-awaiting-client-ack')
        self.assertIsNone(self.proof['tokens_remaining_day'])
        self.assertFalse(self.proof['remaining_quotas_confirmed'])

    def test_unknown_balance_never_waives_custody_permissions_free_or_no_billing(self):
        self.unknown_balance()
        for field in ('custody_independently_reviewed','model_permissions_confirmed','free_plan_confirmed',
                      'no_billing_enabled','owner_inference_approved'):
            self.proof[field]=False
            with self.subTest(field=field),self.assertRaises(ValueError):self.execute()
            self.proof[field]=True
        self.key.assert_not_called();self.assertEqual(len(self.rows()),11)

    def test_unknown_balance_rejects_fake_remaining_or_insufficient_configured_limits(self):
        self.unknown_balance()
        for field,value in (('tokens_remaining_day',200000),('configured_tokens_per_minute',7095),
            ('configured_tokens_per_day',21287),('configured_requests_per_day',True)):
            old=self.proof[field];self.proof[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.execute()
            self.proof[field]=old
        self.key.assert_not_called()

    def test_unknown_balance_429_stops_all_cases_without_retry_or_refund(self):
        self.unknown_balance()
        from advisor_diagnostics import AdvisorFailure
        self.exchange.side_effect=AdvisorFailure('http_error','http',http_status=429)
        with self.assertRaises(ValueError):self.execute()
        self.now+=61
        for case in q.IDS:
            with self.assertRaises(ValueError):self.execute(case,self.reopen())
        self.assertEqual(self.exchange.call_count,1)
        self.assertEqual(len(self.rows()),12)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],7096)

    def test_unknown_balance_three_case_authority_protocol_remains_bound(self):
        self.unknown_balance()
        self.test_exact_three_case_authority_protocol_reuses_transport_and_retains_fourteen_calls()

    def setUp(self):
        self.net=patch('socket.socket',side_effect=AssertionError('No real network'));self.net.start();self.addCleanup(self.net.stop)
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.b=module('budget');corpus=module('corpus');public,_,self.manifest=corpus.load()
        self.envelopes={e['id']:corpus.investigator_envelope(e['id']) for e in public['cases']}
        self.ledger=self.b.ComparisonLedger(Path(tmp.name)/'synthetic.sqlite',manifest_sha256=q.digest(self.manifest),initialize=True)
        metrics=json.loads((ROOT/'reports/ai-comparison-final-metrics-20261201.json').read_text())
        # A fresh fabricated journal tests mechanics, not recovery of live history.
        with self.ledger._connection() as db:
            for i,r in enumerate(metrics['responses']):
                db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?)',('openai/'+r[0],r[1],r[2],sha256(str(i).encode()).hexdigest(),i+1,'complete',r[3],r[4],None))
            for i,(m,c,t) in enumerate(((q.PRIMARY,'calibration',1),(q.PRIMARY,'calibration-requalification',1),
                    ('openai/gpt-oss-20b','configuration-security-6',1),('openai/gpt-oss-20b','database-1',2))):
                db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?)',(m,c,t,sha256(('failed'+str(i)).encode()).hexdigest(),i+10,'failed',None,None,None))
        self.config=q.prepare((ROOT/'reports/quality-009-dot-public-handoff-20261203.json').read_bytes())
        self.before=self.rows()
        self.binding=q.enroll(self.ledger,self.config)
        self.now=1000000
        self.counter=self.b.ConservativeInputReservation(owner_approved=True)  # Test authorization only.
        self.key=Mock(return_value='gsk_'+'x'*30)
        self.reply={'status':'abstain','hypotheses':[],'requested_probes':[],'patches':[]}
        self.exchange=Mock(side_effect=lambda *a:{'model':q.PRIMARY,'usage':{
            'prompt_tokens':1000,'completion_tokens':100,'total_tokens':1100,
            'completion_tokens_details':{'reasoning_tokens':80}},
            'choices':[{'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(self.reply)}}]})
        self.proof={g:True for g in ('owner_inference_approved','custody_independently_reviewed','free_plan_confirmed',
            'no_billing_enabled','model_permissions_confirmed','remaining_quotas_confirmed','oracle_inference_approved',
            'synthetic_only','tokenizer_verified','oracle_context_verified','reservation_accounting_approved')}
        self.proof.update(model=q.PRIMARY,approval_scope=q.SCOPE,scope_sha256=self.config['sha256'],
            historical_calls_sha256=self.binding['historical_calls_sha256'],maximum_exam_calls=3,
            automatic_retries=0,automatic_fallback=False,accounting_policy_sha256=self.b.RESERVATION_POLICY_SHA256,
            expires_at=self.now+240,requests_remaining=3,tokens_remaining_minute=8000,tokens_remaining_day=21288)
        self.broker=self.reopen()

    def rows(self):
        with self.ledger._connection() as db:return db.execute('SELECT * FROM calls ORDER BY model,case_id,turn').fetchall()

    def reopen(self):
        ledger=self.b.ComparisonLedger(self.ledger.path,manifest_sha256=self.ledger.manifest)
        return self.b.ComparisonBroker(ledger,manifest=self.manifest,initial_envelopes=self.envelopes,counter=self.counter,
            key_provider=self.key,exchange=self.exchange,authorize=lambda model:copy.deepcopy(self.proof),clock=lambda:self.now).attach_exam(self.config)

    def request(self,case):
        from code_investigator import SourceFile,Evidence,InvestigationRequest
        r=self.config['cases'][case]['envelope']['request']
        return InvestigationRequest(case,tuple(SourceFile(s['path'],s['content']) for s in r['sources']),
            tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in r['observations']),r['available_probes'])

    def execute(self,case=q.IDS[0],broker=None):
        broker=broker or self.broker
        packet=broker.reviewed_packet(self.request(case),q.PRIMARY)
        return broker.execute(packet,model=q.PRIMARY,case=case,turn=1)

    def finish(self,report):
        self.ledger.retain_response(report);self.broker.acknowledge(report)

    def test_enrollment_preserves_all_eleven_calls_and_old_manifest(self):
        self.assertEqual(self.rows(),self.before)
        self.assertFalse(self.binding['inference_authorized'])
        self.assertEqual(q.enroll(self.ledger,self.config),self.binding)
        self.assertEqual(self.ledger.summary()['maximum_calls'],182)
        self.assertEqual(self.ledger.accounting_summary(now=20)['rolling_token_charge'],48882)

    def test_documented_v2_packet_cannot_reuse_frozen_exam_admission(self):
        from advisor_groq import comparison_body
        packet = self.broker.reviewed_packet(self.request(q.IDS[0]), q.PRIMARY)
        body, request_digest = comparison_body(self.request(q.IDS[0]), q.PRIMARY,
                                               profile='documented-v2')
        packet.update(body=body, request_sha256=sha256(body).hexdigest(),
                      investigation_sha256=request_digest)
        with self.assertRaises(ValueError):
            self.broker.execute(packet, model=q.PRIMARY, case=q.IDS[0], turn=1)
        self.key.assert_not_called()
        self.exchange.assert_not_called()
        self.assertEqual(self.rows(), self.before)

    def test_every_missing_gate_denies_before_key_and_reservation(self):
        for field in [k for k,v in self.proof.items() if v is True]:
            self.proof[field]=False
            with self.subTest(field=field),self.assertRaises(ValueError):self.execute()
            self.proof[field]=True
        self.key.assert_not_called();self.exchange.assert_not_called();self.assertEqual(self.rows(),self.before)

    def test_old_contest_approval_is_not_exam_approval(self):
        self.proof['approval_scope']='gpt-oss-controlled-batches-182-unknown-daily-balance'
        with self.assertRaises(ValueError):self.execute()
        self.key.assert_not_called();self.assertEqual(len(self.rows()),11)

    def test_changed_packet_or_config_rejected_without_calls(self):
        changed=copy.deepcopy(self.config);changed['cases'][q.IDS[0]]['body_sha256']='a'*64
        with self.assertRaises(ValueError):q.enroll(self.ledger,changed)
        request=self.request(q.IDS[0]);from dataclasses import replace
        request=replace(request,target_id=q.IDS[1])
        packet=self.broker.reviewed_packet(request,q.PRIMARY)
        with self.assertRaises(ValueError):self.broker.execute(packet,model=q.PRIMARY,case=q.IDS[1],turn=1)
        self.key.assert_not_called()

    def test_received_reply_lost_until_ack_holds_all_further_calls_after_restart(self):
        report=self.execute()
        self.ledger.retain_response(report)
        self.now+=61
        for case in q.IDS:
            with self.assertRaises(ValueError):self.execute(case,self.reopen())
        self.assertEqual(self.exchange.call_count,1)
        self.assertEqual(self.ledger.recover_response(q.PRIMARY,q.IDS[0],1),report)
        self.finish(report)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],1100)
        # Reasoning is included in completion, not charged again.
        self.assertEqual(len(self.rows()),12)

    def test_unknown_transport_retains_attempt_and_stops_every_case(self):
        self.exchange.side_effect=TimeoutError('synthetic lost reply')
        with self.assertRaises(ValueError):self.execute()
        self.now+=61
        for case in q.IDS:
            with self.assertRaises(ValueError):self.execute(case,self.reopen())
        self.assertEqual(self.exchange.call_count,1)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],7096)
        self.assertEqual(len(self.rows()),12)

    def test_quota_expiry_boolean_values_and_false_custody_cannot_authorize(self):
        for name,value in (('expires_at',self.now-1),('requests_remaining',True),('tokens_remaining_minute',7095),
            ('tokens_remaining_day',21287),('automatic_fallback',True),('maximum_exam_calls',182)):
            old=self.proof[name];self.proof[name]=value
            with self.subTest(field=name),self.assertRaises(ValueError):self.execute()
            self.proof[name]=old
        self.key.assert_not_called()

    def test_abstention_receipt_does_not_allow_next_case_or_retry(self):
        report=self.execute();self.finish(report);self.now+=61
        for case in q.IDS:
            with self.assertRaises(ValueError):self.execute(case,self.reopen())
        self.assertEqual(self.exchange.call_count,1)

    def test_old_history_cannot_be_changed_after_enrollment(self):
        with self.ledger._connection() as db:
            db.execute("UPDATE calls SET started=started+1 WHERE case_id='calibration'")
        with self.assertRaises(ValueError):self.execute()
        self.key.assert_not_called()

    def test_missing_or_unreviewed_candidate_verdict_cannot_release_next_case(self):
        self.reply={'status':'proposed_patch','hypotheses':[{'summary':'Protocol shape control only', 'evidence_ids':['symptom_1']}],
            'requested_probes':[],'patches':[{'path':'site_logic.py',
                'original_sha256':self.request(q.IDS[0]).sources[0].sha256,
                'replacement':self.request(q.IDS[0]).sources[0].content+'\n# protocol control; not a repair\n'}]}
        report=self.execute();self.finish(report);self.now+=61
        with self.assertRaises(ValueError):self.execute(q.IDS[1])
        c=self.config['cases'][q.IDS[0]]
        args=dict(case=q.IDS[0],candidate_sha256=sha256(self.reply['patches'][0]['replacement'].encode()).hexdigest(),
                  oracle_sha256=c['oracle_sha256'],evaluator_sha256=c['evaluator_sha256'],accepted=True)
        with self.assertRaises(ValueError):q.record_verdict(self.ledger,**args)
        q.record_verdict(self.ledger,**args,trusted_evaluator_channel=True)
        second=self.execute(q.IDS[1]);self.assertEqual(second['case_id'],q.IDS[1])
        self.assertEqual(len(self.rows()),13)

    def test_exact_three_case_authority_protocol_reuses_transport_and_retains_fourteen_calls(self):
        from operations_quality_exam import components,prepare_operation
        from operations_oracle_groq_presence import process_comparison_request
        parts=components();self.proof['manifest_sha256']=q.digest(parts['manifest'])
        self.proof['source_bundle_sha256']=parts['bundle_sha256']
        self.proof['trusted_evaluator_channel']=True
        def process(action,**kwargs):
            command,raw=prepare_operation(parts,action=action,expected_calls=len(self.rows()),approval=self.proof,**kwargs)
            import shlex
            compile(shlex.split(command)[-1],'<actual-pinned-exam-launcher>','exec')
            data=json.loads(raw)['request']
            return process_comparison_request(self.b,data,expected_manifest_sha256=q.digest(parts['manifest']),
                expected_envelopes_sha256=q.digest(parts['initial_envelopes']),expected_renderer_sha256=None,
                journal_path=self.ledger.path,key_provider=self.key,exchange=self.exchange,
                authorize=lambda model:self.proof,clock=lambda:self.now,expected_reservation_policy_sha256=self.b.RESERVATION_POLICY_SHA256)
        process('exam-enroll')
        for case in q.IDS:
            if self.proof.get('permission_admission_policy')=='first-case-authority-receipt-v1' and case!=q.IDS[0]:
                evidence=process('exam-status')['first_case_permission_evidence']
                self.proof['permission_receipt_sha256']=evidence['receipt_sha256']
            source=self.request(case).sources[0]
            # Intentionally NOT a repair; tests protocol and authenticated verdict
            # plumbing only. Dot's actual hidden evaluator is never invoked here.
            self.reply={'status':'proposed_patch','hypotheses':[{'summary':'Protocol-only control', 'evidence_ids':['symptom_1']}],
                'requested_probes':[],'patches':[{'path':source.path,'original_sha256':source.sha256,
                                               'replacement':source.content+'\n# protocol-only candidate\n'}]}
            report=process('execute',case=case)
            process('ack',case=case,verdict={'response_sha256':report['response_sha256']})
            c=self.config['cases'][case]
            process('exam-verdict',verdict={'case_id':case,'candidate_sha256':sha256(self.reply['patches'][0]['replacement'].encode()).hexdigest(),
                'oracle_sha256':c['oracle_sha256'],'evaluator_sha256':c['evaluator_sha256'],'accepted':True})
            self.now+=61
        self.assertEqual(len(self.rows()),14);self.assertEqual(self.exchange.call_count,3)
        self.assertEqual([r for r in self.rows() if not q.is_case(r[1])],self.before)
        for case in q.IDS:
            with self.assertRaises(ValueError):process('execute',case=case)
        self.assertEqual(self.exchange.call_count,3)

    def test_missing_approval_cannot_even_prepare_real_execution(self):
        from operations_quality_exam import components,prepare_operation
        parts=components()
        with self.assertRaises(ValueError):prepare_operation(parts,action='execute',expected_calls=11,case=q.IDS[0])
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_approval_for_different_runtime_cannot_prepare_dispatch(self):
        from operations_quality_exam import components,prepare_operation
        parts=components();self.proof['source_bundle_sha256']='a'*64
        with self.assertRaises(ValueError):
            prepare_operation(parts,action='execute',expected_calls=11,case=q.IDS[0],approval=self.proof)
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_usage_overflow_retains_conservative_charge_and_stops(self):
        self.exchange.side_effect=lambda *a:{'model':q.PRIMARY,'usage':{'prompt_tokens':4000,'completion_tokens':4000,'total_tokens':8000},'choices':[]}
        with self.assertRaises(ValueError):self.execute()
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],8000)
        self.now+=61
        with self.assertRaises(ValueError):self.execute(q.IDS[1],self.reopen())
        self.assertEqual(self.exchange.call_count,1)
