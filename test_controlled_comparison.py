"""Offline bounded pair admission and independent receipt persistence."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import test_final_comparison_qualification as previous
import comparison_controlled_batches as controlled


class ControlledComparisonTests(unittest.TestCase):
    make_broker=previous.FinalQualificationTests.make_broker
    response=previous.FinalQualificationTests.response
    packet=previous.FinalQualificationTests.packet
    authorize=previous.FinalQualificationTests.authorize
    retry=previous.FinalQualificationTests.retry
    authorize_final=previous.FinalQualificationTests.authorize_final
    final_packet=previous.FinalQualificationTests.final_packet

    def setUp(self):
        previous.FinalQualificationTests.setUp(self)
        previous.FinalQualificationTests.test_both_valid_qualifications_leave_four_charged_attempts_and_two_failures(self)
        self.exchange.reset_mock();self.key.reset_mock()
        self.model=self.budget.MODELS[0];self.case='commerce-booking-1';self.nonce='a'*64
        self.alias=patch.dict(sys.modules,{'fg_controlled_batches':controlled});self.alias.start();self.addCleanup(self.alias.stop)
        controlled.authorize(self.ledger,owner_approved=True)
        self.proof={k:True for k in ('free_plan_confirmed','oracle_inference_approved','synthetic_only','tokenizer_verified',
            'oracle_context_verified','controlled_batches_approved','unknown_daily_balance_approved','reservation_accounting_approved')}
        self.proof.update(model=self.model,manifest_sha256=self.ledger.manifest,approval_scope=controlled.SCOPE,
            controlled_policy_sha256=controlled.POLICY_SHA256,remaining_quotas_confirmed=False,
            accounting_policy_sha256=self.budget.RESERVATION_POLICY_SHA256,expires_at=self.now+120,batch_nonce=self.nonce)
        self.broker=self.make_broker()

    def claim(self):return controlled.claim(self.ledger,self.nonce,now=self.now)

    def controller(self,persist):
        from operations_oracle_groq_presence import process_comparison_request
        snapshot=controlled.snapshot(self.ledger)
        client=self.budget.ComparisonLedger(Path(self.temp.name)/'controlled-mirror.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        controlled.import_snapshot(client,json.loads(json.dumps(snapshot)))
        def remote(data):
            return process_comparison_request(self.budget,data,expected_manifest_sha256=self.ledger.manifest,
                expected_envelopes_sha256=controlled.digest(self.envelopes),expected_renderer_sha256=None,
                expected_reservation_policy_sha256=self.budget.RESERVATION_POLICY_SHA256,
                journal_path=self.ledger.path,key_provider=self.key,exchange=self.exchange,
                authorize=lambda model:copy.deepcopy(self.proof),clock=lambda:self.now)
        return self.budget.ComparisonController(client,manifest=self.manifest,initial_envelopes=self.envelopes,
            counter=self.counter,remote=remote,authorize=lambda model:copy.deepcopy(self.proof),
            clock=lambda:self.now,persist_receipt=persist)

    def test_explicit_unknown_balance_scope_and_active_pair_are_required(self):
        with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,3,case=self.case)
        admitted=self.claim()
        self.assertEqual(admitted['maximum_pair_tokens'],42576)
        self.assertEqual(admitted['models'],list(self.budget.MODELS))
        self.broker._admit(self.model,self.now,3,case=self.case)
        for field in ('unknown_daily_balance_approved','controlled_batches_approved','free_plan_confirmed'):
            self.proof[field]=False
            with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,3,case=self.case)
            self.proof[field]=True
        with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,1,case='calibration')
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_internal_rolling_capacity_does_not_assert_external_remaining_quota(self):
        with self.ledger._connection() as db:rows=self.ledger._validate(db)
        fake=rows+[(self.model,'database-1',i,'b'*64,self.now,'complete',3000,4096) for i in range(21)]
        ok,after=controlled.eligibility(self.ledger,fake,self.now,42576)
        self.assertFalse(ok);self.assertGreater(after,self.now)
        ok,_=controlled.eligibility(self.ledger,fake,after,42576)
        self.assertTrue(ok)
        self.assertEqual(self.ledger.summary()['reserved_calls'],4)

    def test_checkpoint_failure_prevents_ack_and_further_inference(self):
        self.claim()
        def failed(report,ledger):raise OSError('Synthetic checkpoint outage')
        controller=self.controller(failed)
        request=self.corpus.request_for_fixture(next(e['fixture'] for e in self.corpus.load()[0]['cases'] if e['id']==self.case))
        packet=controller.inspector.reviewed_packet(request,self.model)
        with self.assertRaises(OSError):controller.execute(packet,model=self.model,case=self.case,turn=1)
        with self.ledger._connection() as db:
            self.assertEqual(db.execute('SELECT state FROM calls WHERE case_id=?',(self.case,)).fetchone(),('received',))
        self.now+=61
        with self.assertRaises(ValueError):controller.execute(packet,model=self.model,case=self.case,turn=1)
        self.exchange.assert_called_once()

    def test_public_commitment_is_confirmed_before_bound_ack_and_omits_quota(self):
        from operations_controlled_comparison import GitHubCheckpoint
        class MemoryCheckpoint(GitHubCheckpoint):
            def request(inner,method,body=None):
                self.assertEqual(body['branch'],'filip-guard-development')
                import base64
                saved=json.loads(base64.b64decode(body['content']))
                self.assertNotIn('quota_metadata',json.dumps(saved))
                return {'content':{'sha':'a'*40},'commit':{'sha':'b'*40}}
        store=MemoryCheckpoint('dummy-repository-token');store.data={'receipts':[],'attempts_consumed':4}
        self.claim()
        events=[]
        def persist(report,ledger):
            with self.ledger._connection() as db:
                self.assertEqual(db.execute('SELECT state FROM calls WHERE case_id=?',(self.case,)).fetchone(),('received',))
            events.append('persisted')
            return store.retain(report,ledger)
        controller=self.controller(persist)
        request=self.corpus.request_for_fixture(next(e['fixture'] for e in self.corpus.load()[0]['cases'] if e['id']==self.case))
        controller.execute(controller.inspector.reviewed_packet(request,self.model),model=self.model,case=self.case,turn=1)
        self.assertEqual(events,['persisted'])
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],2)
        self.assertEqual(store.data['attempts_consumed'],5)

    def test_first_batch_is_fixed_and_duplicate_or_incident_cannot_advance(self):
        first=self.claim();self.assertEqual(first['case_id'],'commerce-booking-1')
        with self.assertRaises(ValueError):controlled.claim(self.ledger,'b'*64,now=self.now)
        controlled.halt(self.ledger,self.nonce)
        with self.assertRaises(ValueError):controlled.claim(self.ledger,'b'*64,now=self.now+86401)
        self.assertEqual(self.ledger.summary()['reserved_calls'],4)

    def test_all_cases_and_equal_89_caps_preserved(self):
        self.assertEqual(len(controlled.order()),30)
        self.assertEqual(sum(self.ledger.case_call_limit(case) for case in controlled.order()),89)
        self.assertEqual(controlled.models_for(self.ledger,controlled.order()[1]),list(reversed(self.budget.MODELS)))

    def test_missing_or_unknown_old_qualification_history_is_not_initialized(self):
        before=self.ledger.summary()
        with self.ledger._connection() as db:db.execute('DELETE FROM controlled_contest_authorization')
        with self.assertRaises(ValueError):self.claim()
        self.assertEqual(self.ledger.summary(),before)


class CheckpointFrameTests(unittest.TestCase):
    def test_small_first_line_matches_durable_evidence_and_cannot_be_forged(self):
        import base64
        from operations_controlled_comparison import GitHubCheckpoint
        saved={}
        class Memory(GitHubCheckpoint):
            def request(inner,method,body=None):
                if method=='PUT':
                    self.assertEqual(body['branch'],'filip-guard-development')
                    saved['text']=base64.b64decode(body['content']).decode()
                    return {'content':{'sha':'a'*40},'commit':{'sha':'b'*40}}
                return {'encoding':'base64','content':base64.b64encode(saved['text'].encode()).decode(),'sha':'a'*40}
        writer=Memory('dummy')
        writer.data={'status':'budget_wait','attempts_consumed':10,'eligible_after':2000,
            'last_started_sequence':0,'github_run_id':'123','controlled_policy_sha256':'c'*64,'cases':[],'receipts':[]}
        writer.commit()
        first=saved['text'].splitlines()[0]
        control=json.loads(first.split(',"data":',1)[0]+'}')['control']
        self.assertEqual(control['status'],'budget_wait');self.assertEqual(control['attempts_consumed'],10)
        self.assertEqual(Memory('dummy').read(),writer.data)
        frame=json.loads(saved['text']);frame['control']['attempts_consumed']=4
        saved['text']=json.dumps(frame)
        with self.assertRaises(ValueError):Memory('dummy').read()


def verify_controller_environment_bridge(*,use_sudo=False):
    """Execute the exact privilege bootstrap with synthetic secrets, never AI."""
    import os,subprocess,tempfile
    from operations_controlled_comparison import privileged_controller_launch,CONTROLLER_ENV
    environment={name:'test-only-placeholder' for name in CONTROLLER_ENV}
    environment.update(PATH=os.environ['PATH'],GITHUB_REPOSITORY='Ciobanu87/filip-guard',
        GITHUB_REF='refs/heads/filip-guard-development',GITHUB_RUN_ATTEMPT='1',
        FG_OCI_COMPARISON_AUTHORIZED='1',FG_COMPARISON_CONTROLLED_BATCHES_AUTHORIZED='1',
        GITHUB_TOKEN='test-only-secret-not-an-argument',UNRELATED_SECRET='must-not-cross')
    with tempfile.TemporaryDirectory() as directory:
        target=Path(directory)/'harmless.py'
        target.write_text('import json,os\nassert os.environ["GITHUB_TOKEN"]=="test-only-secret-not-an-argument"\n'
            'assert os.environ["GITHUB_REF"]=="refs/heads/filip-guard-development"\n'
            'assert "UNRELATED_SECRET" not in os.environ\n'
            'print(json.dumps({"status":"controlled-environment-bridge-passed","uid":os.geteuid(),"real_ai_calls":0}))\n')
        def harmless(command,**kwargs):
            if '-E' in command or environment['GITHUB_TOKEN'] in str(command):raise AssertionError('Unsafe environment propagation')
            command=list(command);command[-1]=str(target)
            if not use_sudo:command=command[2:]
            result=subprocess.run(command,capture_output=True,**kwargs)
            if result.returncode:raise AssertionError('Harmless privilege bootstrap failed')
            observed=json.loads(result.stdout)
            if use_sudo and observed['uid']!=0:raise AssertionError('Privilege bootstrap did not reach isolated runner root')
            print(json.dumps(observed),flush=True)
            return result
        if privileged_controller_launch(environment=environment,runner=harmless)!=0:
            raise AssertionError('Controller bootstrap failed')


class ControllerEnvironmentTests(unittest.TestCase):
    def test_exact_bootstrap_preserves_only_selected_environment_without_secret_arguments(self):
        verify_controller_environment_bridge()

    def test_missing_or_unapproved_environment_stops_before_privilege_transition(self):
        from operations_controlled_comparison import privileged_controller_launch
        from unittest.mock import Mock
        runner=Mock()
        with self.assertRaises(ValueError):privileged_controller_launch(environment={},runner=runner)
        runner.assert_not_called()
