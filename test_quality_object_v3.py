"""Fresh end-to-end v3 probes: original schema + synthetic 14-row authority only."""
import copy
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock,patch
import quality_exam_admission as q
import operations_quality_object_v3 as op
from quality_object_v3_runtime import process,validate_proof
from quality_object_diagnostic import digest,CASE,MODEL,TURN,verify_bound_receipt
import test_quality_exam_v2_supplement as fixtures

class LiveV3Tests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.V2SupplementTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        # One synthetic failure in the already-enrolled v2 slot gives original14.
        self.f.f.exchange.side_effect=qerror()
        self.f.execute_failure=None
        with self.assertRaises(ValueError):self.f.execute()
        self.path=self.f.f.ledger.path;self.runtime=self.f.f.b
        self.f.f.now+=1000
        self.parts=op.components();self.c=self.parts['context'];now=self.f.f.now
        self.proof={g:True for g in ('live_enabled','ready_for_live_execution','owner_inference_approved','single_v3_diagnostic_approved',
            'resume_after_stop_approved','free_plan_confirmed','no_billing_enabled','custody_independently_reviewed',
            'evaluator_channel_verified','dot_v3_route_reviewed','exact_ci_8_success','synthetic_only','reservation_accounting_approved')}
        self.proof.update(owner_approval_kind='new-explicit-v3-approval-after-stop',owner_approval_provenance='SYNTHETIC offline test only',
            launch_authorization_consumed=False,scope_sha256=self.c['scope_sha256'],code_bundle_sha256=self.c['code_bundle_sha256'],
            maximum_exam_attempts=4,maximum_new_calls=1,automatic_retries=0,automatic_fallback=False,budget_lei=0,
            account_evidence_at=now,expires_at=now+240,quota_admission_policy='verified',remaining_quotas_confirmed=True,
            requests_remaining=1,tokens_remaining_minute=7096,tokens_remaining_day=7096)
        self.review_path=self.path.parent/'synthetic-dot-review.json'
        review={'schema':'quality-009-dot-v3-route-review-v1','reviewed_scope_sha256':self.c['scope_sha256'],
            'reviewed_code_bundle_sha256':self.c['code_bundle_sha256'],'reviewed_ci_source_commit':'a'*40,
            'approved_for_single_diagnostic':True,'inference_authorized':False,'exam_attempts_consumed':3,
            'maximum_exam_attempts':4,'blocking_findings':[]}
        self.review_path.write_text(json.dumps(review))
        self.proof.update(dot_review_path=str(self.review_path),dot_review_sha256=sha256(self.review_path.read_bytes()).hexdigest(),ci_source_commit='a'*40)
        self.key=Mock(return_value='gsk_'+'synthetic'*6);self.exchange=Mock(side_effect=self.reply)
        self.before=self.snapshot()
        state=self.call('status');self.proof['authority_before_sha256']=state['authority_before_sha256']
        self.proof['permission_admission_policy']='original-accepted-case1-receipt'
        self.proof['first_case_permission_receipt_sha256']=state['first_case_permission_receipt_sha256']

    def confirmed_operator_proof(self,retained,prior=None):
        # Explicit synthetic owner confirmation, never produced by run/recover.
        receipt=retained['receipt'];proof=op.receipt_access_proof(prior or self.proof,self.c,response_sha256=receipt['response_sha256'])
        proof['operator_delivery']={'schema':'v3-owner-private-delivery-v1','channel':'original-authenticated-owner-relay',
            'operator':'Ciobanu87','receipt_sha256':retained['receipt_sha256'],'received_bytes_sha256':retained['receipt_sha256'],
            'response_sha256':receipt['response_sha256'],'confirmation_sha256':'c'*64}
        return proof

    def snapshot(self):
        import sqlite3
        with sqlite3.connect(self.path) as db:
            return {t:db.execute('SELECT * FROM '+t).fetchall() for t in
                ('calls','response_store','failure_diagnostics','quality009_verdicts','quality009_v2_preparation')}

    def reply(self,*args):
        return json.dumps({'object':'chat.completion','model':MODEL,
            'usage':{'prompt_tokens':1100,'completion_tokens':100,'total_tokens':1200},
            'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(
                {'status':'abstain','hypotheses':[],'requested_probes':[],'patches':[]})}}]}).encode()

    def call(self,action):
        return process(self.runtime,self.c,action,self.proof,journal=self.path,key_provider=self.key,
            exchange=self.exchange,clock=lambda:self.f.f.now)

    def test_complete_real_journal_reserve_exact_exchange_atomic_retain_verify_ack_no_next_case(self):
        def exchange(body,key,timeout):
            self.assertEqual(len(self.snapshot()['calls']),15)
            self.assertEqual(self.snapshot()['calls'][-1][5],'reserved')
            self.assertEqual(sha256(body).hexdigest(),self.c['contract']['body_sha256'])
            return self.reply()
        self.exchange.side_effect=exchange
        result=self.call('execute');self.assertEqual(result['confirmed_new_attempts'],1)
        receipt=result['receipt'];self.assertEqual(receipt['origin']['raw_response_sha256'],sha256(self.reply()).hexdigest())
        request,_=__import__('quality_object_v3_runtime').packet_for(self.c)
        self.assertTrue(verify_bound_receipt(self.path,request,receipt,contract=self.c['contract'],scope_sha256=self.c['scope_sha256'],
            expected_authority_before_sha256=self.proof['authority_before_sha256'])['authority_binding_verified'])
        self.proof=self.confirmed_operator_proof(result);self.call('ack');self.call('ack')
        self.assertEqual(self.exchange.call_count,1);self.assertEqual(self.key.call_count,1)
        after=self.snapshot()
        self.assertEqual(after['calls'][:-1],self.before['calls'])
        for t in ('quality009_verdicts','quality009_v2_preparation','failure_diagnostics'):self.assertEqual(after[t],self.before[t])
        self.assertFalse(result['next_case_authorized'])
        with self.assertRaises(ValueError):self.call('execute')
        self.assertEqual(self.exchange.call_count,1)

    def test_provider_error_counts_final_attempt_retains_diagnostic_and_never_retries(self):
        self.exchange.side_effect=qerror()
        result=self.call('execute');self.assertEqual(result['status'],'v3-stopped-after-reservation')
        self.assertEqual(result['confirmed_new_attempts'],1);self.assertTrue(result['diagnostic_persisted'])
        self.assertEqual(self.snapshot()['calls'][-1][5],'failed')
        with self.assertRaises(ValueError):self.call('execute')
        with self.assertRaises(ValueError):self.call('recover')
        self.exchange.assert_called_once()

    def test_bad_metadata_or_semantics_never_yield_receipt_or_unlock(self):
        d=json.loads(self.reply());d['choices'][0]['index']=True
        self.exchange.return_value=json.dumps(d).encode();self.exchange.side_effect=None
        result=self.call('execute');self.assertEqual(result['status'],'v3-stopped-after-reservation')
        self.assertFalse(result['next_case_authorized']);self.assertEqual(len(self.snapshot()['response_store']),len(self.before['response_store']))
        self.assertEqual(len(self.snapshot()['calls']),15)

    def test_all_authorization_free_quota_review_gates_hold_before_key_or_reserve(self):
        for field in ('live_enabled','owner_inference_approved','free_plan_confirmed','no_billing_enabled','dot_v3_route_reviewed','exact_ci_8_success','remaining_quotas_confirmed'):
            old=self.proof[field];self.proof[field]=False
            with self.subTest(field=field),self.assertRaises(ValueError):self.call('execute')
            self.proof[field]=old
        self.key.assert_not_called();self.exchange.assert_not_called();self.assertEqual(self.snapshot(),self.before)

    def test_corrupt_baseline_wrong_model_or_case_and_quota_bounds_hold(self):
        for field,value in (('authority_before_sha256','f'*64),('tokens_remaining_minute',7095),
                ('account_evidence_at',self.f.f.now-301),('maximum_exam_attempts',5),('first_case_permission_receipt_sha256','f'*64)):
            old=self.proof[field];self.proof[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.call('execute')
            self.proof[field]=old
        old=self.c['contract']['model'];self.c['contract']['model']='openai/gpt-oss-20b'
        with self.assertRaises(ValueError):self.call('execute')
        self.c['contract']['model']=old;self.key.assert_not_called();self.assertEqual(self.snapshot(),self.before)

    def test_explicit_recover_and_ack_have_no_key_or_inference(self):
        result=self.call('execute');self.key.reset_mock();self.exchange.reset_mock()
        recovered=self.call('recover');self.assertEqual(recovered,result)
        self.proof['response_sha256']='f'*64
        with self.assertRaises(ValueError):self.call('ack')
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_restricted_receipt_recovery_after_expired_consumed_inference_grant(self):
        retained=self.call('execute')
        prior=copy.deepcopy(self.proof);prior.update(launch_authorization_consumed=True,expires_at=0,account_evidence_at=0)
        self.proof=prior
        with self.assertRaises(ValueError):self.call('execute')
        self.proof=op.receipt_access_proof(prior,self.c)
        self.f.f.now+=86400;self.key.reset_mock();self.exchange.reset_mock()
        self.assertEqual(self.call('recover'),retained)
        for action in ('status','execute'):
            with self.assertRaises(ValueError):self.call(action)
        self.proof=self.confirmed_operator_proof(retained);self.call('ack');self.call('ack')
        self.key.assert_not_called();self.exchange.assert_not_called()
        self.assertEqual(self.snapshot()['calls'][:-1],self.before['calls'])

    def test_recovery_proof_denies_changed_slot_baseline_digest_or_missing_receipt(self):
        prior=copy.deepcopy(self.proof);self.proof=op.receipt_access_proof(prior,self.c)
        with self.assertRaises(ValueError):self.call('recover')
        self.proof=prior;retained=self.call('execute');self.proof=op.receipt_access_proof(prior,self.c)
        for field,value in (('authority_before_sha256','f'*64),('scope_sha256','f'*64),('body_sha256','f'*64),
                            ('turn',2),('maximum_new_calls',1),('response_sha256','f'*64),('owner_receipt_access_approved',False)):
            old=self.proof[field];self.proof[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.call('recover')
            self.proof[field]=old
        self.assertEqual(self.key.call_count,1);self.assertEqual(self.exchange.call_count,1)

    def test_explicit_recovery_operator_saves_privately_before_ack_and_has_no_execute_route(self):
        retained=self.call('execute');prior=copy.deepcopy(self.proof)
        self.key.reset_mock();self.exchange.reset_mock();self.f.f.now+=86400
        proof=op.receipt_access_proof(prior,self.c)
        with tempfile.TemporaryDirectory() as tmp:
            grant=Path(tmp)/'recovery.json';grant.write_text(json.dumps(proof));out=Path(tmp)/'receipt.json';events=[]
            def dispatch(command,raw):
                b=json.loads(raw);events.append(b['action']);self.proof=b['proof']
                if b['action']=='ack':
                    self.assertEqual(out.stat().st_mode & 0o777,0o600)
                    self.assertEqual(json.loads(out.read_text())['authority_result'],retained)
                return self.call(b['action'])
            env={'GITHUB_ACTIONS':'false','FG_QUALITY_RECEIPT_AUTHORIZED':'1','GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}
            with patch.dict(os.environ,env),patch('operations_quality_object_v3.time.time',return_value=self.f.f.now):
                result=op.recover(grant,output=out,dispatch=dispatch,clock=lambda:self.f.f.now)
            self.assertFalse(result['acknowledged']);self.assertFalse(result['operator_delivery_confirmed']);self.assertEqual(events,['recover'])
            self.key.assert_not_called();self.exchange.assert_not_called()

    def test_generated_native_recovery_after_expiry_opens_no_credential_and_uses_no_network(self):
        retained=self.call('execute');self.proof=op.receipt_access_proof(self.proof,self.c)
        self.f.f.now+=86400
        recovered=self.native('recover');self.assertEqual(recovered,retained)
        self.proof=self.confirmed_operator_proof(retained)
        self.assertEqual(self.native('ack')['status'],'v3-response-acknowledged')

    def test_full_no_secret_preflight_matches_tested_sources_and_exact_owner_run(self):
        import base64
        import quality_object_v3_preflight as gate
        from test_quality_object_v3_preflight import ExecutionGatesTests
        proof={**self.proof,'parent_commit':'c'*40,'ci_run_id':42,
               'source_sha256':{name:sha256(Path(name).read_bytes()).hexdigest() for name in op.source_files()}}
        after='d'*40;names=('test','isolated-code-repair','real-wordpress','functional-browser-repair',
            'real-infrastructure','isolated-host-operations','container-persistence','large-package-stream')
        api={'commits/'+after:{'sha':after,'parents':[{'sha':'c'*40}]},
             'compare/'+'c'*40+'...'+after:{'status':'ahead','total_commits':1,'files':[{'filename':gate.GRANT,'status':'modified'}]},
             'environments/'+gate.ENVIRONMENT:ExecutionGatesTests().environment(),
             'environments/'+gate.ENVIRONMENT+'/deployment-branch-policies?per_page=100':ExecutionGatesTests().branches(),
             'actions/runs/42':{'head_sha':'a'*40,'head_branch':'filip-guard-development','name':'Filip Guard Tests',
                 'run_attempt':1,'event':'push','status':'completed','conclusion':'success'},
             'actions/runs/42/jobs?per_page=100':{'jobs':[{'name':n,'status':'completed','conclusion':'success'} for n in names]},
             'actions/runs/43':{'head_sha':after,'head_branch':'filip-guard-development','event':'push','run_attempt':1,
                 'path':'.github/workflows/quality-009-v3.yml'},
             'actions/runs/43/approvals':[{'state':'approved','user':{'id':gate.OWNER_ID,'login':gate.OWNER},
                 'environments':[{'name':gate.ENVIRONMENT}]}]}
        for name in op.source_files():api['contents/'+name+'?ref='+'a'*40]={'content':base64.b64encode(Path(name).read_bytes()).decode()}
        with tempfile.TemporaryDirectory() as tmp:
            grant=Path(tmp)/'grant';grant.write_text(json.dumps(proof));event=Path(tmp)/'event'
            event.write_text(json.dumps({'before':'c'*40,'head_commit':{'message':gate.MESSAGES['execute']}}))
            env={'GITHUB_SHA':after,'GITHUB_RUN_ID':'43','GITHUB_EVENT_PATH':str(event)}
            with patch.dict(os.environ,env),patch('quality_object_v3_preflight.time.time',return_value=self.f.f.now):
                self.assertEqual(gate.verify(api.__getitem__,require_approval=True,grant_path=grant),'execute')
                for path,value in (('actions/runs/43/approvals',[]),
                        ('contents/operations_oracle_ssh_probe.py?ref='+'a'*40,{'content':base64.b64encode(b'changed source').decode()}),
                        ('actions/runs/43',{**api['actions/runs/43'],'head_sha':'f'*40})):
                    old=api[path];api[path]=value
                    with self.assertRaises(ValueError):gate.verify(api.__getitem__,require_approval=True,grant_path=grant)
                    api[path]=old

    def test_prior_baseline_digest_is_public_before_dispatch_but_full_receipt_stays_private(self):
        from contextlib import redirect_stdout
        log=io.StringIO();events=[]
        with tempfile.TemporaryDirectory() as tmp:
            grant=Path(tmp)/'grant';grant.write_text(json.dumps(self.proof));out=Path(tmp)/'receipt'
            def dispatch(command,raw):
                b=json.loads(raw);events.append(b['action']);self.proof=b['proof']
                if b['action']=='execute':
                    public=json.loads(log.getvalue())
                    self.assertEqual(public['authority_before_sha256'],self.proof['authority_before_sha256'])
                    self.assertNotIn('authority_result',public);self.assertNotIn('receipt',public)
                return self.call(b['action'])
            env={'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1','GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}
            with patch.dict(os.environ,env),patch('operations_quality_object_v3.time.time',return_value=self.f.f.now),redirect_stdout(log):
                op.run(grant,output=out,dispatch=dispatch,clock=lambda:self.f.f.now)
            public=json.loads(log.getvalue());private=json.loads(out.read_text())
            self.assertEqual(set(public),{'status','automatic_retry','automatic_fallback','next_case_authorized','writes_authorized',
                'confirmed_new_attempts','exam_attempts_consumed','authority_before_sha256'})
            self.assertNotIn(private['authority_result']['receipt']['origin']['exchange_nonce'],log.getvalue())
            self.assertEqual(events,['status','execute'])

    def test_operator_retains_before_ack_and_stops_on_lost_delivery(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            grant=Path(tmp)/'grant.json';grant.write_text(json.dumps(self.proof));out=Path(tmp)/'result.json';events=[]
            def dispatch(command,raw):
                b=json.loads(raw);action=b['action'];events.append(action);self.proof=b['proof']
                if action=='ack':
                    self.assertTrue(out.exists());saved=json.loads(out.read_text())
                    self.assertEqual(saved['authority_result']['status'],'v3-receipt-retained')
                return self.call(action)
            env={'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1','GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}
            with patch.dict(os.environ,env),patch('operations_quality_object_v3.time.time',return_value=self.f.f.now):
                result=op.run(grant,output=out,dispatch=dispatch,clock=lambda:self.f.f.now)
                self.assertEqual(result['exam_attempts_consumed'],4);self.assertEqual(events,['status','execute'])
                self.assertEqual(result['status'],'v3-awaiting-private-operator-delivery');self.assertEqual(result['candidate_status'],'abstain');self.assertFalse(result['acknowledged'])
                with self.assertRaises(ValueError):op.run(grant,output=out,dispatch=dispatch,clock=lambda:self.f.f.now)
                self.assertEqual(events,['status','execute'])

    def test_concurrent_controllers_cannot_reserve_or_exchange_twice(self):
        from concurrent.futures import ThreadPoolExecutor
        def attempt(_):
            try:return self.call('execute')['status']
            except ValueError:return 'held'
        with ThreadPoolExecutor(max_workers=2) as pool:out=list(pool.map(attempt,range(2)))
        self.assertEqual(out.count('v3-receipt-retained'),1);self.exchange.assert_called_once();self.key.assert_called_once()
        self.assertEqual(len(self.snapshot()['calls']),15)

    def test_pacing_unknown_balance_and_expired_scope_hold_before_credential(self):
        last=max(r[4] for r in self.before['calls']);self.f.f.now=last+60
        self.proof.update(account_evidence_at=self.f.f.now,expires_at=self.f.f.now+240)
        with self.assertRaises(ValueError):self.call('execute')
        self.f.f.now+=2;self.proof['quota_admission_policy']='owner-approved-unknown-balance-v1'
        self.proof.update(remaining_quotas_confirmed=False,unknown_balance_owner_approved=False,
            requests_remaining=None,tokens_remaining_minute=None,tokens_remaining_day=None)
        with self.assertRaises(ValueError):self.call('execute')
        self.key.assert_not_called();self.assertEqual(self.snapshot(),self.before)

    def test_failure_after_key_and_observed_usage_never_refunds_the_reservation(self):
        self.key.side_effect=OSError('synthetic key failure')
        result=self.call('execute');self.assertEqual(result['confirmed_new_attempts'],1);self.assertIsNone(result['observed_usage'])
        self.exchange.assert_not_called();self.assertEqual(self.snapshot()['calls'][-1][5],'failed')

    def test_invalid_response_records_coherent_observed_usage_but_no_candidate(self):
        d=json.loads(self.reply());d['choices'][0]['finish_reason']='length';self.exchange.side_effect=None;self.exchange.return_value=json.dumps(d).encode()
        result=self.call('execute');self.assertEqual(result['observed_usage']['total_tokens'],1200)
        self.assertEqual(self.snapshot()['calls'][-1][6:8],(1100,100))
        self.assertEqual(result['reserved_tokens'],7096);self.assertEqual(result['exam_attempts_consumed'],4)

    def test_controller_rejects_bad_origin_counters_usage_and_candidate_even_if_tagged(self):
        result=self.call('execute');baseline=self.proof['authority_before_sha256']
        for field,value in (('confirmed_new_attempts',True),('exam_attempts_consumed',True),('next_case_authorized',True)):
            bad=copy.deepcopy(result);bad[field]=value
            with self.assertRaises(ValueError):op.validate_returned_receipt(self.c,bad,baseline)
        bad=copy.deepcopy(result);bad['receipt']['origin']['profile']='documented-v2'
        with self.assertRaises(ValueError):op.validate_returned_receipt(self.c,bad,baseline)
        bad=copy.deepcopy(result);bad['receipt']['candidate']['approval']=True
        with self.assertRaises(ValueError):op.validate_returned_receipt(self.c,bad,baseline)

    def test_operator_lost_execute_or_ack_never_retries_recovers_or_refunds(self):
        import os
        for fail in ('execute',):
            with tempfile.TemporaryDirectory() as tmp:
                grant=Path(tmp)/'grant';grant.write_text(json.dumps(self.proof));out=Path(tmp)/'result';events=[]
                receipt=None
                def dispatch(command,raw):
                    nonlocal receipt
                    b=json.loads(raw);action=b['action'];events.append(action);self.proof=b['proof']
                    if action==fail:raise TimeoutError('synthetic lost SSH delivery')
                    if action=='execute':
                        receipt=self.call(action);return receipt
                    return self.call(action)
                env={'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1','GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}
                with patch.dict(os.environ,env),patch('operations_quality_object_v3.time.time',return_value=self.f.f.now):
                    with self.assertRaises(ValueError):op.run(grant,output=out,dispatch=dispatch,clock=lambda:self.f.f.now)
                saved=json.loads(out.read_text());self.assertNotIn('recover',events);self.assertEqual(events.count('execute'),1)
                self.assertEqual(saved['status'],'v3-stopped-no-retry')
                self.assertEqual(saved['confirmed_new_attempts'],None if fail=='execute' else 1)

    def native(self,action):
        import shlex,subprocess,sys
        with patch('operations_quality_object_v3.time.time',return_value=self.f.f.now):
            command,payload=op.prepare_dispatch(self.parts,action,self.proof)
        prefix=shlex.split(command)[-1].rsplit('try:main()',1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            key=Path(tmp)/'synthetic-key';key.write_text('gsk_'+'synthetic'*6);key.chmod(0o600)
            raw=self.reply();wire=b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: '+str(len(raw)).encode()+b'\r\n\r\n'+raw
            # Actual generated native main and in-memory modules, isolated child.
            program = """import os,sys,types,socket,time
from unittest.mock import Mock
ns={}
exec(compile(PREFIX,'<actual-v3-native>','exec'),ns)
ns['JOURNAL']=JOURNAL_PATH
os.geteuid=lambda:0
os.setgroups=lambda _:None
os.setgid=lambda _:None
os.setuid=lambda _:None
ns['pwd'].getpwnam=lambda _:types.SimpleNamespace(pw_uid=os.getuid(),pw_gid=os.getgid())
ns['signal'].alarm=lambda _:None
ns['resource'].setrlimit=lambda *a:None
time.time=lambda:NOW
def denied(*a,**k):raise AssertionError('Real network forbidden')
socket.socket=denied
oldopen=os.open;oldstat=os.lstat
def private_open(path,*a,**k):
    if path=='/etc/filip-guard/secrets/groq-api-key':
        if ACTION!='execute':raise AssertionError('Receipt path cannot access API key')
        return oldopen(KEY,*a,**k)
    return oldopen(path,*a,**k)
def private_stat(path,*a,**k):
    if str(path) in ('/etc/filip-guard','/etc/filip-guard/secrets'):
        values=list(oldstat(os.path.dirname(KEY)));values[4]=0;return os.stat_result(values)
    return oldstat(path,*a,**k)
os.open=private_open;os.lstat=private_stat
loader=ns['load_comparison_bundle']
def wrapped(*a,**k):
    runtime=loader(*a,**k)
    conn=Mock();conn.recv.side_effect=[WIRE,b'']
    sys.modules['wordpress_secure_https'].create_verified_connection=lambda *a,**k:conn
    return runtime
ns['load_comparison_bundle']=wrapped
ns['main']()
"""
            program='ACTION='+repr(action)+'\nPREFIX='+repr(prefix)+'\nJOURNAL_PATH='+repr(str(self.path))+'\nKEY='+repr(str(key))+'\nNOW='+repr(self.f.f.now)+'\nWIRE='+repr(wire)+'\n'+program
            done=subprocess.run([sys.executable,'-c',program],input=payload,capture_output=True,timeout=20)
            self.assertEqual(done.returncode,0,done.stderr.decode()[-1500:])
            return json.loads(done.stdout)

    def test_actual_generated_native_status_uses_no_credential_or_transport(self):
        result=self.native('status');self.assertEqual(result['authority_calls'],14)
        self.assertEqual(self.snapshot(),self.before)

    def test_actual_generated_native_executes_pinned_object_wire_and_stores_bound_receipt(self):
        result=self.native('execute');self.assertEqual(result['status'],'v3-receipt-retained')
        self.assertEqual(result['receipt']['origin']['body_sha256'],self.c['contract']['body_sha256'])
        self.assertEqual(len(self.snapshot()['calls']),15);self.assertEqual(self.snapshot()['calls'][:-1],self.before['calls'])

    def test_explicit_unknown_balance_preserves_same_reserve_and_ceiling(self):
        self.proof.update(quota_admission_policy='owner-approved-unknown-balance-v1',
            remaining_quotas_confirmed=False,unknown_balance_owner_approved=True,requests_remaining=None,
            tokens_remaining_minute=None,tokens_remaining_day=None,configured_requests_per_minute=30,
            configured_requests_per_day=1000,configured_tokens_per_minute=8000,configured_tokens_per_day=200000)
        result=self.call('execute');self.assertEqual(result['exam_attempts_consumed'],4)
        self.exchange.assert_called_once();self.assertEqual(len(self.snapshot()['calls']),15)

    def test_wrong_or_negative_dot_review_refused_before_any_ssh(self):
        r=json.loads(self.review_path.read_text())
        for field,value in (('reviewed_scope_sha256','f'*64),('reviewed_code_bundle_sha256','f'*64),
                            ('approved_for_single_diagnostic',False),('blocking_findings',['NO-GO'])):
            bad={**r,field:value}
            with self.assertRaises(ValueError):op.validate_review_artifact(self.c,self.proof,bad)

    def test_interruption_after_reservation_holds_slot_without_refund_or_new_exchange(self):
        self.key.side_effect=KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):self.call('execute')
        self.assertEqual(self.snapshot()['calls'][-1][5],'reserved');self.exchange.assert_not_called()
        with self.assertRaises(ValueError):self.call('execute')
        self.assertEqual(len(self.snapshot()['calls']),15)

    def test_durable_receipt_survives_postcommit_verification_or_delivery_failure(self):
        with patch('quality_object_v3_runtime.verify_bound_receipt',side_effect=OSError('synthetic read interruption')):
            stopped=self.call('execute')
        self.assertEqual(stopped['confirmed_new_attempts'],1);self.assertFalse(stopped['diagnostic_persisted'])
        self.assertEqual(self.snapshot()['calls'][-1][5],'received')
        restored=self.call('recover');self.assertEqual(restored['status'],'v3-receipt-retained')
        self.exchange.assert_called_once()

    def test_proposed_candidate_is_only_a_private_dot_handoff_not_write_or_next_case_authority(self):
        import os
        from quality_object_v3_runtime import packet_for
        request,_=packet_for(self.c);source=request.sources[0]
        data=json.loads(self.reply());data['choices'][0]['message']['content']=json.dumps({
            'status':'proposed_patch','hypotheses':[{'summary':'Protocol-only synthetic proposal','evidence_ids':[request.observations[0].evidence_id]}],
            'requested_probes':[],'patches':[{'path':source.path,'original_sha256':source.sha256,'replacement':source.content+'\\n# synthetic protocol only\\n'}]})
        self.exchange.side_effect=None;self.exchange.return_value=json.dumps(data).encode()
        with tempfile.TemporaryDirectory() as tmp:
            grant=Path(tmp)/'grant';grant.write_text(json.dumps(self.proof));out=Path(tmp)/'result'
            def dispatch(command,raw):
                b=json.loads(raw);self.proof=b['proof'];return self.call(b['action'])
            env={'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1','GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}
            with patch.dict(os.environ,env),patch('operations_quality_object_v3.time.time',return_value=self.f.f.now):
                result=op.run(grant,output=out,dispatch=dispatch,clock=lambda:self.f.f.now)
            self.assertEqual(result['status'],'v3-awaiting-private-operator-delivery');self.assertFalse(result['acknowledged'])
            self.assertFalse(result['writes_authorized']);self.assertFalse(result['next_case_authorized'])
            self.exchange.assert_called_once()

    def test_generated_native_gate_blocks_disabled_grant_before_descriptor(self):
        import shlex,types
        with patch('operations_quality_object_v3.time.time',return_value=self.f.f.now):
            command,raw=op.prepare_dispatch(self.parts,'execute',self.proof)
        source=shlex.split(command)[-1].rsplit('try:main()',1)[0];ns={};exec(compile(source,'<native-v3>','exec'),ns)
        b=json.loads(raw);b['proof']['owner_inference_approved']=False
        with patch('os.geteuid',return_value=0),patch('signal.alarm'),patch('resource.setrlimit'),patch('os.umask'),\
                patch('sys.stdin',types.SimpleNamespace(buffer=io.BytesIO(json.dumps(b).encode()))),\
                patch('os.open',side_effect=AssertionError('No credential access')) as opened,\
                patch('time.time',return_value=self.f.f.now):
            with self.assertRaisesRegex(ValueError,'Explicit separately reviewed'):ns['main']()
            opened.assert_not_called()

def qerror():
    from advisor_diagnostics import AdvisorFailure
    return AdvisorFailure('http_error','http',http_status=400,provider_code='json_validate_failed',provider_type='invalid_request_error')


class DisabledGrantAndTransportTests(unittest.TestCase):
    def test_installed_off_grant_blocks_before_ssh_even_with_old_environment_flags(self):
        import os
        dispatch=Mock()
        env={'FG_QUALITY_EXAM_AUTHORIZED':'1','FG_OCI_COMPARISON_AUTHORIZED':'1',
            'GITHUB_REPOSITORY':'Ciobanu87/filip-guard','GITHUB_REF':'refs/heads/filip-guard-development'}
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,env):
            out=Path(tmp)/'result'
            with self.assertRaises(ValueError):op.run(output=out,dispatch=dispatch)
            self.assertFalse(out.exists());dispatch.assert_not_called()

    def test_fixed_transport_retains_exact_bytes_and_never_retries_http400(self):
        from quality_object_v3_transport import exchange
        from quality_object_v3_runtime import packet_for
        from advisor_diagnostics import AdvisorFailure
        request,packet=packet_for(op.components()['context'])
        raw=b'{ "model": "openai/gpt-oss-120b" }'
        def wire(status,body):
            return b'HTTP/1.1 '+status+b'\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body
        for status,body in ((b'200 OK',raw),(b'400 Bad Request',b'{"error":{"code":"json_validate_failed","type":"invalid_request_error","failed_generation":""}}')):
            conn=Mock();conn.recv.side_effect=[wire(status,body),b'']
            with patch('quality_object_v3_transport.create_verified_connection',return_value=conn) as connect:
                if status.startswith(b'200'):self.assertEqual(exchange(packet.body,'gsk_'+'synthetic'*6,10),raw)
                else:
                    with self.assertRaises(AdvisorFailure) as caught:exchange(packet.body,'gsk_'+'synthetic'*6,10)
                    self.assertEqual(caught.exception.diagnostic['provider_code'],'json_validate_failed')
                connect.assert_called_once();conn.sendall.assert_called_once();conn.close.assert_called_once()

    def test_transport_refuses_20b_or_strict_substitution_before_tls(self):
        from quality_object_v3_transport import exchange
        from quality_object_v3_runtime import packet_for
        _,p=packet_for(op.components()['context'])
        for key,value in (('model','openai/gpt-oss-20b'),('response_format',{'type':'json_schema'}),('stream',True)):
            d=json.loads(p.body);d[key]=value
            with patch('quality_object_v3_transport.create_verified_connection') as connect:
                with self.assertRaises(ValueError):exchange(json.dumps(d).encode(),'gsk_'+'synthetic'*6,10)
                connect.assert_not_called()

if __name__=='__main__':unittest.main()
