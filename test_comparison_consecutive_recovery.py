"""Consecutive synthetic evaluations across variable wire latency and lost replies."""
import json
from pathlib import Path
import unittest
import comparison_controlled_batches as controlled
import test_schema_v2_resume as setup

class ConsecutiveRecovery(unittest.TestCase):
    def setUp(self):
        fixture=setup.SchemaV2Resume();fixture.setUp();self.addCleanup(fixture.doCleanups)
        self.f=fixture.fixture;f=self.f
        controlled.authorize_v2(f.ledger,owner_approved=True);f.now+=61
        self.admitted=controlled.claim(f.ledger,'b'*64,now=f.now)
        f.case=self.admitted['case_id'];f.nonce='b'*64
        f.proof.update(batch_nonce=f.nonce,comparison_protocol='schema-v2',expires_at=f.now+120)
        f.exchange.reset_mock();f.key.reset_mock();f.exchange.side_effect=lambda *args:f.response()
        self.saved=[]
        self.ctl=f.controller(lambda report,ledger:self.saved.append(report['response_sha256']) or report['response_sha256'])
        self.ctl.pause=lambda seconds:setattr(f,'now',f.now+seconds)
        self.original_remote=self.ctl.remote
        self.sends=0
        self.loss=None
        self.ctl.remote=self.wire

    def wire(self,data):
        f=self.f
        if data['action']=='execute':
            latency=(4,1,7,0,9,1)[self.sends%6];self.sends+=1
            f.now+=latency
            if self.loss=='before-send':
                self.loss=None;raise ConnectionError('Synthetic pre-delivery loss')
            result=self.original_remote(data)
            if self.loss=='response':
                self.loss=None;raise ConnectionError('Synthetic response loss')
            return result
        f.now+=1
        result=self.original_remote(data)
        if data['action']=='ack' and self.loss=='ack':
            self.loss=None;raise ConnectionError('Synthetic ACK loss')
        return result

    def packet(self,model):
        f=self.f;f.model=model;f.proof.update(model=model,expires_at=f.now+120)
        fixture=next(e['fixture'] for e in f.corpus.load()[0]['cases'] if e['id']==f.case)
        return self.ctl.inspector.reviewed_packet(f.corpus.request_for_fixture(fixture),model)

    def finish(self,model):
        f=self.f
        result=dict(model=model,case_id=f.case,independent_checkpoint_confirmed=True,
            evidence_sha256='e'*64,outcome='abstained')
        controlled.finish_model(f.ledger,f.case,f.nonce,model,result)
        controlled.finish_model(self.ctl.ledger,f.case,f.nonce,model,result)

    def test_six_consecutive_evaluations_across_three_pairs_with_variable_latency(self):
        f=self.f;admitted=self.admitted
        for index in range(3):
            if index:
                nonce=str(index+2)*64
                admitted=controlled.claim(f.ledger,nonce,now=f.now)
                f.case=admitted['case_id'];f.nonce=nonce;f.proof['batch_nonce']=nonce
                with self.ctl.ledger._connection() as db:
                    db.execute('INSERT INTO controlled_pairs VALUES (?,?,?,?,?)',(f.case,nonce,'running',f.now,'{}'))
            for model in admitted['models']:
                packet=self.packet(model)
                self.ctl.execute(packet,model=model,case=f.case,turn=1)
                self.finish(model)
        self.assertEqual(f.exchange.call_count,6)
        self.assertEqual(f.ledger.summary()['reserved_calls'],12)
        self.assertEqual(self.ctl.ledger.summary()['reserved_calls'],12)
        self.assertEqual(len(self.saved),6)
        with f.ledger._connection() as db:
            starts=sorted(r[0] for r in db.execute("SELECT started FROM calls WHERE case_id NOT IN ('calibration','calibration-requalification','calibration-final-qualification','commerce-booking-1')"))
        self.assertTrue(all(b-a>=61 for a,b in zip(starts,starts[1:])))

    def test_lost_response_and_lost_ack_recover_without_second_provider_call(self):
        f=self.f
        for loss,model in zip(('response','ack'),self.admitted['models']):
            packet=self.packet(model);self.loss=loss
            with self.assertRaises(ConnectionError):self.ctl.execute(packet,model=model,case=f.case,turn=1)
            before=f.exchange.call_count
            with self.assertRaises(ValueError):self.ctl.execute(packet,model=model,case=f.case,turn=1)
            self.ctl.recover(packet,model=model,case=f.case,turn=1)
            self.assertEqual(f.exchange.call_count,before)
            self.finish(model)
        self.assertEqual(f.exchange.call_count,2)
        self.assertEqual(f.ledger.summary()['reserved_calls'],8)

    def test_unsubmitted_intent_never_retries_or_rewrites_original_row(self):
        f=self.f;model=self.admitted['models'][0];packet=self.packet(model);self.loss='before-send'
        with self.assertRaises(ConnectionError):self.ctl.execute(packet,model=model,case=f.case,turn=1)
        with self.ctl.ledger._connection() as db:before=db.execute('SELECT * FROM calls').fetchall()
        self.assertEqual(f.ledger.summary()['reserved_calls'],6)
        self.assertEqual(self.ctl.ledger.summary()['reserved_calls'],7)
        with self.assertRaises(ValueError):self.ctl.execute(packet,model=model,case=f.case,turn=1)
        with self.assertRaises(ValueError):self.ctl.recover(packet,model=model,case=f.case,turn=1)
        with self.ctl.ledger._connection() as db:self.assertEqual(db.execute('SELECT * FROM calls').fetchall(),before)
        f.exchange.assert_not_called()
        # A separate mirror is a new object; never clear or reset the held ledger.
        fresh=f.budget.ComparisonLedger(Path(f.temp.name)/'separate-mirror.sqlite',manifest_sha256=f.ledger.manifest,initialize=True)
        controlled.import_snapshot(fresh,json.loads(json.dumps(controlled.snapshot(f.ledger))))
        self.assertEqual(fresh.summary()['reserved_calls'],6)
        self.assertEqual(self.ctl.ledger.summary()['reserved_calls'],7)

    def test_confirmed_absent_eighth_slot_resumes_only_second_model_from_new_mirror(self):
        import copy
        f=self.f;first,second=self.admitted['models']
        packet=self.packet(first);self.ctl.execute(packet,model=first,case=f.case,turn=1);self.finish(first)
        packet=self.packet(second);self.loss='before-send'
        with self.assertRaises(ConnectionError):self.ctl.execute(packet,model=second,case=f.case,turn=1)
        self.assertEqual(f.ledger.summary()['reserved_calls'],7)
        self.assertEqual(self.ctl.ledger.summary()['reserved_calls'],8)
        with self.ctl.ledger._connection() as db:old=db.execute('SELECT * FROM calls').fetchall()
        f.proof.update(owner_controller_recovery_approved=True,intent_resolution_sha256='d'*64,expires_at=f.now+120)
        args=dict(case_id=f.case,model=second,turn=1,nonce=f.nonce,packet_sha256=packet['request_sha256'],
            evidence_sha256='d'*64,peer_evidence_sha256='e'*64)
        request=dict(protocol='filip-guard-comparison-dispatch-v1',action='controlled-resume-unsubmitted',
            expected_reserved_calls=7,manifest=f.manifest,initial_envelopes=f.envelopes,**args)
        resumed=self.original_remote(request)
        self.assertEqual(resumed['models'],[second]);self.assertEqual(resumed['inference_calls_this_operation'],0)
        self.assertEqual(self.original_remote(request),resumed)
        self.assertEqual(f.exchange.call_count,1)
        snapshot=json.loads(json.dumps(controlled.snapshot(f.ledger)))
        fresh=f.budget.ComparisonLedger(Path(f.temp.name)/'verified-resumption.sqlite',manifest_sha256=f.ledger.manifest,initialize=True)
        controlled.import_snapshot(fresh,snapshot)
        resumed_controller=f.budget.ComparisonController(fresh,manifest=f.manifest,initial_envelopes=f.envelopes,
            counter=f.counter,remote=self.wire,authorize=lambda model:copy.deepcopy(f.proof),clock=lambda:f.now,
            pause=lambda seconds:setattr(f,'now',f.now+seconds),monotonic=lambda:f.now)
        resumed_controller.execute(packet,model=second,case=f.case,turn=1)
        self.assertEqual(f.exchange.call_count,2)
        self.assertEqual(f.ledger.summary()['reserved_calls'],8)
        self.assertEqual(fresh.summary()['reserved_calls'],8)
        with self.ctl.ledger._connection() as db:self.assertEqual(db.execute('SELECT * FROM calls').fetchall(),old)
        with self.assertRaises(ValueError):self.original_remote(request)

    def test_safe_authority_error_survives_investigation_loop_boundary(self):
        from operations_controlled_comparison import run_case
        from operations_oracle_ssh_probe import ComparisonDispatchHeld
        from unittest.mock import patch
        f=self.f;model=self.admitted['models'][0];self.packet(model)
        fixture=next(e['fixture'] for e in f.corpus.load()[0]['cases'] if e['id']==f.case)
        hidden=f.corpus.load()[1]['cases'][f.case]
        error=ComparisonDispatchHeld('authority_pacing_hold','not_reserved')
        def held(data):raise error
        self.ctl.remote=held
        baseline={'available':True,'passed':False,'tests':1,'failed_checks':['public_1']}
        with patch('maintenance_benchmark.evaluate_calls',return_value=baseline):
            with self.assertRaises(ComparisonDispatchHeld) as caught:
                run_case(self.ctl,f.corpus,fixture,hidden,model,f.case,3,object())
        self.assertIs(caught.exception,error)
        self.assertEqual(f.ledger.summary()['reserved_calls'],6)
        f.exchange.assert_not_called()

    def test_live_monotonic_guard_rechecks_revocation_before_intent(self):
        f=self.f;model=self.admitted['models'][0];packet=self.packet(model)
        self.ctl.monotonic=lambda:f.now
        self.ctl.next_dispatch_not_before=f.now+61
        def revoke(seconds):
            f.now+=seconds;f.proof['controlled_batches_approved']=False
        self.ctl.pause=revoke
        with self.assertRaises(ValueError):self.ctl.execute(packet,model=model,case=f.case,turn=1)
        self.assertEqual(self.ctl.ledger.summary()['reserved_calls'],6)
        f.exchange.assert_not_called()

    def test_monotonic_wait_survives_forward_wall_clock_jump(self):
        f=self.f;model=self.admitted['models'][0];packet=self.packet(model)
        elapsed=[0.0];pauses=[]
        self.ctl.monotonic=lambda:elapsed[0]
        self.ctl.next_dispatch_not_before=61
        def pause(seconds):
            if not pauses:f.now+=100
            pauses.append(seconds);elapsed[0]+=seconds;f.now+=seconds
            f.proof['expires_at']=f.now+120
        self.ctl.pause=pause
        self.ctl.execute(packet,model=model,case=f.case,turn=1)
        self.assertGreaterEqual(sum(pauses),61)
        self.assertEqual(f.exchange.call_count,1)


