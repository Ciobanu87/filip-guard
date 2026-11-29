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

if __name__=='__main__':unittest.main()
