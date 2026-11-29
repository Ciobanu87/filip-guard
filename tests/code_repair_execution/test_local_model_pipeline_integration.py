"""Actual namespace/apply tests with explicitly mocked model generation."""
import unittest
from unittest.mock import patch
import test_local_model_repair_validation as contract
from advisor_provider import OllamaProvider
from local_model_repair_validation import run_case

class LocalModelPipelineIntegration(unittest.TestCase):
    def setup_contract(self):
        test=contract.LocalValidationTests();test.setUp();self.addCleanup(test.doCleanups)
        return test
    def test_mocked_model_candidate_runs_real_isolated_checks_and_common_application(self):
        test=self.setup_contract()
        with patch.object(OllamaProvider,'generate',return_value=test.response()):
            result=run_case(test.fixture,test.hidden,test.ledger,local_inference_authorized=True,
                approve_disposable_repair=True)
        self.assertEqual(result['status'],'applied')
        self.assertTrue(result['encrypted_backup_verified']);self.assertTrue(result['independent_followup_passed'])
    def test_caller_mutation_cannot_change_frozen_source_or_independent_oracle(self):
        test=self.setup_contract();response=test.response()
        def model(*args,**kwargs):
            test.fixture['source']='def compute(value):\n return 500\n'
            test.hidden[:]=[{'args':[0],'expected':500}]
            return response
        with patch.object(OllamaProvider,'generate',side_effect=model):
            result=run_case(test.fixture,test.hidden,test.ledger,local_inference_authorized=True,
                approve_disposable_repair=True)
        self.assertEqual(result['status'],'applied');self.assertTrue(result['independent_followup_passed'])

    def test_public_only_overfit_cannot_reach_application(self):
        test=self.setup_contract();response=test.response()
        response['patches'][0]['replacement']='def compute(value):\n return 4\n'
        with patch.object(OllamaProvider,'generate',return_value=response):
            result=run_case(test.fixture,test.hidden,test.ledger,local_inference_authorized=True,
                approve_disposable_repair=True)
        self.assertEqual(result['status'],'held');self.assertFalse(result['changes_applied'])
        self.assertEqual(result['reason'],'independent-acceptance-failed')

if __name__=='__main__':unittest.main()
