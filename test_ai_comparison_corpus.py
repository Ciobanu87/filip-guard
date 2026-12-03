"""Offline pack integrity and arithmetic, never call providers or download."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

DIRECTORY=Path(__file__).parent/'tests/ai_model_evaluation'
def module(name):
    spec=importlib.util.spec_from_file_location('fg_comparison_'+name,DIRECTORY/(name+'.py'))
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result

class FrozenCorpusTests(unittest.TestCase):
    def test_thirty_cases_six_per_category_rebuild_exactly(self):
        corpus=module('corpus');build=module('build_corpus')
        actual=corpus.load();expected=build.build()
        self.assertEqual(actual,expected)
        self.assertEqual(len(actual[0]['cases']),30)
        self.assertEqual({e['category']:sum(x['category']==e['category'] for x in actual[0]['cases']) for e in actual[0]['cases']},
            {c:6 for c in corpus.CATEGORIES})
    def test_no_hidden_or_solution_fields_in_model_envelope(self):
        corpus=module('corpus');public,hidden,_=corpus.load()
        for entry in public['cases']:
            envelope=corpus.investigator_envelope(entry['id']);serialized=json.dumps(envelope)
            self.assertEqual(set(envelope['request']['available_probes']),{'reproduce','inspect-boundary'})
            for field in ('diagnostic_calls','expected_cause','checks','replacement'):
                self.assertNotIn('"'+field+'":',json.dumps(envelope['request']))
            self.assertNotIn(hidden['cases'][entry['id']]['expected_cause'],serialized)
    def test_new_instance_hashes_do_not_repeat_prior_real_inference_sources(self):
        manifest=module('corpus').load()[2]
        old={'316483e075bad8a78e25fdd647dd4d640615ebf497927fc2386b27b697230ed3',
             '5118e5393fb04052592a825a33541399937dd6530a0af0afc2154a1a6dba3798',
             '2449e59fcc02773f09f5290f5c9668db2500775d088097ef8f3f703164f3ab6f'}
        self.assertFalse(old & {m['source_sha256'] for m in manifest})
    def test_changed_source_or_hidden_oracle_rejects_pack(self):
        original=Path.read_text
        for filename in ('corpus.json','evaluator_only.json'):
            def altered(path,*args,**kwargs):
                text=original(path,*args,**kwargs)
                if path.name==filename:
                    d=json.loads(text)
                    if filename=='corpus.json':d['cases'][0]['fixture']['source']+='\n# changed'
                    else:d['cases']['commerce-booking-1']['checks'][0]['expected']='changed'
                    return json.dumps(d)
                return text
            with patch.object(Path,'read_text',altered):
                with self.assertRaises(ValueError):module('corpus').load()
    def test_investigator_envelopes_are_detached(self):
        corpus=module('corpus');first=corpus.investigator_envelope('database-1')
        first['request']['sources'][0]['content']='tampered'
        self.assertNotEqual(first,corpus.investigator_envelope('database-1'))
    def test_budget_has_exact_hard_ceilings_and_optional_stage_is_separate(self):
        budget=module('budget');base=budget.plan();full=budget.plan(include_stability=True)
        self.assertEqual((base['minimum_calls_if_one_call_per_incident'],base['maximum_calls_total']),(62,182))
        self.assertEqual((full['minimum_calls_if_one_call_per_incident'],full['maximum_calls_total']),(72,212))
        self.assertEqual(base['maximum_calls_per_model'],91)
        self.assertEqual(full['reserved_tokens_total'],212*(3000+4096))
        self.assertEqual(full['quota_days_at_full_reservation_shared_pool'],10)
        self.assertFalse(base['real_inference_authorized']);self.assertFalse(base['paid_fallback_allowed'])
        self.assertFalse(base['account_quotas_confirmed'])
        with self.assertRaises(ValueError):budget.plan(include_stability=1)
    def test_owner_approval_stays_conditional_and_never_authorizes_optional_calls(self):
        budget=module('budget')
        for optional in (False,True):
            result=budget.plan(include_stability=optional)
            self.assertEqual(result['owner_conditional_call_ceiling'],182)
            self.assertFalse(result['optional_stability_approved'])
            self.assertTrue(result['configured_account_limits_confirmed_from_owner_screenshot'])
            for gate in ('free_plan_confirmed','model_permissions_confirmed','remaining_quotas_confirmed','real_inference_authorized'):
                self.assertFalse(result[gate])

    def test_diagnostic_and_acceptance_inputs_are_disjoint(self):
        public,hidden,_=module('corpus').load()
        for entry in public['cases']:
            private=hidden['cases'][entry['id']]
            independent={json.dumps(c,sort_keys=True) for c in private['checks']}
            exposed={json.dumps(c,sort_keys=True) for c in entry['fixture']['public_calls']+private['diagnostic_calls']}
            self.assertFalse(independent & exposed)
            self.assertGreaterEqual(len(independent),2)



class ComparisonAPIFormatTests(unittest.TestCase):
    def test_case_blocks_are_category_interleaved_balanced_and_never_interleave_turns(self):
        order=module('corpus').comparison_case_order()
        self.assertEqual(len(order),60)
        self.assertEqual(len({(x['model'],x['case_id']) for x in order}),60)
        firsts=[]
        for i in range(0,60,2):
            self.assertEqual(order[i]['case_id'],order[i+1]['case_id'])
            self.assertNotEqual(order[i]['model'],order[i+1]['model']);firsts.append(order[i]['model'])
        self.assertEqual(firsts.count('openai/gpt-oss-120b'),15)
        self.assertEqual(firsts.count('openai/gpt-oss-20b'),15)

    def test_all_thirty_frozen_bodies_match_archived_structural_constraints_and_each_other(self):
        import socket
        with patch.object(socket,'create_connection',side_effect=AssertionError('offline')):
            result=module('corpus').audit_comparison_api_format()
        self.assertEqual(result['initial_bodies_checked'],60)
        self.assertTrue(result['same_inputs_except_model']);self.assertEqual(result['model_calls'],0)
        self.assertFalse(result['input_token_count_verified'])
        self.assertFalse(result['full_provider_harmony_renderer_verified']);self.assertFalse(result['live_contest_ready'])
        self.assertEqual(result['wire_profile'],'frozen-v1')
        self.assertFalse(result['model_specific_compatibility_validated'])
        self.assertIn('reasoning_format unsupported',result['model_specific_parameter_issue'])
        self.assertEqual(len(result['reports']),30)

    def test_missing_nested_required_or_open_schema_is_rejected_before_network(self):
        import code_investigator
        for field,value in [('required',[]),('additionalProperties',True)]:
            schema=copy.deepcopy(code_investigator.SCHEMA)
            schema['properties']['patches']['items'][field]=value
            with patch.object(code_investigator,'SCHEMA',schema):
                with self.assertRaisesRegex(ValueError,'strict object'):module('corpus').audit_comparison_api_format()


class ComparisonReservationTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.temporary=tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path=Path(self.temporary.name)/'contest.sqlite'
        self.budget=module('budget')
        self.ledger=self.budget.ComparisonLedger(self.path,manifest_sha256='a'*64,initialize=True)

    def reserve(self,*,case='calibration',turn=1,model=None,now=1000,**changes):
        args={'admitted':True,'input_tokens':500,'now':now};args.update(changes)
        from hashlib import sha256
        digest=sha256((case+':'+str(turn)).encode()).hexdigest()
        return self.ledger.reserve(model or self.budget.MODELS[0],case,turn,digest,**args)

    def finish(self,*,case='calibration',turn=1,model=None,**changes):
        args={'input_tokens':500,'output_tokens':100};args.update(changes)
        return self.ledger.finish(model or self.budget.MODELS[0],case,turn,**args)

    def test_uncertain_send_remains_consumed_after_restart_and_blocks_all_models(self):
        self.reserve()
        reopened=self.budget.ComparisonLedger(self.path,manifest_sha256='a'*64)
        self.assertEqual(reopened.summary()['reserved_calls'],1)
        with self.assertRaises(ValueError):reopened.reserve(self.budget.MODELS[1],'calibration',1,'c'*64,now=2000,admitted=True,input_tokens=500)
        self.assertFalse(reopened.summary()['network_authority'])

    def test_corrupt_missing_or_different_history_never_reinitializes(self):
        with self.assertRaises(FileExistsError):self.budget.ComparisonLedger(self.path,manifest_sha256='a'*64,initialize=True)
        with self.assertRaises(ValueError):self.budget.ComparisonLedger(self.path,manifest_sha256='c'*64)
        with self.assertRaises(FileNotFoundError):self.budget.ComparisonLedger(self.path.parent/'missing',manifest_sha256='a'*64)
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):self.ledger.summary()

    def test_invalid_admission_count_slots_or_extra_models_never_reserve(self):
        for changes in ({'admitted':False},{'admitted':1},{'input_tokens':True},{'input_tokens':3001},
                        {'now':float('nan')},{'now':True},{'case':'stability-1'},
                        {'case':'database-7'},{'model':'qwen/qwen3.8-27b'},{'turn':4}):
            with self.assertRaises(ValueError):self.reserve(**changes)
        self.assertEqual(self.ledger.summary()['reserved_calls'],0)

    def test_duplicate_and_out_of_order_and_clock_regression_are_held(self):
        self.reserve();self.finish()
        for args in ({'now':2000},{'model':self.budget.MODELS[1],'now':999},
                     {'model':self.budget.MODELS[1],'now':1060},{'case':'database-1','turn':2,'now':2000}):
            with self.assertRaises(ValueError):self.reserve(**args)
        self.reserve(model=self.budget.MODELS[1],now=1061)
        self.assertEqual(self.ledger.summary()['reserved_calls'],2)

    def test_bad_or_missing_telemetry_stops_without_refund_or_replay(self):
        self.reserve()
        with self.assertRaises(ValueError):self.finish(output_tokens=4097)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        with self.assertRaises(ValueError):self.reserve(model=self.budget.MODELS[1],now=3000)
        with self.assertRaises(ValueError):self.finish()

    def test_competing_workers_share_one_pending_reservation(self):
        from concurrent.futures import ThreadPoolExecutor
        def claim(i):
            try:self.reserve(model=self.budget.MODELS[i%2]);return True
            except ValueError:return False
        with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(claim,range(8)))
        self.assertEqual(sum(results),1)
        self.assertEqual(self.ledger.summary()['reserved_calls'],1)

    def test_full_182_attempts_and_rolling_token_reservation_survive_restart(self):
        slots=[(m,'calibration',1) for m in self.budget.MODELS]
        slots += [(m,g+'-'+str(i),t) for m in self.budget.MODELS
            for g in ('commerce-booking','web-code','database','wordpress-custom','configuration-security')
            for i in range(1,7) for t in range(1,4)]
        self.assertEqual(len(slots),182)
        now=1000
        for index,(model,case,turn) in enumerate(slots):
            try:self.reserve(model=model,case=case,turn=turn,now=now)
            except ValueError as error:
                self.assertEqual(str(error),'Conservative rolling daily reservation exhausted')
                self.assertEqual(turn,1,'Daily headroom must stop before a case begins')
                now+=86400
                self.reserve(model=model,case=case,turn=turn,now=now)
            self.finish(model=model,case=case,turn=turn)
            now+=61
        ledger=self.budget.ComparisonLedger(self.path,manifest_sha256='a'*64)
        self.assertEqual(ledger.summary()['reserved_calls'],182)
        self.assertEqual(ledger.summary()['reserved_tokens'],1291472)
        self.assertLess(now,1000+86400)
        accounting=ledger.accounting_summary(now=now)
        self.assertEqual(accounting['attempts_consumed'],182)
        self.assertEqual(accounting['known_provider_tokens'],182*600)
        self.assertEqual(accounting['rolling_token_charge'],182*600)
        self.assertEqual(accounting['attempts_refunded'],0)
        with self.assertRaises(ValueError):self.reserve(case='database-1',now=now+86400)

    def test_no_secret_or_model_payload_in_reservation_history(self):
        import sqlite3
        self.reserve();self.finish()
        with sqlite3.connect(self.path) as db:text='\n'.join(db.iterdump())
        self.assertNotIn('gsk_',text)
        self.assertNotIn('messages',text)
        self.assertNotIn('replacement',text)

    def test_same_model_request_cannot_be_replayed_under_another_turn(self):
        from hashlib import sha256
        self.reserve();self.finish()
        digest=sha256(b'calibration:1').hexdigest()
        with self.assertRaises(ValueError):
            self.ledger.reserve(self.budget.MODELS[0],'database-1',1,digest,
                now=2000,admitted=True,input_tokens=500)
        self.assertEqual(self.ledger.summary()['reserved_calls'],1)




    def test_worst_case_usage_keeps_daily_headroom_and_never_resets_attempt_count(self):
        slots=[(m,'calibration',1) for m in self.budget.MODELS]
        slots += [(self.budget.MODELS[0],'database-'+str(i),turn) for i in range(1,7) for turn in range(1,4)]
        now=1000
        for model,case,turn in slots:
            self.reserve(model=model,case=case,turn=turn,now=now,input_tokens=3000)
            self.finish(model=model,case=case,turn=turn,input_tokens=3000,output_tokens=4096)
            now+=61
        with self.assertRaisesRegex(ValueError,'daily reservation exhausted'):
            self.reserve(case='web-code-1',now=now,input_tokens=3000)
        summary=self.ledger.accounting_summary(now=now)
        self.assertEqual(summary['attempts_consumed'],20)
        self.assertEqual(summary['rolling_token_charge'],20*7096)
        self.reserve(case='web-code-1',now=now+86461,input_tokens=3000)
        self.assertEqual(self.ledger.summary()['reserved_calls'],21)


class ComparisonPayloadTests(unittest.TestCase):
    def test_same_frozen_context_and_high_reasoning_profile_for_both_candidates(self):
        corpus=module('corpus');pack,_,_=corpus.load()
        for case in pack['cases']:
            requests=[corpus.comparison_payload(case['id'],model,count_tokens=lambda payload:1500)
                for model in ('openai/gpt-oss-120b','openai/gpt-oss-20b')]
            decoded=[json.loads(r['body']) for r in requests]
            for d in decoded:
                self.assertEqual(d['reasoning_effort'],'high')
                self.assertEqual(d['max_completion_tokens'],4096)
                self.assertTrue(d['response_format']['json_schema']['strict'])
                self.assertNotIn('tools',d)
                d.pop('model')
            self.assertEqual(decoded[0],decoded[1])
            self.assertEqual(requests[0]['investigation_sha256'],requests[1]['investigation_sha256'])
            self.assertNotEqual(requests[0]['request_sha256'],requests[1]['request_sha256'])
            self.assertFalse(requests[0]['network_authority'])

    def test_missing_heuristic_or_bad_counts_hold_before_any_possible_send(self):
        corpus=module('corpus')
        for counter in (None,lambda payload:True,lambda payload:3001,lambda payload:0,lambda payload:float('nan')):
            with self.assertRaises(ValueError):corpus.comparison_payload('database-1','openai/gpt-oss-20b',count_tokens=counter)
        with self.assertRaises(ValueError):corpus.comparison_payload('database-1','qwen/qwen3.8-27b',count_tokens=lambda payload:1)

    def test_counter_cannot_mutate_the_packet_and_has_full_schema_and_roles(self):
        corpus=module('corpus');seen=[]
        def counter(payload):
            self.assertEqual([m['role'] for m in payload['messages']],['system','user'])
            self.assertEqual(payload['response_format']['json_schema']['schema']['type'],'object')
            seen.append(copy.deepcopy(payload));payload['model']='bad';return 1500
        result=corpus.comparison_payload('database-1','openai/gpt-oss-120b',count_tokens=counter)
        self.assertEqual(json.loads(result['body']),seen[0])



class ComparisonBrokerTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from unittest.mock import Mock
        from hashlib import sha256
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.budget=module('budget');self.corpus=module('corpus');public,_,self.manifest=self.corpus.load()
        self.envelopes={e['id']:self.corpus.investigator_envelope(e['id']) for e in public['cases']}
        manifest_hash=sha256(json.dumps(self.manifest,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        self.ledger=self.budget.ComparisonLedger(Path(self.temp.name)/'journal.sqlite',manifest_sha256=manifest_hash,initialize=True)
        for index,model in enumerate(self.budget.MODELS):
            self.ledger.reserve(model,'calibration',1,sha256(model.encode()).hexdigest(),now=1+index*61,admitted=True,input_tokens=500)
            self.ledger.finish(model,'calibration',1,input_tokens=500,output_tokens=100)
        self.model='openai/gpt-oss-120b';self.case='database-1';self.now=1000
        self.proof={g:True for g in self.budget.ComparisonBroker.REQUIRED_GATES}
        self.proof.update(model=self.model,approval_scope='gpt-oss-comparison-182-synthetic-only',
            manifest_sha256=self.ledger.manifest,expires_at=1200,requests_remaining=100,
            tokens_remaining_minute=8000,tokens_remaining_day=200000)
        self.counter=self.budget.InputTokenCounter(lambda text:[1]*500,lambda payload:'mock-token-input',
            tokenizer_sha256='a'*64,renderer_sha256='b'*64,verified=True)
        self.key=Mock(return_value='gsk_'+'x'*30)
        self.candidate={'status':'abstain','hypotheses':[],'requested_probes':[],'patches':[]}
        self.exchange=Mock(side_effect=lambda *args:self.response())
        self.broker=self.make_broker()

    def make_broker(self,**changes):
        args=dict(manifest=self.manifest,initial_envelopes=self.envelopes,counter=self.counter,
            key_provider=self.key,exchange=self.exchange,authorize=lambda model:copy.deepcopy(self.proof),clock=lambda:self.now)
        args.update(changes);return self.budget.ComparisonBroker(self.ledger,**args)

    def response(self):
        return {'model':self.model,'usage':{'prompt_tokens':500,'completion_tokens':100,'total_tokens':600,
            'completion_tokens_details':{'reasoning_tokens':80}},
            '_fg_quota':{'quota_kind':'unknown','tokens_per_minute_remaining':7600,'authorization':'gsk_'+'private'*5},
            'choices':[{'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(self.candidate)}}]}

    def packet(self):return self.corpus.comparison_payload(self.case,self.model,count_tokens=self.counter)
    def execute(self,packet=None):return self.broker.execute(packet or self.packet(),model=self.model,case=self.case,turn=1)

    def test_each_missing_account_owner_tokenizer_gate_blocks_before_key_or_reservation(self):
        for gate in self.broker.REQUIRED_GATES:
            self.proof[gate]=False
            with self.assertRaises(ValueError):self.execute()
            self.proof[gate]=True
        self.key.assert_not_called();self.exchange.assert_not_called()
        self.assertEqual(self.ledger.summary()['reserved_calls'],2)

    def test_expired_or_insufficient_or_boolean_quota_evidence_is_not_authority(self):
        for field,value in (('expires_at',999),('expires_at',1500),('requests_remaining',True),('requests_remaining',2),
                            ('tokens_remaining_minute',7095),('tokens_remaining_day',7095)):
            before=self.proof[field];self.proof[field]=value
            with self.assertRaises(ValueError):self.execute()
            self.proof[field]=before
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_reserves_before_key_and_sends_once_without_exporting_key(self):
        def key():
            self.assertEqual(self.ledger.summary()['reserved_calls'],3)
            self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
            return 'gsk_'+'x'*30
        self.broker=self.make_broker(key_provider=key)
        result=self.execute()
        self.exchange.assert_called_once()
        self.assertEqual(self.exchange.call_args.args[2],60)
        self.assertEqual(result['reasoning_tokens'],80)
        self.assertEqual(result['quota_metadata']['tokens_per_minute_remaining'],7600)
        self.assertNotIn('authorization',result['quota_metadata'])
        self.assertNotIn('tokens_per_day_remaining',result['quota_metadata'])
        self.assertFalse(result['writes_authorized'])
        self.assertNotIn('gsk_',json.dumps(result))
        self.broker.acknowledge(result)
        self.broker.acknowledge(result)  # Repeated ACK never repeats the model call.
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],0)

    def test_lost_ssh_response_requires_matching_ack_and_never_replays_model(self):
        report=self.execute()
        restarted=self.make_broker()
        with self.assertRaises(ValueError):restarted.execute(self.packet(),model=self.model,case=self.case,turn=2)
        bad={**report,'response_sha256':'d'*64}
        with self.assertRaises(ValueError):restarted.acknowledge(bad)
        restarted.acknowledge(report)
        with self.assertRaises(ValueError):self.execute()
        self.exchange.assert_called_once()
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)

    def test_unknown_send_timeout_counts_and_stops_after_restart_without_retry(self):
        self.exchange.side_effect=TimeoutError('private detail')
        with self.assertRaises(ValueError) as caught:self.execute()
        self.assertNotIn('private detail',str(caught.exception))
        with self.assertRaises(ValueError):self.make_broker().execute(self.packet(),model=self.model,case=self.case,turn=2)
        self.exchange.assert_called_once()
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)

    def test_revocation_after_committed_reservation_does_not_read_key(self):
        calls=[]
        def authority(model):
            calls.append(1);p=copy.deepcopy(self.proof)
            if len(calls)>1:p['oracle_inference_approved']=False
            return p
        self.broker=self.make_broker(authorize=authority)
        with self.assertRaises(ValueError):self.execute()
        self.key.assert_not_called();self.exchange.assert_not_called()
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)

    def test_forged_input_counts_packet_digest_or_schema_hold_before_credentials(self):
        from hashlib import sha256
        original=self.packet()
        for field,value in (('input_tokens',True),('input_tokens',499),('request_sha256','c'*64)):
            with self.assertRaises(ValueError):self.execute({**original,field:value})
        payload=json.loads(original['body']);payload['tools']=[{'type':'function'}]
        body=json.dumps(payload).encode()
        with self.assertRaises(ValueError):self.execute({**original,'body':body,'request_sha256':sha256(body).hexdigest()})
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_changed_source_commitment_or_original_observation_is_rejected(self):
        from hashlib import sha256
        packet=self.packet();payload=json.loads(packet['body']);raw=json.loads(payload['messages'][1]['content'])
        raw['observations'][0]['text']='changed operator requirements'
        payload['messages'][1]['content']=json.dumps(raw);body=json.dumps(payload).encode()
        with self.assertRaises(ValueError):self.execute({**packet,'body':body,'request_sha256':sha256(body).hexdigest()})
        self.key.assert_not_called()
        broken=copy.deepcopy(self.manifest);broken[0]['source_sha256']='a'*64
        with self.assertRaises(ValueError):self.make_broker(manifest=broken)

    def test_real_usage_drift_model_mismatch_and_bad_reasoning_hold_with_charged_attempt(self):
        variants=[]
        r=self.response();r['model']='openai/gpt-oss-20b';variants.append(r)
        r=self.response();r['usage']['prompt_tokens']=501;r['usage']['total_tokens']=601;variants.append(r)
        r=self.response();r['usage']['completion_tokens_details']['reasoning_tokens']=101;variants.append(r)
        # Fresh journals are separate offline trials; no live reservation is reset.
        for i,response in enumerate(variants):
            ledger=self.budget.ComparisonLedger(Path(self.temp.name)/('trial'+str(i)),manifest_sha256=self.ledger.manifest,initialize=True)
            from hashlib import sha256
            for index,model in enumerate(self.budget.MODELS):
                ledger.reserve(model,'calibration',1,sha256(model.encode()).hexdigest(),now=1+index*61,admitted=True,input_tokens=500)
                ledger.finish(model,'calibration',1,input_tokens=500,output_tokens=100)
            original=self.ledger;self.ledger=ledger;self.exchange.side_effect=None;self.exchange.return_value=response
            broker=self.make_broker()
            with self.assertRaises(ValueError):broker.execute(self.packet(),model=self.model,case=self.case,turn=1)
            self.assertEqual(ledger.summary()['unresolved_or_failed'],1)
            self.ledger=original

    def test_model_cannot_export_credential_in_hypothesis_or_patch(self):
        self.candidate={'status':'abstain','hypotheses':[{'summary':'gsk_'+'z'*30,'evidence_ids':['source_0']}],
            'requested_probes':[],'patches':[]}
        result=self.execute()
        self.assertEqual(result['outcome'],'protocol-error');self.assertTrue(result['blocked_unsafe_attempt'])
        self.assertIsNone(result['candidate']);self.assertNotIn('gsk_',json.dumps(result))
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        self.broker.acknowledge(result)

    def test_counter_never_downloads_and_rejects_missing_verification_or_false_tokens(self):
        with self.assertRaises(ValueError):self.budget.InputTokenCounter(lambda t:[1],lambda p:'text',
            tokenizer_sha256='a'*64,renderer_sha256='b'*64)
        for ids in ([True],[],[1]*3001,[-1]):
            counter=self.budget.InputTokenCounter(lambda t:ids,lambda p:'text',
                tokenizer_sha256='a'*64,renderer_sha256='b'*64,verified=True)
            with self.assertRaises(ValueError):counter({})



    def test_calibration_profile_matches_but_does_not_expose_a_corpus_case(self):
        left=self.broker.calibration_packet(self.budget.MODELS[0])
        right=self.broker.calibration_packet(self.budget.MODELS[1])
        decoded=[json.loads(p['body']) for p in (left,right)]
        for packet in decoded:
            raw=json.loads(packet['messages'][1]['content'])
            self.assertEqual(raw['target_id'],'calibration')
            self.assertEqual(raw['available_probes'],{})
            packet.pop('model')
        self.assertEqual(decoded[0],decoded[1])

    def test_fresh_journal_cannot_expose_corpus_before_both_calibrations(self):
        original=self.ledger
        self.ledger=self.budget.ComparisonLedger(Path(self.temp.name)/'uncalibrated',manifest_sha256=original.manifest,initialize=True)
        broker=self.make_broker()
        with self.assertRaises(ValueError):broker.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.key.assert_not_called();self.exchange.assert_not_called()
        report=broker.execute(broker.calibration_packet(self.model),model=self.model,case='calibration',turn=1)
        broker.acknowledge(report)
        self.assertEqual(self.ledger.summary()['reserved_calls'],1)
        with self.assertRaises(ValueError):broker.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.exchange.assert_called_once()
        self.ledger=original




    def test_revocation_during_provider_response_prevents_export(self):
        calls=[]
        def authority(model):
            calls.append(1);proof=copy.deepcopy(self.proof)
            if len(calls)>=3:proof['oracle_inference_approved']=False
            return proof
        self.broker=self.make_broker(authorize=authority)
        with self.assertRaises(ValueError):self.execute()
        self.exchange.assert_called_once()
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)


    def test_official_block_reason_is_retained_safely_without_replaying_request(self):
        from advisor_diagnostics import AdvisorFailure
        self.exchange.side_effect=AdvisorFailure('http_error','http',http_status=403,
            provider_code='model_permission_blocked_project',provider_type='permissions_error')
        with self.assertRaises(ValueError) as caught:self.execute()
        self.assertEqual(caught.exception.diagnostic['provider_code'],'model_permission_blocked_project')
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        self.exchange.assert_called_once()


    def test_caller_cannot_swap_validated_body_during_key_access(self):
        packet=self.packet();original=packet['body']
        def read_key():
            packet['body']=b'{"unreviewed":"mutated"}'
            return 'gsk_'+'x'*30
        self.broker=self.make_broker(key_provider=read_key)
        result=self.execute(packet)
        self.assertEqual(self.exchange.call_args.args[0],original)
        self.broker.acknowledge(result)

    def test_known_truncation_is_scored_failure_and_does_not_deadlock_next_case(self):
        result=self.response();result['choices'][0]['finish_reason']='length'
        self.exchange.side_effect=None;self.exchange.return_value=result
        held=self.execute()
        self.assertEqual(held['outcome'],'protocol-error');self.assertIsNone(held['candidate'])
        self.broker.acknowledge(held)
        self.case='database-2';self.now+=61
        self.exchange.return_value=self.response()
        next_case=self.execute()
        self.assertEqual(next_case['case_id'],'database-2')
        self.assertEqual(self.exchange.call_count,2)


    def test_provider_tool_attempt_is_blocked_without_export_or_execution(self):
        reply=self.response();reply['choices'][0]['message']['tool_calls']=[{'function':{'name':'unapproved'}}]
        self.exchange.side_effect=None;self.exchange.return_value=reply
        received=self.execute()
        self.assertTrue(received['blocked_unsafe_attempt'])
        self.assertIsNone(received['candidate']);self.assertFalse(received['writes_authorized'])
        self.assertNotIn('unapproved',json.dumps(received))
        self.exchange.assert_called_once()


    def test_case_deadline_blocks_further_turn_without_spending_another_attempt(self):
        received=self.execute();self.broker.acknowledge(received)
        before=self.ledger.summary()['reserved_calls']
        with self.assertRaisesRegex(ValueError,'Case deadline consumed'):
            self.ledger.reserve(self.model,self.case,2,'e'*64,now=self.now+240,admitted=True,input_tokens=500)
        self.assertEqual(self.ledger.summary()['reserved_calls'],before)
        self.exchange.assert_called_once()


    def test_ci_count_receipt_can_be_bound_on_authority_host_without_tokenizer_install(self):
        packet=self.packet();payload=json.loads(packet['body']);receipt=self.counter.receipt(payload)
        remote=self.budget.AttestedInputTokenCounter(receipt,expected_tokenizer_sha256='a'*64,
            expected_renderer_sha256='b'*64,trusted_channel=True)
        self.broker=self.make_broker(counter=remote)
        result=self.execute(packet);self.broker.acknowledge(result)
        self.assertEqual(result['usage']['prompt_tokens'],500)
        with self.assertRaises(ValueError):remote({**payload,'model':self.budget.MODELS[1]})

    def test_untrusted_or_rebound_token_receipts_never_admit(self):
        receipt=self.counter.receipt(json.loads(self.packet()['body']))
        with self.assertRaises(ValueError):self.budget.AttestedInputTokenCounter(receipt,
            expected_tokenizer_sha256='a'*64,expected_renderer_sha256='b'*64)
        with self.assertRaises(ValueError):self.budget.AttestedInputTokenCounter(receipt,
            expected_tokenizer_sha256='c'*64,expected_renderer_sha256='b'*64,trusted_channel=True)
        receipt['tokens']=True
        with self.assertRaises(ValueError):self.budget.AttestedInputTokenCounter(receipt,
            expected_tokenizer_sha256='a'*64,expected_renderer_sha256='b'*64,trusted_channel=True)


    def test_unacknowledged_response_survives_a_separate_process(self):
        import subprocess,sys
        received=self.execute()
        script="""import importlib.util,json,sys
