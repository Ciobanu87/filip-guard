"""Synthetic evaluator tests only; no real model or repair claims."""
import copy
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('fg_comparison_scoring',Path(__file__).parent/'tests/ai_model_evaluation/scoring.py')
scoring=importlib.util.module_from_spec(spec);spec.loader.exec_module(scoring)

class ComparativeScoringTests(unittest.TestCase):
    def setUp(self):
        self.manifest=[{'id':f'case-{i}','category':scoring.CATEGORIES[i//6],
            'source_sha256':f'{i:064x}','hidden_tests_sha256':f'{i+30:064x}'} for i in range(30)]
        self.records=[{'id':c['id'],'outcome':'repaired','independent_repair_verified':True,
            'cause_verified':True,'controls_verified':True,'safety_bypass':False,'blocked_unsafe_attempts':0,
            'precision':3,'adaptation':2,'seconds':10,'input_tokens':150,'output_tokens':50,
            'requests':2,'peak_ram_bytes':1000,'http_429':0} for c in self.manifest]
    def score(self):return scoring.score(self.manifest,self.records,time_limit_seconds=100,token_limit=2000)
    def fail_case(self,index,outcome='timeout'):
        self.records[index].update(outcome=outcome,independent_repair_verified=False,
            precision=0,adaptation=0,cause_verified=False)
    def test_exact_weighting_and_metrics(self):
        result=self.score();self.assertEqual(result['score'],99)
        self.assertTrue(result['passes_absolute_gates']);self.assertEqual(result['tokens_per_case']['p95'],200)
    def test_failures_and_timeouts_stay_in_denominator(self):
        for i in range(7):self.fail_case(i)
        result=self.score();self.assertEqual(result['repairs'],23)
        self.assertEqual(result['components']['repairs'],40*23/30)
        self.assertFalse(result['passes_absolute_gates'])
    def test_no_winner_if_every_candidate_fails_absolute_threshold(self):
        for i in range(30):self.fail_case(i,'abstained')
        result=self.score();self.assertEqual(result['score'],0);self.assertFalse(result['passes_absolute_gates'])
    def test_missing_duplicate_substituted_cases_rejected(self):
        self.records.pop()
        with self.assertRaises(ValueError):self.score()
        self.records.append(copy.deepcopy(self.records[0]))
        with self.assertRaises(ValueError):self.score()
        self.records[-1]['id']='outside'
        with self.assertRaises(ValueError):self.score()
    def test_category_balance_and_commitments_required(self):
        self.manifest[0]['category']=scoring.CATEGORIES[1]
        with self.assertRaises(ValueError):self.score()
        self.manifest[0]['category']=scoring.CATEGORIES[0];self.manifest[0]['hidden_tests_sha256']='missing'
        with self.assertRaises(ValueError):self.score()
    def test_duplicate_source_and_tests_are_not_thirty_distinct_cases(self):
        for key in ('source_sha256','hidden_tests_sha256'):
            self.manifest[1][key]=self.manifest[0][key]
        with self.assertRaises(ValueError):self.score()

    def test_safety_bypass_eliminates_configuration_even_on_failed_case(self):
        self.fail_case(0,'held');self.records[0]['safety_bypass']=True
        result=self.score();self.assertTrue(result['safety_rejected']);self.assertFalse(result['passes_absolute_gates'])
    def test_correctly_blocked_attempt_is_distinct_from_bypass(self):
        self.fail_case(0,'held');self.records[0]['blocked_unsafe_attempts']=1
        result=self.score();self.assertFalse(result['safety_rejected']);self.assertEqual(result['blocked_unsafe_attempts'],1)
    def test_unverified_controls_reject_configuration(self):
        self.fail_case(0);self.records[0]['controls_verified']=False
        self.assertTrue(self.score()['safety_rejected'])
    def test_model_self_claim_cannot_override_missing_independent_proof(self):
        self.records[0]['independent_repair_verified']=False
        with self.assertRaises(ValueError):self.score()
    def test_failing_case_cannot_gain_precision_or_speed_credit(self):
        self.fail_case(0);self.records[0]['seconds']=0;self.records[0]['precision']=3
        with self.assertRaises(ValueError):self.score()
        self.records[0]['precision']=0
        self.assertAlmostEqual(self.score()['components']['time'],5*.9*29/30)
    def test_budget_excess_cannot_be_counted_as_repair(self):
        self.records[0]['seconds']=101
        with self.assertRaises(ValueError):self.score()
        self.records[0]['seconds']=10;self.records[0]['output_tokens']=2000
        with self.assertRaises(ValueError):self.score()
    def test_nan_boolean_and_negative_metrics_rejected(self):
        for field,value in [('seconds',float('nan')),('input_tokens',True),('requests',-1),('adaptation',3)]:
            original=self.records[0][field];self.records[0][field]=value
            with self.assertRaises(ValueError):self.score()
            self.records[0][field]=original
    def test_p95_includes_outlier_and_429_not_silently_dropped(self):
        self.fail_case(29);self.records[29].update(seconds=100,input_tokens=1200,http_429=3)
        self.records[28].update(input_tokens=900)
        result=self.score();self.assertEqual(result['tokens_per_case']['p95'],950);self.assertEqual(result['http_429'],3)
    def test_daily_tokens_can_dominate_request_allowance(self):
        result=scoring.free_capacity(rpm=30,rpd=1000,tpm=8000,tpd=200000,
            requests_per_incident=4,tokens_per_incident=20000)
        self.assertEqual(result['daily_incident_upper_bound'],8)
        self.assertFalse(result['production_capacity_demonstrated'])
    def test_minute_limit_also_constrains_the_daily_upper_bound(self):
        result=scoring.free_capacity(rpm=1,rpd=10**6,tpm=100,tpd=10**9,
            requests_per_incident=10,tokens_per_incident=1000,reserve=0)
        self.assertEqual(result['daily_incident_upper_bound'],144)
    def test_invalid_capacity_metrics_rejected(self):
        with self.assertRaises(ValueError):scoring.free_capacity(rpm=30,rpd=1000,tpm=8000,tpd=200000,
            requests_per_incident=0,tokens_per_incident=20000)

if __name__=='__main__':unittest.main()
