"""Offline safety of the single authorized replacement qualification."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import test_ai_comparison_corpus as h

spec=importlib.util.spec_from_file_location('failed_reconciliation',Path(__file__).parent/'deployment/reconcile_failed_qualification.py')
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)


class RequalificationTests(unittest.TestCase):
    make_broker=h.ComparisonBrokerTests.make_broker
    response=h.ComparisonBrokerTests.response
    packet=h.ComparisonBrokerTests.packet

    def setUp(self):
        h.ComparisonBrokerTests.setUp(self)
        self.ledger=self.budget.ComparisonLedger(Path(self.temp.name)/'resume.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        self.counter=self.budget.ConservativeInputReservation(owner_approved=True)
        self.proof.update(qualification_only_approved=True,
            approval_scope=self.budget.RECOVERY_APPROVAL_SCOPE,
            model_permissions_confirmed=False,remaining_quotas_confirmed=False,
            reservation_accounting_approved=True,accounting_policy_sha256=self.budget.RESERVATION_POLICY_SHA256)
        self.broker=self.make_broker()
        original=self.broker.calibration_packet(self.model)
        self.ledger.reserve(self.model,'calibration',1,original['request_sha256'],now=100,
                            admitted=True,input_tokens=3000)
        with self.assertRaises(ValueError):self.ledger.finish(self.model,'calibration',1)
        r.reconcile(self.ledger.path)

    def authorize(self):self.ledger.authorize_requalification(owner_approved=True)

    def retry(self):
        return self.broker.execute(self.broker.calibration_packet(self.model,requalification=True),
            model=self.model,case=self.budget.REQUALIFICATION_CASE,turn=1)

    def test_owner_authorization_required_and_history_never_changed(self):
        before=self.ledger.summary()
        with self.assertRaises(ValueError):self.ledger.authorize_requalification()
        with self.assertRaises(ValueError):self.retry()
        self.key.assert_not_called();self.exchange.assert_not_called()
        self.authorize();self.authorize()
        self.assertEqual(self.ledger.summary(),before)
        self.assertEqual(self.ledger.terminal_failures(),1)
        self.assertEqual(self.ledger.accounting_summary(now=1000)['rolling_token_charge'],7096)

    def test_success_preserves_failed_attempt_and_prevents_all_replays(self):
        self.authorize()
        report=self.retry();self.broker.acknowledge(report)
        self.assertEqual(self.ledger.summary()['reserved_calls'],2)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        self.assertEqual(self.ledger.accounting_summary(now=1000)['rolling_token_charge'],7696)
        self.now+=61
        with self.assertRaises(ValueError):self.retry()
        with self.assertRaises(ValueError):self.broker.execute(self.broker.calibration_packet(self.model),
            model=self.model,case='calibration',turn=1)
        self.assertEqual(self.exchange.call_count,1)

    def test_new_failure_or_uncertainty_blocks_20b_without_a_send(self):
        self.authorize();self.exchange.side_effect=TimeoutError('synthetic')
        with self.assertRaises(ValueError):self.retry()
        self.now+=61;self.model=self.budget.MODELS[1]
        self.proof.update(model=self.model,approval_scope='gpt-oss-two-qualification-calls-within-182')
        with self.assertRaises(ValueError):self.broker.execute(self.broker.calibration_packet(self.model),
            model=self.model,case='calibration',turn=1)
        self.assertEqual(self.exchange.call_count,1)
        self.assertEqual(self.ledger.summary()['reserved_calls'],2)

    def test_both_real_contracts_required_before_corpus_and_quota_gates_unchanged(self):
        self.authorize();report=self.retry();self.broker.acknowledge(report)
        self.now+=61;self.model=self.budget.MODELS[1]
        self.proof.update(model=self.model,approval_scope='gpt-oss-two-qualification-calls-within-182')
        report=self.broker.execute(self.broker.calibration_packet(self.model),model=self.model,case='calibration',turn=1)
        self.broker.acknowledge(report)
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)
        with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,case='database-1')
        self.assertEqual(self.exchange.call_count,2)

    def test_bootstrap_is_bound_and_cannot_overwrite_controller_or_forge_old_usage(self):
        self.authorize();snapshot=json.loads(json.dumps(self.ledger.recovery_snapshot()))
        client=self.budget.ComparisonLedger(Path(self.temp.name)/'client-resume.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        client.import_reconciled_authority(snapshot)
        self.assertEqual(client.summary(),self.ledger.summary())
        self.assertEqual(client.terminal_failures(),1)
        with self.assertRaises(ValueError):client.import_reconciled_authority(snapshot)
        with self.ledger._connection() as db:db.execute('UPDATE calls SET input_tokens=100,output_tokens=100')
        with self.assertRaises(ValueError):self.ledger.terminal_failures()

    def test_one_fixed_two_turn_case_and_per_model_cap(self):
        self.authorize()
        self.assertEqual(self.ledger.case_call_limit(self.budget.TWO_TURN_CASE),2)
        self.assertEqual(self.ledger.case_call_limit('database-1'),3)
        with self.assertRaises(ValueError):self.ledger.reserve(self.model,self.budget.TWO_TURN_CASE,3,'d'*64,
            now=self.now,admitted=True,input_tokens=3000)
        with self.assertRaises(ValueError):self.ledger.reserve(self.budget.MODELS[1],self.budget.REQUALIFICATION_CASE,1,'d'*64,
            now=self.now,admitted=True,input_tokens=3000)

    def test_controller_ack_retains_the_historical_failure_in_both_ledgers(self):
        self.authorize()
        client=self.budget.ComparisonLedger(Path(self.temp.name)/'ack-client.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        client.import_reconciled_authority(json.loads(json.dumps(self.ledger.recovery_snapshot())))
        from operations_oracle_groq_presence import process_comparison_request
        from hashlib import sha256
        digest=lambda v:sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        def remote(data):
            return process_comparison_request(self.budget,data,expected_manifest_sha256=self.ledger.manifest,
                expected_envelopes_sha256=digest(self.envelopes),expected_renderer_sha256=None,
                expected_reservation_policy_sha256=self.budget.RESERVATION_POLICY_SHA256,
                journal_path=self.ledger.path,key_provider=self.key,exchange=self.exchange,
                authorize=lambda model:copy.deepcopy(self.proof),clock=lambda:self.now)
        controller=self.budget.ComparisonController(client,manifest=self.manifest,initial_envelopes=self.envelopes,
            counter=self.counter,remote=remote,authorize=lambda model:copy.deepcopy(self.proof),clock=lambda:self.now)
        controller.execute(controller.inspector.calibration_packet(self.model,requalification=True),
            model=self.model,case=self.budget.REQUALIFICATION_CASE,turn=1)
        self.assertEqual(client.summary(),self.ledger.summary())
        self.assertEqual(client.summary()['unresolved_or_failed'],1)
        self.exchange.assert_called_once()

    def phone_controller(self,*,lose_first_reply=False):
        import operations_comparison_resume as driver
        from operations_oracle_groq_presence import process_comparison_request
        from hashlib import sha256
        canonical=lambda v:sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        payload={'bundle':{},'remote_command':'trusted-test-only', 'manifest':self.manifest,
            'initial_envelopes':self.envelopes,'manifest_sha256':self.ledger.manifest,
            'envelopes_sha256':canonical(self.envelopes)}
        def completion(body,key,timeout):
            result=self.response();result['model']=json.loads(body)['model'];return result
        self.exchange.side_effect=completion
        lost=False
        def remote(command,body):
            nonlocal lost
            data=json.loads(body)
            result=json.loads(json.dumps(process_comparison_request(self.budget,data['request'],
                expected_manifest_sha256=self.ledger.manifest,expected_envelopes_sha256=canonical(self.envelopes),
                expected_renderer_sha256=None,expected_reservation_policy_sha256=self.budget.RESERVATION_POLICY_SHA256,
                journal_path=self.ledger.path,key_provider=self.key,exchange=self.exchange,
                authorize=lambda model:data['admission'],clock=lambda:self.now)))
            if lose_first_reply and not lost and data['request']['action']=='execute':
                lost=True;raise TimeoutError('Synthetic lost SSH reply after retained response')
            return result
        def pause(seconds):self.now+=seconds
        with patch.object(driver,'load_runtime',return_value=self.budget):
            if lose_first_reply:
                with self.assertRaises(ValueError):
                    driver.run_qualifications(payload,self.temp.name,exchange=remote,clock=lambda:self.now,pause=pause)
            first=driver.run_qualifications(payload,self.temp.name,exchange=remote,clock=lambda:self.now,pause=pause)
            again=driver.run_qualifications(payload,self.temp.name,exchange=remote,clock=lambda:self.now,pause=pause)
        self.assertEqual(first,again)
        self.assertEqual(first['attempts_consumed'],3)
        self.assertFalse(first['contest_started'])
        self.assertFalse(first['remaining_daily_quota_verified'])
        self.assertEqual(self.exchange.call_count,2)

    def test_phone_controller_resumes_both_qualifications_and_never_replays_on_restart(self):
        self.phone_controller()

    def test_lost_ssh_reply_recovers_retained_response_without_repeating_120b(self):
        self.phone_controller(lose_first_reply=True)

    def test_ssh_pin_is_original_console_key_and_stderr_is_not_exposed(self):
        import operations_comparison_resume as driver
        from types import SimpleNamespace
        def runner(args,**kwargs):
            self.assertIn('StrictHostKeyChecking=yes',args)
            self.assertIn('HostKeyAlgorithms=ssh-ed25519',args)
            self.assertNotIn('StrictHostKeyChecking=no',args)
            trust=next(x.split('=',1)[1] for x in args if x.startswith('UserKnownHostsFile='))
            self.assertIn(driver.PUBLIC_KEY,Path(trust).read_text())
            return SimpleNamespace(returncode=255,stdout=b'',stderr=b'PRIVATE ERROR')
        with self.assertRaisesRegex(ValueError,'SSH held') as caught:
            driver.ssh_exchange('trusted-test',b'{}',runner=runner)
        self.assertNotIn('PRIVATE ERROR',str(caught.exception))

    def test_equal_maximum_is_89_for_each_model_not_90(self):
        self.authorize();now=self.now
        from hashlib import sha256
        for model in self.budget.MODELS:
            sent=0
            for record in self.manifest:
                for turn in range(1,self.ledger.case_call_limit(record['id'])+1):
                    now+=61
                    request_hash=sha256(f'{model}:{record["id"]}:{turn}'.encode()).hexdigest()
                    self.ledger.reserve(model,record['id'],turn,request_hash,now=now,admitted=True,input_tokens=3000)
                    self.ledger.finish(model,record['id'],turn,input_tokens=500,output_tokens=100)
                    sent+=1
            self.assertEqual(sent,89)
            with self.assertRaises(ValueError):self.ledger.reserve(model,self.budget.TWO_TURN_CASE,3,'e'*64,
                now=now+100000,admitted=True,input_tokens=3000)