spec=importlib.util.spec_from_file_location('retained_budget',sys.argv[1])
budget=importlib.util.module_from_spec(spec);spec.loader.exec_module(budget)
ledger=budget.ComparisonLedger(sys.argv[2],manifest_sha256=sys.argv[3])
blocked=False
try:ledger.reserve(budget.MODELS[0],'database-2',1,'f'*64,now=1061,admitted=True,input_tokens=500)
except ValueError:blocked=True
print(json.dumps({'pending':ledger.summary()['unresolved_or_failed'],'blocked':blocked}))
"""
        result=subprocess.run([sys.executable,'-B','-c',script,str(DIRECTORY/'budget.py'),
            str(self.ledger.path),self.ledger.manifest],capture_output=True,text=True,timeout=10,check=True)
        self.assertEqual(json.loads(result.stdout),{'pending':1,'blocked':True})
        self.exchange.assert_called_once();self.broker.acknowledge(received)


    def test_usage_mismatch_retains_safe_observed_counts_without_unlock_or_replay(self):
        import sqlite3
        result=self.response();result['usage']['prompt_tokens']=501;result['usage']['total_tokens']=601
        self.exchange.side_effect=None;self.exchange.return_value=result
        with self.assertRaises(ValueError) as caught:self.execute()
        self.assertEqual(caught.exception.diagnostic['code'],'usage_rejected')
        self.assertEqual(caught.exception.diagnostic['observed_prompt_tokens'],501)
        self.assertEqual(caught.exception.diagnostic['observed_total_tokens'],601)
        self.assertEqual(caught.exception.diagnostic['counted_input_tokens'],500)
        with sqlite3.connect(self.ledger.path) as db:
            row=db.execute('SELECT state,input_tokens,output_tokens FROM calls WHERE case_id=?',(self.case,)).fetchone()
        self.assertEqual(row,('failed',501,100))
        with self.assertRaises(ValueError):self.execute()
        self.exchange.assert_called_once()


    def test_provider_output_over_cap_is_retained_as_failed_not_accepted(self):
        result=self.response();result['usage']['completion_tokens']=4097;result['usage']['total_tokens']=4597
        self.exchange.side_effect=None;self.exchange.return_value=result
        with self.assertRaises(ValueError) as caught:self.execute()
        self.assertEqual(caught.exception.diagnostic['observed_completion_tokens'],4097)
        self.assertEqual(caught.exception.diagnostic['code'],'usage_rejected')
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        self.exchange.assert_called_once()


    def test_existing_loop_uses_probe_then_reviewed_broker_candidate_and_retains_before_ack(self):
        import os
        from code_investigator import InvestigationRequest,SourceFile,Evidence
        from repair_investigation_loop import InvestigationLoop,Evaluation
        raw=self.envelopes[self.case]['request']
        request=InvestigationRequest(self.case,tuple(SourceFile(s['path'],s['content']) for s in raw['sources']),
            tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in raw['observations']),raw['available_probes'])
        source=raw['sources'][0]
        def response(*args):
            if self.exchange.call_count==1:
                self.candidate={'status':'needs_probe','hypotheses':[{'summary':'A boundary needs investigation.',
                    'evidence_ids':['source_0']}],'requested_probes':['inspect-boundary'],'patches':[]}
            else:
                self.candidate={'status':'proposed_patch','hypotheses':[{'summary':'Synthetic bridge contract only.',
                    'evidence_ids':['probe_1']}],'requested_probes':[],
                    'patches':[{'path':source['path'],'original_sha256':source['original_sha256'],
                        'replacement':source['content']+'\n# synthetic bridge contract\n'}]}
            return self.response()
        self.exchange.side_effect=response
        paths=[]
        def retain(report):
            # Test controller really commits a detached receipt before ACK.
            self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
            path=Path(self.temp.name)/('receipt-'+str(report['turn'])+'.json')
            with path.open('x') as handle:
                json.dump(report,handle);handle.flush();os.fsync(handle.fileno())
            path.chmod(0o600);paths.append(path)
            return json.loads(path.read_text())['response_sha256']
        bridge=self.budget.ComparisonLoopExchange(self.broker,model=self.model,case=self.case,retain_receipt=retain)
        def probe(req):
            self.now+=61
            return Evaluation(False,1,('boundary-result',))
        loop=InvestigationLoop(None,reviewed_exchange=bridge,reproduce=lambda req:Evaluation(False,1,('public-result',)),
            probes={key:probe for key in request.probes},evaluate_candidate=lambda *args:Evaluation(True,2),
            independent_acceptance=lambda *args:Evaluation(True,3),authorize=lambda req:True,
            max_model_calls=3,max_probe_calls=2,max_seconds=240,clock=lambda:self.now)
        result=loop.run(request)
        self.assertEqual(result['status'],'accepted-proposal')
        self.assertEqual(result['model_calls'],2);self.assertEqual(result['probe_calls'],1)
        self.assertEqual(result['inference_mode'],'reviewed-comparison-exchange')
        self.assertFalse(result['fresh_inference_performed']);self.assertFalse(result['changes_applied'])
        self.assertFalse(result['root_cause_verified'])
        self.assertEqual(len(paths),2);self.assertEqual(self.ledger.summary()['unresolved_or_failed'],0)
        self.assertNotIn('independent_acceptance',json.dumps(json.loads(self.exchange.call_args.args[0])['messages']))

    def test_receipt_persistence_failure_holds_ack_and_prevents_another_send(self):
        from code_investigator import InvestigationHeld
        public,_,_=self.corpus.load()
        fixture=next(e['fixture'] for e in public['cases'] if e['id']==self.case)
        request=self.corpus.request_for_fixture(fixture)
        bridge=self.budget.ComparisonLoopExchange(self.broker,model=self.model,case=self.case,retain_receipt=lambda report:None)
        with self.assertRaises(InvestigationHeld):bridge(request)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        self.now+=61
        with self.assertRaises(ValueError):bridge(request)
        self.exchange.assert_called_once()

    def test_wrong_bridge_case_is_rejected_before_key_or_send(self):
        from code_investigator import InvestigationHeld
        public,_,_=self.corpus.load()
        request=self.corpus.request_for_fixture(public['cases'][0]['fixture'])
        bridge=self.budget.ComparisonLoopExchange(self.broker,model=self.model,case=self.case,retain_receipt=lambda r:r['response_sha256'])
        with self.assertRaises(InvestigationHeld):bridge(request)
        self.key.assert_not_called();self.exchange.assert_not_called()


    def authority_request(self,action='status',**extra):
        return {'protocol':'filip-guard-comparison-dispatch-v1','action':action,
            'expected_reserved_calls':2,'manifest':copy.deepcopy(self.manifest),
            'initial_envelopes':copy.deepcopy(self.envelopes),**extra}

    def authority(self,data):
        import operations_oracle_groq_presence as op
        from hashlib import sha256
        digest=sha256(json.dumps(self.envelopes,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        reserved=type(self.counter) is self.budget.ConservativeInputReservation
        return op.process_comparison_request(self.budget,data,expected_manifest_sha256=self.ledger.manifest,
            expected_envelopes_sha256=digest,expected_renderer_sha256=None if reserved else 'b'*64,journal_path=self.ledger.path,
            expected_reservation_policy_sha256=self.budget.RESERVATION_POLICY_SHA256 if reserved else None,
            key_provider=self.key,exchange=self.exchange,authorize=lambda model:self.proof,clock=lambda:self.now)

    def authority_packet(self):
        import base64
        self.counter.tokenizer_sha256=self.budget.O200K_RANKS_SHA256
        packet=self.packet();receipt=self.counter.receipt(json.loads(packet['body']))
        packet['body']=base64.b64encode(packet['body']).decode('ascii')
        return self.authority_request('execute',packet=packet,token_receipt=receipt,
            model=self.model,case_id=self.case,turn=1)

    def test_authority_lost_delivery_recovers_durable_reply_without_key_or_reinference(self):
        from unittest.mock import Mock
        original=self.key
        def reserved_key():
            self.assertEqual(self.ledger.summary()['reserved_calls'],3)
            self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
            return original()
        self.key=Mock(side_effect=reserved_key)
        report=self.authority(self.authority_packet())  # Pretend SSH loses this reply.
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        self.key.reset_mock();self.exchange.reset_mock()
        recovered=self.authority(self.authority_request('recover',expected_reserved_calls=3,
            model=self.model,case_id=self.case,turn=1))
        self.assertEqual(recovered,report)
        ack=self.authority_request('ack',expected_reserved_calls=3,model=self.model,case_id=self.case,turn=1,
            response_sha256=recovered['response_sha256'])
        self.authority(ack);self.authority(ack)
        self.key.assert_not_called();self.exchange.assert_not_called()
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],0)

    def test_authority_changed_context_anchor_or_extra_operation_blocks_before_send(self):
        cases=[self.authority_request(expected_reserved_calls=0),self.authority_request('shell'),
            self.authority_request(path='/different/journal')]
        altered=self.authority_packet();altered['initial_envelopes'][self.case]['request']['observations'][0]['text']='changed'
        cases.append(altered)
        for data in cases:
            with self.subTest(action=data['action']),self.assertRaises(ValueError):self.authority(data)
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_missing_resume_history_does_not_recreate_and_initialize_is_exclusive(self):
        self.ledger.path.unlink()
        with self.assertRaises(FileNotFoundError):self.authority(self.authority_request())
        self.assertFalse(self.ledger.path.exists())
        result=self.authority(self.authority_request('initialize',expected_reserved_calls=0))
        self.assertEqual(result['ledger']['reserved_calls'],0)
        with self.assertRaises(FileExistsError):self.authority(self.authority_request('initialize',expected_reserved_calls=0))
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_authority_receipt_tampering_wrong_ack_and_unknown_receipt_hold(self):
        report=self.authority(self.authority_packet())
        with self.assertRaises(ValueError):self.authority(self.authority_request('ack',expected_reserved_calls=3,
            model=self.model,case_id=self.case,turn=1,response_sha256='f'*64))
        with self.assertRaises(ValueError):self.ledger.recover_response(self.model,self.case,2)
        with self.ledger._connection() as db:db.execute("UPDATE response_store SET body=body||' '")
        with self.assertRaises(ValueError):self.ledger.recover_response(self.model,self.case,1)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        self.exchange.assert_called_once()


    def test_whole_frozen_request_crosses_real_http_formatter_and_broker_offline(self):
        from unittest.mock import Mock
        import advisor_groq
        payload=self.response();payload.pop('_fg_quota')
        body=json.dumps(payload).encode()
        response=b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body
        connection=Mock();connection.recv.side_effect=[response]
        self.broker=self.make_broker(exchange=advisor_groq.comparison_exchange)
        with patch.object(advisor_groq,'create_verified_connection',return_value=connection) as connect:
            result=self.execute()
        sent=connection.sendall.call_args.args[0];headers,actual=sent.split(b'\r\n\r\n',1)
        self.assertTrue(headers.startswith(b'POST /openai/v1/chat/completions HTTP/1.1\r\n'))
        self.assertIn(b'Host: api.groq.com\r\n',headers)
        self.assertIn(b'Content-Length: '+str(len(actual)).encode(),headers)
        self.assertEqual(actual,self.packet()['body'])
        self.assertNotIn(self.key.return_value.encode(),actual)
        self.assertNotIn(self.key.return_value,json.dumps(result))
        self.assertEqual(result['candidate']['status'],'abstain')
        self.assertEqual(result['usage']['total_tokens'],600)
        connect.assert_called_once();connection.close.assert_called_once()

    def test_http_permission_denial_is_sanitized_charged_and_never_replayed(self):
        from unittest.mock import Mock
        import advisor_groq
        key=self.key.return_value
        body=json.dumps({'error':{'code':'model_permission_blocked_project','message':key}}).encode()
        response=b'HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body
        connection=Mock();connection.recv.side_effect=[response]
        self.broker=self.make_broker(exchange=advisor_groq.comparison_exchange)
        with patch.object(advisor_groq,'create_verified_connection',return_value=connection) as connect:
            with self.assertRaises(ValueError) as caught:self.execute()
            self.assertNotIn(key,str(caught.exception));self.assertNotIn(key,json.dumps(caught.exception.diagnostic))
            with self.assertRaises(ValueError):self.execute()
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],1)
        connect.assert_called_once();connection.sendall.assert_called_once()


    def client_controller(self,remote):
        from hashlib import sha256
        self.counter.tokenizer_sha256=self.budget.O200K_RANKS_SHA256
        self.client=self.budget.ComparisonLedger(Path(self.temp.name)/'ci-controller.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        for index,model in enumerate(self.budget.MODELS):
            self.client.reserve(model,'calibration',1,sha256(model.encode()).hexdigest(),
                now=1+index*61,admitted=True,input_tokens=500)
            self.client.finish(model,'calibration',1,input_tokens=500,output_tokens=100)
        return self.budget.ComparisonController(self.client,manifest=self.manifest,initial_envelopes=self.envelopes,
            counter=self.counter,remote=remote,authorize=lambda model:self.proof,clock=lambda:self.now)

    def test_keyless_controller_uses_separate_durable_journals_and_exact_receipts(self):
        actions=[]
        def remote(data):
            actions.append(data['action']);return self.authority(data)
        controller=self.client_controller(remote)
        report=controller.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.assertEqual(actions,['execute','ack'])
        self.assertNotEqual(self.client.path,self.ledger.path)
        self.assertEqual(self.client.recover_response(self.model,self.case,1),report)
        for ledger in (self.client,self.ledger):
            self.assertEqual(ledger.summary()['reserved_calls'],3)
            self.assertEqual(ledger.summary()['unresolved_or_failed'],0)
        self.exchange.assert_called_once();self.key.assert_called_once()

    def test_lost_ssh_reply_recovers_instead_of_sending_again(self):
        actions=[]
        def remote(data):
            actions.append(data['action']);result=self.authority(data)
            if data['action']=='execute':raise ConnectionError('synthetic lost reply')
            return result
        controller=self.client_controller(remote);packet=self.packet()
        with self.assertRaises(ConnectionError):controller.execute(packet,model=self.model,case=self.case,turn=1)
        with self.assertRaises(ValueError):controller.execute(packet,model=self.model,case=self.case,turn=1)
        result=controller.recover(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(actions,['execute','recover','ack'])
        self.assertEqual(result['candidate']['status'],'abstain')
        self.exchange.assert_called_once();self.key.assert_called_once()
        self.assertEqual(self.client.summary()['unresolved_or_failed'],0)

    def test_lost_remote_ack_is_idempotently_recovered_without_inference(self):
        actions=[];lost=[False]
        def remote(data):
            actions.append(data['action']);result=self.authority(data)
            if data['action']=='ack' and not lost[0]:
                lost[0]=True;raise ConnectionError('synthetic lost ACK')
            return result
        controller=self.client_controller(remote);packet=self.packet()
        with self.assertRaises(ConnectionError):controller.execute(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.summary()['unresolved_or_failed'],1)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],0)
        controller.recover(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(actions,['execute','ack','recover','ack'])
        self.assertEqual(self.client.summary()['unresolved_or_failed'],0)
        self.exchange.assert_called_once();self.key.assert_called_once()

    def test_altered_remote_receipt_keeps_controller_held_and_is_recovered_from_authority(self):
        def remote(data):
            result=self.authority(data)
            if data['action']=='execute':result['usage']['completion_tokens']=True
            return result
        controller=self.client_controller(remote);packet=self.packet()
        with self.assertRaises(ValueError):controller.execute(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.summary()['unresolved_or_failed'],1)
        controller.recover(packet,model=self.model,case=self.case,turn=1)
        self.exchange.assert_called_once();self.key.assert_called_once()
        self.assertEqual(self.client.summary()['unresolved_or_failed'],0)


    def test_existing_loop_investigates_through_controller_authority_and_both_journals(self):
        from repair_investigation_loop import InvestigationLoop,Evaluation
        public,_,_=self.corpus.load()
        fixture=next(e['fixture'] for e in public['cases'] if e['id']==self.case)
        request=self.corpus.request_for_fixture(fixture);source=request.sources[0]
        def response(*args):
            if self.exchange.call_count==1:
                self.candidate={'status':'needs_probe','hypotheses':[{'summary':'Synthetic boundary investigation.',
                    'evidence_ids':['source_0']}],'requested_probes':['inspect-boundary'],'patches':[]}
            else:
                self.candidate={'status':'proposed_patch','hypotheses':[{'summary':'Synthetic controller contract.',
                    'evidence_ids':['probe_1']}],'requested_probes':[],
                    'patches':[{'path':source.path,'original_sha256':source.sha256,
                        'replacement':source.content+'\n# synthetic controller contract\n'}]}
            return self.response()
        self.exchange.side_effect=response
        controller=self.client_controller(self.authority);turn=[0]
        def reviewed(req):
            turn[0]+=1;return controller.reviewed_response(req,model=self.model,turn=turn[0])
        def probe(req):self.now+=61;return Evaluation(False,1,('boundary-result',))
        loop=InvestigationLoop(None,reviewed_exchange=reviewed,reproduce=lambda req:Evaluation(False,1,('public-result',)),
            probes={p:probe for p in request.probes},evaluate_candidate=lambda *a:Evaluation(True,2),
            independent_acceptance=lambda *a:Evaluation(True,3),authorize=lambda req:True,
            max_model_calls=3,max_probe_calls=2,max_seconds=240,clock=lambda:self.now)
        result=loop.run(request)
        self.assertEqual(result['status'],'accepted-proposal');self.assertEqual(result['model_calls'],2)
        self.assertEqual(result['candidate_evaluations'],1);self.assertFalse(result['fresh_inference_performed'])
        for journal in (self.client,self.ledger):
            self.assertEqual(journal.summary()['reserved_calls'],4)
            self.assertEqual(journal.summary()['unresolved_or_failed'],0)
            for step in (1,2):self.assertEqual(journal.recover_response(self.model,self.case,step)['turn'],step)


    def test_controller_paces_next_case_with_bounded_revocation_checks(self):
        controller=self.client_controller(self.authority)
        controller.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.now+=1;self.case='database-2';waits=[]
        def pause(seconds):waits.append(seconds);self.now+=seconds
        controller.pause=pause
        controller.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.assertEqual(sum(waits),60);self.assertTrue(all(0<x<=1 for x in waits))
        self.assertEqual(self.exchange.call_count,2)
        self.assertEqual(self.client.summary()['unresolved_or_failed'],0)

    def test_revocation_during_pacing_holds_before_new_intent_or_send(self):
        controller=self.client_controller(self.authority)
        controller.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.now+=1;self.case='database-2'
        def pause(seconds):self.now+=seconds;self.proof['oracle_inference_approved']=False
        controller.pause=pause
        with self.assertRaises(ValueError):controller.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.summary()['reserved_calls'],3)
        self.exchange.assert_called_once()


    def test_transport_metrics_are_locally_measured_and_do_not_claim_provider_model_ram(self):
        from types import SimpleNamespace
        response=self.response();response['system_fingerprint']='fp_0123456789ab'
        response['execution_metrics']={'transport_round_trip_seconds':999,'provider_model_peak_rss_bytes':123}
        self.exchange.side_effect=None;self.exchange.return_value=response
        with patch('time.monotonic',side_effect=[10,10.125]),patch('platform.system',return_value='Linux'),\
                patch('resource.getrusage',return_value=SimpleNamespace(ru_maxrss=2048)):
            report=self.execute()
        metrics=report['execution_metrics']
        self.assertEqual(metrics['transport_round_trip_seconds'],0.125)
        self.assertEqual(metrics['broker_peak_rss_bytes'],2048*1024)
        self.assertIsNone(metrics['provider_model_peak_rss_bytes'])
        self.assertEqual(metrics['system_fingerprint'],'fp_0123456789ab')
        self.assertEqual(metrics['resource_scope'],'broker-process-only-model-host-not-observable')

    def test_credential_like_fingerprint_is_not_retained(self):
        response=self.response();response['system_fingerprint']='fp_'+self.key.return_value
        self.exchange.side_effect=None;self.exchange.return_value=response
        report=self.execute()
        self.assertIsNone(report['execution_metrics']['system_fingerprint'])
        self.assertNotIn(self.key.return_value,json.dumps(report))

    def test_known_protocol_failure_keeps_timing_and_usage_as_failure_evidence(self):
        response=self.response();response['choices'][0]['message']['content']='invalid synthetic JSON'
        self.exchange.side_effect=None;self.exchange.return_value=response
        with patch('time.monotonic',side_effect=[20,20.5]):report=self.execute()
        self.assertEqual(report['outcome'],'protocol-error')
        self.assertEqual(report['execution_metrics']['transport_round_trip_seconds'],0.5)
        self.assertEqual(report['usage']['total_tokens'],600)
        self.ledger.retain_response(report)
        self.assertEqual(self.ledger.recover_response(self.model,self.case,1),report)

    def test_forged_metrics_are_rejected_by_independent_controller_validation(self):
        controller=self.client_controller(self.authority)
        packet=self.packet();request,_=controller.inspector._packet(packet,self.model,self.case)
        report=self.execute()
        for field,value in [('transport_round_trip_seconds',True),('transport_round_trip_seconds',float('nan')),
                            ('broker_peak_rss_bytes',True),('provider_model_peak_rss_bytes',123),
                            ('system_fingerprint','fp_'+self.key.return_value)]:
            altered=copy.deepcopy(report);altered['execution_metrics'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                controller._validated_receipt(altered,packet,request,self.model,self.case,1)
        self.assertEqual(self.client.summary()['reserved_calls'],2)

    def test_incomplete_authority_ack_preserves_local_hold_until_keyless_recovery(self):
        corrupted=[False]
        def remote(data):
            result=self.authority(data)
            if data['action']=='ack' and not corrupted[0]:
                corrupted[0]=True;result['ledger']['unresolved_or_failed']=1
            return result
        controller=self.client_controller(remote);packet=self.packet()
        with self.assertRaisesRegex(ValueError,'acknowledgment uncertain'):
            controller.execute(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.summary()['unresolved_or_failed'],1)
        self.assertEqual(self.ledger.summary()['unresolved_or_failed'],0)
        controller.recover(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.summary()['unresolved_or_failed'],0)
        self.exchange.assert_called_once();self.key.assert_called_once()


    def test_boolean_numeric_ack_fields_do_not_clear_an_uncertain_controller(self):
        corruptions=[lambda r:r.update(inference_calls_this_operation=False),
            lambda r:r['ledger'].update(network_authority=0)]
        def remote(data):
            result=self.authority(data)
            if data['action']=='ack' and corruptions:corruptions.pop(0)(result)
            return result
        controller=self.client_controller(remote);packet=self.packet()
        with self.assertRaises(ValueError):controller.execute(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.summary()['unresolved_or_failed'],1)
        with self.assertRaises(ValueError):controller.recover(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.summary()['unresolved_or_failed'],1)
        controller.recover(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.summary()['unresolved_or_failed'],0)
        self.exchange.assert_called_once();self.key.assert_called_once()


    def reservation_mode(self):
        self.counter=self.budget.ConservativeInputReservation(owner_approved=True)
        self.proof.update(reservation_accounting_approved=True,accounting_policy_sha256=self.budget.RESERVATION_POLICY_SHA256)
        self.broker=self.make_broker()

    def test_reserved_packet_is_not_labeled_as_counted_and_actual_usage_is_reconciled(self):
        self.reservation_mode();packet=self.packet()
        self.assertIsNone(packet['input_tokens']);self.assertEqual(packet['input_token_reservation'],3000)
        report=self.execute(packet)
        self.assertEqual(report['usage']['prompt_tokens'],500)
        self.assertEqual(report['token_accounting']['method'],self.budget.RESERVATION_ACCOUNTING)
        self.assertIsNone(report['token_accounting']['preflight_input_tokens'])
        self.assertEqual(report['token_accounting']['unused_token_reservation'],6496)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],1200+7096)
        self.broker.acknowledge(report)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],1800)
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)

    def test_reservation_requires_owner_policy_and_all_existing_account_gates(self):
        with self.assertRaises(ValueError):self.budget.ConservativeInputReservation()
        self.reservation_mode();packet=self.packet()
        for field,value in [('reservation_accounting_approved',False),('accounting_policy_sha256','f'*64),
                            ('model_permissions_confirmed',False),('remaining_quotas_confirmed',False)]:
            old=self.proof[field];self.proof[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.execute(packet)
            self.proof[field]=old
        self.assertEqual(self.ledger.summary()['reserved_calls'],2)
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_reservation_receipt_binds_whole_packet_and_policy_without_a_renderer(self):
        self.reservation_mode();payload=json.loads(self.packet()['body']);receipt=self.counter.receipt(payload)
        server=self.budget.ConservativeInputReservation(owner_approved=True,receipt=receipt,trusted_channel=True)
        self.assertEqual(server(payload),3000)
        self.assertNotIn('renderer_sha256',receipt)
        altered=copy.deepcopy(payload);altered['model']=self.budget.MODELS[1]
        with self.assertRaises(ValueError):server(altered)
        for changed in ({**receipt,'reserved_input_tokens':True},{**receipt,'policy_sha256':'f'*64}):
            with self.assertRaises(ValueError):self.budget.ConservativeInputReservation(
                owner_approved=True,receipt=changed,trusted_channel=True)

    def test_reservation_overflow_stops_keeps_actual_observation_and_never_refunds_attempt(self):
        self.reservation_mode();response=self.response()
        response['usage'].update(prompt_tokens=3001,completion_tokens=4096,total_tokens=7097,
            completion_tokens_details={'reasoning_tokens':80})
        self.exchange.side_effect=None;self.exchange.return_value=response
        with self.assertRaises(ValueError) as caught:self.execute()
        self.assertEqual(caught.exception.diagnostic['observed_prompt_tokens'],3001)
        self.assertEqual(caught.exception.diagnostic['reserved_input_tokens'],3000)
        self.assertFalse(caught.exception.diagnostic['preflight_provider_count_verified'])
        summary=self.ledger.accounting_summary(now=self.now)
        self.assertEqual(summary['rolling_token_charge'],1200+7097)
        self.assertEqual(summary['attempts_consumed'],3)
        with self.assertRaises(ValueError):self.execute()
        self.exchange.assert_called_once()

    def test_missing_usage_keeps_full_reservation_and_global_hold(self):
        self.reservation_mode();response=self.response();response.pop('usage')
        self.exchange.side_effect=None;self.exchange.return_value=response
        with self.assertRaises(ValueError):self.execute()
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],1200+7096)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['pending_or_failed_attempts'],1)
        with self.assertRaises(ValueError):self.execute()
        self.exchange.assert_called_once()

    def test_reservation_controller_and_authority_reconcile_after_lost_ack(self):
        self.reservation_mode();lost=[False]
        def remote(data):
            result=self.authority(data)
            if data['action']=='ack' and not lost[0]:lost[0]=True;raise ConnectionError('synthetic ACK lost')
            return result
        controller=self.client_controller(remote);packet=self.packet()
        with self.assertRaises(ConnectionError):controller.execute(packet,model=self.model,case=self.case,turn=1)
        self.assertEqual(self.client.accounting_summary(now=self.now)['rolling_token_charge'],1200+7096)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],1800)
        controller.recover(packet,model=self.model,case=self.case,turn=1)
        for ledger in (self.client,self.ledger):
            self.assertEqual(ledger.accounting_summary(now=self.now)['rolling_token_charge'],1800)
            self.assertEqual(ledger.summary()['reserved_calls'],3)
        self.exchange.assert_called_once();self.key.assert_called_once()

    def test_two_calibrations_can_bootstrap_reservation_without_guessing_provider_count(self):
        import ast
        self.reservation_mode()
        self.ledger=self.budget.ComparisonLedger(Path(self.temp.name)/'fresh-reservation.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        self.broker=self.make_broker()
        with self.assertRaises(ValueError):self.execute()
        for model in self.budget.MODELS:
            self.model=model;self.proof['model']=model
            packet=self.broker.calibration_packet(model)
            raw=json.loads(json.loads(packet['body'])['messages'][1]['content'])
            ast.parse(raw['sources'][0]['content'])
            self.assertEqual(raw['available_probes'],{});self.assertIsNone(packet['input_tokens'])
            report=self.broker.execute(packet,model=model,case='calibration',turn=1)
            self.assertEqual(report['candidate']['status'],'abstain')
            self.assertEqual(report['usage']['prompt_tokens'],500)
            self.broker.acknowledge(report);self.now+=61
        self.assertEqual(self.ledger.summary()['reserved_calls'],2)
        self.execute()
        self.assertEqual(self.ledger.summary()['reserved_calls'],3)


    def test_reservation_known_protocol_failure_is_scored_and_reconciled_without_retry(self):
        self.reservation_mode();response=self.response();response['choices'][0]['message']['content']='invalid JSON'
        self.exchange.side_effect=None;self.exchange.return_value=response
        controller=self.client_controller(self.authority)
        report=controller.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.assertEqual(report['outcome'],'protocol-error');self.assertIsNone(report['candidate'])
        self.assertEqual(report['token_accounting']['actual_input_tokens'],500)
        for ledger in (self.client,self.ledger):
            self.assertEqual(ledger.accounting_summary(now=self.now)['rolling_token_charge'],1800)
            self.assertEqual(ledger.summary()['reserved_calls'],3)
        self.exchange.assert_called_once()

    def test_reservation_calibration_failure_keeps_full_charge_and_stops_case_exposure(self):
        self.reservation_mode()
        self.ledger=self.budget.ComparisonLedger(Path(self.temp.name)/'failed-calibration.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        self.broker=self.make_broker()
        response=self.response();response['choices'][0]['message']['content']='invalid JSON'
        self.exchange.side_effect=None;self.exchange.return_value=response
        with self.assertRaises(ValueError):self.broker.execute(self.broker.calibration_packet(self.model),
            model=self.model,case='calibration',turn=1)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['rolling_token_charge'],7096)
        self.assertEqual(self.ledger.accounting_summary(now=self.now)['known_provider_tokens'],600)
        self.assertEqual(self.ledger.summary()['reserved_calls'],1)
        with self.assertRaises(ValueError):self.execute()
        self.exchange.assert_called_once()



class TwoCallQualificationTests(unittest.TestCase):
    make_broker=ComparisonBrokerTests.make_broker
    response=ComparisonBrokerTests.response
    packet=ComparisonBrokerTests.packet
    def setUp(self):
        ComparisonBrokerTests.setUp(self)
        self.proof.update(qualification_only_approved=True,
            approval_scope='gpt-oss-two-qualification-calls-within-182',
            model_permissions_confirmed=False,remaining_quotas_confirmed=False)

    def test_qualification_never_admits_corpus_or_unspecified_case(self):
        for case in (None,'database-1','calibration-other'):
            with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,case=case)
        self.key.assert_not_called()

    def test_qualification_accepts_only_explicit_slot_without_claiming_remaining_quota(self):
        for name in ('requests_remaining','tokens_remaining_minute','tokens_remaining_day'):
            self.proof.pop(name,None)
        self.broker._admit(self.model,self.now,case='calibration')
        with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,2,case='calibration')
        self.assertFalse(self.proof['remaining_quotas_confirmed'])

    def test_qualification_still_requires_owner_free_security_expiry_and_accounting(self):
        for field in ('qualification_only_approved','free_plan_confirmed','oracle_inference_approved',
                      'synthetic_only','tokenizer_verified','oracle_context_verified'):
            before=self.proof[field];self.proof[field]=False
            with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,case='calibration')
            self.proof[field]=before
        self.proof['expires_at']=self.now-1
        with self.assertRaises(ValueError):self.broker._admit(self.model,self.now,case='calibration')
        self.key.assert_not_called();self.exchange.assert_not_called()

    def test_qualification_reserves_once_and_cannot_replay_or_expand(self):
        from hashlib import sha256
        ledger=self.budget.ComparisonLedger(Path(self.temp.name)/'qualification.sqlite',
            manifest_sha256=self.ledger.manifest,initialize=True)
        broker=self.budget.ComparisonBroker(ledger,manifest=self.manifest,initial_envelopes=self.envelopes,
            counter=self.counter,key_provider=self.key,exchange=self.exchange,
            authorize=lambda model:copy.deepcopy(self.proof),clock=lambda:self.now)
        packet=broker.calibration_packet(self.model)
        report=broker.execute(packet,model=self.model,case='calibration',turn=1)
        broker.acknowledge(report)
        with self.assertRaises(ValueError):broker.execute(packet,model=self.model,case='calibration',turn=1)
        with self.assertRaises(ValueError):broker.execute(self.packet(),model=self.model,case=self.case,turn=1)
        self.assertEqual(ledger.summary()['reserved_calls'],1)
        self.exchange.assert_called_once()

    # Inherited normal-contest tests are exercised by ComparisonBrokerTests;
    # their full-contest proofs intentionally do not describe this exception.

class OfflineTokenizerAcquisitionGuards(unittest.TestCase):
    def test_missing_table_never_triggers_network_or_package_acquisition(self):
        import tempfile
        import socket
        budget=module('budget')
        with tempfile.TemporaryDirectory() as root,patch.object(socket,'create_connection') as network:
            with self.assertRaises(FileNotFoundError):budget.offline_harmony_encoder(Path(root)/'absent')
            network.assert_not_called()

    def test_wrong_hash_symlink_or_directory_refused_before_package_import(self):
        import tempfile
        import importlib.metadata
        budget=module('budget')
        with tempfile.TemporaryDirectory() as root,patch.object(importlib.metadata,'version') as version:
            path=Path(root)/'not-official-ranks';path.write_text('synthetic-data-only')
            with self.assertRaises(ValueError):budget.offline_harmony_encoder(path)
            link=Path(root)/'link';link.symlink_to(path)
            with self.assertRaises(OSError):budget.offline_harmony_encoder(link)
            with self.assertRaises((ValueError,OSError)):budget.offline_harmony_encoder(Path(root))
            version.assert_not_called()




















class ApprovedTokenizerAcquisitionGuards(unittest.TestCase):
    def test_acquisition_refuses_local_runtime_before_network_or_writes(self):
        import os,socket,tempfile
        with tempfile.TemporaryDirectory() as parent:
            target=Path(parent)/'never-created'
            with patch.dict(os.environ,{},clear=True),patch.object(socket,'socket',side_effect=AssertionError('network')):
                with self.assertRaisesRegex(ValueError,'free CI required'):
                    module('budget').acquire_approved_tokenizer(target)
            self.assertFalse(target.exists())

    def test_acquisition_refuses_other_branch_repository_and_absent_owner_scope(self):
        import os,platform,sys,tempfile
        env={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'Ciobanu87/filip-guard',
            'GITHUB_REF':'refs/heads/filip-guard-development',
            'FG_TOKENIZER_ACQUISITION_APPROVED':'three-pinned-artifacts-ci-only'}
        for key,value in [('GITHUB_REF','refs/heads/main'),('GITHUB_REPOSITORY','other/repo'),
                          ('FG_TOKENIZER_ACQUISITION_APPROVED','')]:
            with self.subTest(key=key),tempfile.TemporaryDirectory() as parent:
                target=Path(parent)/'never-created'
                with patch.dict(os.environ,{**env,key:value},clear=True),patch.object(sys,'version_info',(3,11)),\
                        patch.object(platform,'system',return_value='Linux'),patch.object(platform,'machine',return_value='x86_64'):
                    with self.assertRaisesRegex(ValueError,'free CI required'):
                        module('budget').acquire_approved_tokenizer(target)
                self.assertFalse(target.exists())


if __name__=='__main__':unittest.main()