class TransportEvidence(unittest.TestCase):
    def test_only_exact_safe_hold_codes_survive_ssh_error_boundary(self):
        from operations_oracle_ssh_probe import comparison_hold_report
        raw={'status':'comparison-held','automatic_retry_allowed':False,'key_exported':False,
            'failure_code':'authority_pacing_hold','dispatch_state':'not_reserved'}
        held=comparison_hold_report(json.dumps(raw).encode())
        self.assertEqual(held.failure_code,'authority_pacing_hold')
        self.assertEqual(held.dispatch_state,'not_reserved')
        for value in ({**raw,'failure_code':'secret-string'}, {**raw,'stderr':'secret-string'},
                      {**raw,'failure_code':'authority_unknown_hold'}, {**raw,'automatic_retry_allowed':True}):
            self.assertIsNone(comparison_hold_report(json.dumps(value)))

    def test_eighth_intent_reconciliation_never_drops_intent_or_allows_retry(self):
        from operations_controlled_comparison import reconcile_eighth_intent
        import copy
        progress={'control':{'status':'incident','attempts_consumed':7,'github_run_id':'46596449627','last_started_sequence':1},
            'data':{'attempts_consumed':7,'attempts_consumed_upper_bound':8,
            'cases':[dict(model='openai/gpt-oss-20b',case_id='web-code-1',independent_repair_verified=True)],
            'historical_v1_cases':[dict(model='openai/gpt-oss-120b')]}}
        authority=dict(status='existing-journal-read-only',attempts=7,reserved_eighth_state='absent',
            diagnostic_present=False,real_ai_calls=0,key_reads=0)
        before=copy.deepcopy(progress)
        arguments=dict(packet_sha256='e'*64,failed_job_completed_at='2026-12-01T07:14:11Z',inspection_started_at='2026-12-01T07:16:41Z')
        result=reconcile_eighth_intent(progress,authority,**arguments)
        self.assertFalse(result['automatic_retry_authorized']);self.assertEqual(progress,before)
        for altered in ({**authority,'attempts':8},{**authority,'reserved_eighth_state':'received'},
                        {**authority,'reserved_eighth_state':'reserved'}):
            with self.assertRaises(ValueError):reconcile_eighth_intent(progress,altered,**arguments)
        with self.assertRaises(ValueError):reconcile_eighth_intent(progress,authority,**{**arguments,'inspection_started_at':'2026-12-01T07:14:12Z'})

