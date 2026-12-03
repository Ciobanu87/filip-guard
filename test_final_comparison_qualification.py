"""No inference: two charged failures, one final slot and exact launcher tests."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import test_comparison_requalification as previous


class FinalQualificationTests(unittest.TestCase):
    make_broker=previous.RequalificationTests.make_broker
    response=previous.RequalificationTests.response
    packet=previous.RequalificationTests.packet
    authorize=previous.RequalificationTests.authorize
    retry=previous.RequalificationTests.retry

    def setUp(self):
        previous.RequalificationTests.setUp(self)
        self.authorize()
        self.client=self.budget.ComparisonLedger(Path(self.temp.name)/'controller.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        self.client.import_reconciled_authority(json.loads(json.dumps(self.ledger.recovery_snapshot())))
        packet=self.broker.calibration_packet(self.model,requalification=True)
        self.client.reserve(self.model,self.budget.REQUALIFICATION_CASE,1,packet['request_sha256'],
            now=self.now-1,admitted=True,input_tokens=3000)
        from advisor_diagnostics import AdvisorFailure
        self.exchange.side_effect=AdvisorFailure('invalid_http','connect')
        with self.assertRaises(ValueError):self.retry()
        self.exchange.reset_mock();self.key.reset_mock()
        self.exchange.side_effect=lambda *args:self.response()
        self.now+=61
        self.proof.update(approval_scope=self.budget.FINAL_APPROVAL_SCOPE,exact_environment_preflight_required=True,
            expires_at=self.now+120)

    def authorize_final(self):
        self.ledger.authorize_final_qualification(owner_approved=True)
        self.client.import_final_authorization(json.loads(json.dumps(self.ledger.recovery_snapshot())))

    def final_packet(self):return self.broker.calibration_packet(self.model,final_qualification=True)

    def test_explicit_approval_required_and_original_histories_retained(self):
        with self.ledger._connection() as db:before=db.execute('SELECT * FROM calls').fetchall()
        with self.client._connection() as db:local=db.execute('SELECT * FROM calls WHERE case_id=?',(self.budget.REQUALIFICATION_CASE,)).fetchone()
        with self.assertRaises(ValueError):self.ledger.authorize_final_qualification()
        with self.assertRaises(ValueError):self.broker.execute(self.final_packet(),model=self.model,
            case=self.budget.FINAL_QUALIFICATION_CASE,turn=1)
        self.key.assert_not_called();self.exchange.assert_not_called()
        self.authorize_final();self.authorize_final()
        with self.ledger._connection() as db:self.assertEqual(db.execute('SELECT * FROM calls').fetchall(),before)
        with self.client._connection() as db:
            audit=db.execute('SELECT before_state,before_sha256 FROM controller_failure_reconciliation').fetchall()
            self.assertEqual(json.loads(audit[0][0]),list(local))
            current=db.execute('SELECT * FROM calls WHERE case_id=?',(self.budget.REQUALIFICATION_CASE,)).fetchone()
            self.assertEqual(current[:5],local[:5])
        for ledger in (self.ledger,self.client):
            self.assertEqual(ledger.summary()['reserved_calls'],2)
            self.assertEqual(ledger.terminal_failures(),2)
            self.assertEqual(ledger.accounting_summary(now=self.now)['rolling_token_charge'],14192)

    def test_unsupported_diagnostic_or_lost_history_cannot_be_accepted(self):
        with self.ledger._connection() as db:db.execute("UPDATE failure_diagnostics SET body='{}'")
        with self.assertRaises(ValueError):self.ledger.authorize_final_qualification(owner_approved=True)
        self.assertEqual(self.ledger.summary()['reserved_calls'],2)
        self.key.assert_not_called()

    def test_only_one_final_120b_slot_and_new_failure_still_holds_20b(self):
        self.authorize_final()
        from advisor_diagnostics import AdvisorFailure
        self.exchange.side_effect=AdvisorFailure('timeout','read')
        with self.assertRaises(ValueError):self.broker.execute(self.final_packet(),model=self.model,
            case=self.budget.FINAL_QUALIFICATION_CASE,turn=1)
        self.now+=61
        with self.assertRaises(ValueError):self.broker.execute(self.final_packet(),model=self.model,
            case=self.budget.FINAL_QUALIFICATION_CASE,turn=1)
        self.model=self.budget.MODELS[1]
        self.proof.update(model=self.model,approval_scope='gpt-oss-two-qualification-calls-within-182')
        with self.assertRaises(ValueError):self.broker.execute(self.broker.calibration_packet(self.model),
            model=self.model,case='calibration',turn=1)
        self.assertEqual(self.exchange.call_count,1)
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)

    def test_both_valid_qualifications_leave_four_charged_attempts_and_two_failures(self):
        self.authorize_final()
        for model,case in ((self.budget.MODELS[0],self.budget.FINAL_QUALIFICATION_CASE),(self.budget.MODELS[1],'calibration')):
            self.model=model;self.proof.update(model=model,expires_at=self.now+120,
                approval_scope=self.budget.FINAL_APPROVAL_SCOPE if model==self.budget.MODELS[0] else 'gpt-oss-two-qualification-calls-within-182')
            packet=self.broker.calibration_packet(model,final_qualification=case==self.budget.FINAL_QUALIFICATION_CASE)
            report=self.broker.execute(packet,model=model,case=case,turn=1)
            self.ledger.retain_response(report);self.broker.acknowledge(report);self.now+=61
        self.assertEqual(self.ledger.summary()['reserved_calls'],4)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],2)
        self.assertEqual(self.exchange.call_count,2)
        # Both successful receipts do not create or assert external account quota.
        self.assertFalse(self.proof['remaining_quotas_confirmed'])
        with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,case='database-1')

    def test_maximum_two_failures_plus_two_qualifications_plus_equal_89_is_182(self):
        self.authorize_final()
        self.test_both_valid_qualifications_leave_four_charged_attempts_and_two_failures()
        from hashlib import sha256
        now=self.now
        for model in self.budget.MODELS:
            count=0
            for record in self.manifest:
                for turn in range(1,self.ledger.case_call_limit(record['id'])+1):
                    now+=61
                    request=sha256(f'{model}:{record["id"]}:{turn}'.encode()).hexdigest()
                    self.ledger.reserve(model,record['id'],turn,request,now=now,admitted=True,input_tokens=3000)
                    self.ledger.finish(model,record['id'],turn,input_tokens=500,output_tokens=100)
                    count+=1
            self.assertEqual(count,89)
        self.assertEqual(self.ledger.summary()['reserved_calls'],182)
        with self.assertRaises(ValueError):self.ledger.reserve(self.budget.MODELS[0],self.budget.FINAL_QUALIFICATION_CASE,1,'f'*64,
            now=now+61,admitted=True,input_tokens=3000)

    def test_full_offline_preflight_uses_real_transport_code_with_no_live_sockets(self):
        before=self.ledger.summary()
        result=self.budget.offline_runtime_preflight(self.manifest,self.envelopes)
        self.assertEqual(result['status'],'comparison-offline-preflight-passed')
        self.assertEqual(result['real_ai_calls'],0);self.assertEqual(result['real_key_reads'],0)
        self.assertTrue(result['transport_patches_restored'])
        self.assertEqual(self.ledger.summary(),before)

    def phone_driver(self,*,reject_architecture=False,lose_reply=False):
        import operations_comparison_resume as driver
        from operations_oracle_groq_presence import process_comparison_request
        from hashlib import sha256
        canonical=lambda v:sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        payload={'bundle':{},'remote_command':'trusted-test-only','manifest':self.manifest,
            'initial_envelopes':self.envelopes,'manifest_sha256':self.ledger.manifest,
            'envelopes_sha256':canonical(self.envelopes),'qualification_stage':self.budget.FINAL_RECOVERY_POLICY}
        def completion(body,key,timeout):
            result=self.response();result['model']=json.loads(body)['model'];return result
        self.exchange.side_effect=completion
        actions=[];lost=False
        def remote(command,body):
            nonlocal lost
            data=json.loads(body);actions.append(data['request']['action'])
            result=json.loads(json.dumps(process_comparison_request(self.budget,data['request'],
                expected_manifest_sha256=self.ledger.manifest,expected_envelopes_sha256=canonical(self.envelopes),
                expected_renderer_sha256=None,expected_reservation_policy_sha256=self.budget.RESERVATION_POLICY_SHA256,
                journal_path=self.ledger.path,key_provider=self.key,exchange=self.exchange,
                authorize=lambda model:data['admission'],clock=lambda:self.now)))
            if data['request']['action']=='offline-preflight':
                result['architecture']='wrong-architecture' if reject_architecture else 'aarch64'  # Mock Oracle metadata only.
            if lose_reply and not lost and data['request']['action']=='execute':
                lost=True;raise TimeoutError('Synthetic dropped final qualification reply')
            return result
        def pause(seconds):self.now+=seconds
        with patch.object(driver,'load_runtime',return_value=self.budget):
            if reject_architecture:
                with self.assertRaises(ValueError):driver.run_qualifications(payload,self.temp.name,
                    exchange=remote,clock=lambda:self.now,pause=pause)
                self.assertEqual(actions,['offline-preflight']);self.exchange.assert_not_called();self.key.assert_not_called()
                self.assertEqual(self.ledger.summary()['reserved_calls'],2)
                return
            if lose_reply:
                with self.assertRaises(ValueError):driver.run_qualifications(payload,self.temp.name,
                    exchange=remote,clock=lambda:self.now,pause=pause)
            result=driver.run_qualifications(payload,self.temp.name,exchange=remote,clock=lambda:self.now,pause=pause)
            again=driver.run_qualifications(payload,self.temp.name,exchange=remote,clock=lambda:self.now,pause=pause)
        self.assertEqual(result,again)
        self.assertEqual(result['attempts_consumed'],4)
        self.assertFalse(result['contest_started']);self.assertFalse(result['remaining_daily_quota_verified'])
        self.assertEqual(self.client.summary(),self.ledger.summary())
        self.assertEqual(self.exchange.call_count,2)

    def test_phone_driver_runs_exact_preflight_then_final_120b_then_first_20b_once(self):self.phone_driver()

    def test_wrong_exact_environment_stops_before_authorization_journal_or_key(self):self.phone_driver(reject_architecture=True)

    def test_lost_final_reply_is_recovered_without_a_third_send(self):self.phone_driver(lose_reply=True)

    def test_frozen_root_launcher_preflight_runs_in_empty_isolated_interpreter(self):
        import ast,os,shlex,subprocess,sys,tempfile
        from operations_prepare_comparison_resume import prepare
        payload=json.loads((Path(__file__).parent/'deployment/comparison-resume-source.json').read_text())
        # The closed contest is a historical frozen artifact. AutoFix may now
        # evolve shared modules without rewriting the approved source package.
        # Pin that original bundle, then reproduce all launcher/manifest fields
        # from its archived sources. The isolated preflight below is unchanged.
        self.assertEqual(payload['bundle_sha256'],
            '61b4c0f3ead6b80676760af724dd06d29685f4dfe76201e26f0987103a5e1481')
        with patch('operations_prepare_comparison_resume.comparison_source_bundle',
                   return_value=(payload['bundle'],payload['bundle_sha256'])):
            generated=prepare()
            # The authority launcher can evolve for a separately approved scope.
            # Never regenerate/replace the historical approved command with it.
            from hashlib import sha256
            self.assertEqual(sha256(payload['remote_command'].encode()).hexdigest(),
                '86768ca0697633363070cbef56cfffc20ddc098ff711765dc36a9acb448876a7')
            self.assertEqual({k:v for k,v in payload.items() if k!='remote_command'},
                {k:v for k,v in generated.items() if k!='remote_command'},
                'Archived bundle, manifest, policy and counter bindings remain unchanged')
        for record in payload['bundle']['modules']:
            ast.parse(record['source'],feature_version=(3,9))
        source=shlex.split(payload['remote_command'])[-1]
        ast.parse(source,feature_version=(3,9))
        # The local test account stands in for filipguard. Only privilege
        # transition syscalls are instrumented; the frozen launcher and all
        # bundled code run unchanged. The real Oracle gate uses real UID/GID.
        prologue='''import os,pwd,types
uid,gid=os.getuid(),os.getgid()
if uid==0:raise AssertionError('This harness expects the ordinary local/CI test account')
os.geteuid=lambda:0
pwd.getpwnam=lambda name:types.SimpleNamespace(pw_uid=uid,pw_gid=gid) if name=='filipguard' else None
def groups(value):
    if value!=[]:raise AssertionError('Supplementary groups must be dropped')
def setuid(value):
    if value!=uid:raise AssertionError('Wrong non-root identity')
def setgid(value):
    if value!=gid:raise AssertionError('Wrong non-root group')
os.setgroups=groups;os.setuid=setuid;os.setgid=setgid
'''
        request={'protocol':'filip-guard-comparison-dispatch-v1','action':'offline-preflight',
            'expected_reserved_calls':2,'manifest':payload['manifest'],'initial_envelopes':payload['initial_envelopes']}
        body=json.dumps({'bundle':payload['bundle'],'request':request,'admission':{}})
        with tempfile.TemporaryDirectory() as isolated:
            result=subprocess.run([sys.executable,'-I','-B','-c',prologue+source],input=body,
                cwd=isolated,capture_output=True,text=True,timeout=25,check=True)
        report=json.loads(result.stdout)
        self.assertEqual(report['status'],'comparison-offline-preflight-passed')
        for name in ('real_ai_calls','real_network_calls','real_key_reads','inference_calls_this_operation'):
            self.assertEqual(report[name],0)
        self.assertFalse(report['authority_journal_accessed'])
        self.assertTrue(report['transport_patches_restored'])
