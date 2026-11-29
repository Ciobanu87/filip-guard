"""Control tests, explicitly mocked local model; not inference evidence."""
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from advisor_provider import OllamaProvider
from contextual_advisor import ContextualAdvisor
from local_model_repair_validation import run_case,measured_profile
from maintenance_benchmark import investigation_request
from code_investigator import SourceFile

class LocalValidationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.ledger=self.root/'ledger.sqlite';ContextualAdvisor(self.ledger,OllamaProvider('qwen3:0.6b'))
        with sqlite3.connect(self.ledger) as db:db.execute('CREATE TABLE advisor_budget(day INTEGER PRIMARY KEY,calls INTEGER NOT NULL)')
        self.fixture={'id':'synthetic-case','runtime':'python','source_path':'site_logic.py',
            'source':'def compute(value):\n return value-1\n','function':'compute',
            'operator_contract':'Return value plus one without mutation.',
            'public_calls':[{'args':[3],'expected':4}],'settings_sha256':'a'*64,
            'required_lab_profile':measured_profile('a'*64)}
        self.hidden=[{'args':[0],'expected':1},{'args':[-2],'expected':-1}]
    def response(self):
        return {'status':'proposed_patch','hypotheses':[{'summary':'The arithmetic direction contradicts the contract.',
            'evidence_ids':['source_0','contract_1']}],'requested_probes':[],
            'patches':[{'path':'site_logic.py','original_sha256':SourceFile('site_logic.py',self.fixture['source']).sha256,
                'replacement':'def compute(value):\n return value+1\n'}]}
    def test_default_never_contacts_model_or_requires_reading_ledger(self):
        with patch.object(OllamaProvider,'generate') as model:
            result=run_case({},[],self.root/'missing.sqlite')
        model.assert_not_called();self.assertEqual(result['reason'],'local-inference-not-authorized')
    def test_profile_mismatch_stops_before_model_or_sandbox(self):
        self.fixture['required_lab_profile']='b'*64
        with patch.object(OllamaProvider,'generate') as model:
            result=run_case(self.fixture,self.hidden,self.ledger,local_inference_authorized=True)
        model.assert_not_called();self.assertEqual(result['reason'],'lab-profile-mismatch')
    def test_unavailable_reproduction_never_spends_model_budget(self):
        with patch('local_model_repair_validation.evaluate_calls',return_value={'available':False,'tests':0}),patch.object(OllamaProvider,'generate') as model:
            result=run_case(self.fixture,self.hidden,self.ledger,local_inference_authorized=True)
        model.assert_not_called();self.assertEqual(result['status'],'held')
    def test_mocked_candidate_cannot_apply_without_separate_disposable_approval(self):
        checks={'available':True,'tests':1,'failed_checks':[],'passed':True}
        with patch('local_model_repair_validation.evaluate_calls',side_effect=[{**checks,'passed':False,'failed_checks':['public-mismatch']},checks,checks]),patch.object(OllamaProvider,'generate',return_value=self.response()):
            result=run_case(self.fixture,self.hidden,self.ledger,local_inference_authorized=True)
        self.assertEqual(result['status'],'approval-required');self.assertFalse(result['changes_applied'])

if __name__=='__main__':unittest.main()