class IntentCommitTests(unittest.TestCase):
    def test_independent_intent_failure_prevents_authority_dispatch(self):
        fixture=ConsecutiveRecovery();fixture.setUp();self.addCleanup(fixture.doCleanups)
        f=fixture.f;model=fixture.admitted['models'][0];packet=fixture.packet(model)
        observed=[]
        def fail(intent,ledger):
            observed.append(intent)
            self.assertEqual(f.ledger.summary()['reserved_calls'],6)
            self.assertEqual(ledger.summary()['reserved_calls'],7)
            raise OSError('Synthetic independent checkpoint unavailable')
        fixture.ctl.persist_intent=fail
        with self.assertRaises(OSError):fixture.ctl.execute(packet,model=model,case=f.case,turn=1)
        self.assertEqual(len(observed),1)
        self.assertEqual(observed[0]['packet_sha256'],packet['request_sha256'])
        self.assertEqual(observed[0]['authority_anchor_calls'],6)
        self.assertEqual(fixture.sends,0);f.exchange.assert_not_called()

    def test_independent_intent_records_bound_not_actual_usage(self):
        from operations_controlled_comparison import GitHubCheckpoint
        class Memory(GitHubCheckpoint):
            def request(self,method,body=None):return {'content':{'sha':'a'*40},'commit':{'sha':'b'*40}}
        class Ledger:
            def summary(self):return {'reserved_calls':8}
        store=Memory('synthetic-ephemeral-token');store.data={'attempts_consumed':7,'receipts':[],'cases':[]}
        intent=dict(model='openai/gpt-oss-120b',case_id='web-code-1',turn=1,packet_sha256='e'*64,
            investigation_sha256='f'*64,authority_anchor_calls=7,local_intent_ordinal=8)
        self.assertEqual(store.retain_intent(intent,Ledger()),'e'*64)
        self.assertEqual(store.data['attempts_consumed'],7)
        self.assertEqual(store.data['attempts_consumed_upper_bound'],8)
        self.assertEqual(store.data['controller_intents'],[intent])
        with self.assertRaises(ValueError):store.retain_intent(intent,Ledger())
