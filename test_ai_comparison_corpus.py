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
            if index and index%22==0:
                with self.assertRaises(ValueError):self.reserve(model=model,case=case,turn=turn,now=now)
                now+=86400
            self.reserve(model=model,case=case,turn=turn,now=now)
            self.finish(model=model,case=case,turn=turn)
            now+=61
        ledger=self.budget.ComparisonLedger(self.path,manifest_sha256='a'*64)
        self.assertEqual(ledger.summary()['reserved_calls'],182)
        self.assertEqual(ledger.summary()['reserved_tokens'],1291472)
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


if __name__=='__main__':unittest.main()
