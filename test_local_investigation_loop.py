"""Local admission/control tests use a mocked model, not real inference evidence."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from advisor_provider import OllamaProvider
from contextual_advisor import ContextualAdvisor
from code_investigator import LocalInvestigationAdmission, InvestigationHeld
from repair_investigation_loop import InvestigationLoop,Evaluation
from test_repair_investigation_loop import request,candidate,need_probe

class LocalLoopTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)/'shared.sqlite'
        self.provider=OllamaProvider('qwen3:0.6b');self.now=100;self.allowed=True
        ContextualAdvisor(self.path,self.provider)
        with sqlite3.connect(self.path) as db:db.execute('CREATE TABLE advisor_budget(day INTEGER PRIMARY KEY,calls INTEGER NOT NULL)')
        self.scope='a'*32+':'+'b'*32
    def admission(self,limit=8):
        return LocalInvestigationAdmission(self.path,provider=self.provider,scope=lambda:self.scope,
            authorize=lambda:self.allowed,daily_calls=limit,clock=lambda:self.now)
    def loop(self,admit):
        return InvestigationLoop(self.provider,local_inference_authorized=True,call_admission=admit,
            lab_profile=lambda req:'a'*64,
            authorize=lambda req:self.allowed,reproduce=lambda req:Evaluation(False,1,('mismatch',)),
            probes={'reproduce':lambda req:Evaluation(False,1,('mismatch',))},
            evaluate_candidate=lambda req,patches:Evaluation(True,2),
            independent_acceptance=lambda req,patches:Evaluation(True,3))
    def test_authorized_loop_uses_existing_investigator_without_write_authority(self):
        with patch.object(self.provider,'generate',return_value=candidate()) as model:
            result=self.loop(self.admission()).run(request())
        self.assertEqual(result['status'],'accepted-proposal');self.assertEqual(model.call_count,1)
        self.assertTrue(result['fresh_inference_performed']);self.assertFalse(result['changes_applied'])
        self.assertFalse(result['autonomous_repair_demonstrated'])
    def test_probe_then_candidate_share_budget_without_replaying_prior_request(self):
        with patch.object(self.provider,'generate',side_effect=[need_probe(),candidate()]):
            result=self.loop(self.admission()).run(request())
        self.assertEqual(result['status'],'accepted-proposal')
        self.assertEqual(result['model_calls'],2)
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT calls FROM advisor_budget').fetchone()[0],2)

    def test_uncertain_attempt_is_not_retried_after_restart_or_ttl(self):
        with patch.object(self.provider,'generate',side_effect=TimeoutError()) as model:
            self.loop(self.admission()).run(request());self.now=1000
            result=self.loop(self.admission()).run(request())
        self.assertEqual(model.call_count,1);self.assertEqual(result['status'],'held')
        with sqlite3.connect(self.path) as db:self.assertEqual(db.execute('SELECT calls FROM advisor_budget').fetchone()[0],1)
    def test_concurrent_duplicate_reserves_once(self):
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:self.admission()('a'*64),range(2)))
        self.assertEqual(sorted(results),[False,True])
    def test_limit_and_authorization_stop_before_model(self):
        admit=self.admission(1);self.assertTrue(admit('0'*64));self.now=200
        self.assertFalse(admit('1'*64));self.allowed=False
        with patch.object(self.provider,'generate') as model:self.loop(admit).run(request())
        model.assert_not_called()
    def test_completed_but_rejected_model_response_is_not_misreported_as_no_inference(self):
        response=candidate();response['requested_probes']=['reproduce']
        with patch.object(self.provider,'generate',return_value=response):
            result=self.loop(self.admission()).run(request())
        self.assertEqual(result['status'],'held');self.assertFalse(result['changes_applied'])
        self.assertTrue(result['fresh_inference_performed'])
        self.assertEqual(result['contract_failure_code'],'contradictory_disposition')

    def test_truthy_callback_cannot_bypass_shared_ledger_admission(self):
        with self.assertRaises(InvestigationHeld):self.loop(lambda digest:True)
        other=OllamaProvider('qwen3:0.6b')
        admitted=self.admission();admitted.provider=other
        with self.assertRaises(InvestigationHeld):self.loop(admitted)

    def test_missing_ledger_and_fake_real_provider_are_rejected(self):
        with self.assertRaises(ValueError):LocalInvestigationAdmission(self.path.parent/'missing.sqlite',provider=self.provider,scope=lambda:self.scope,authorize=lambda:True)
        with self.assertRaises(InvestigationHeld):InvestigationLoop(object(),local_inference_authorized=True,
            call_admission=lambda digest:True,reproduce=lambda r:None,probes={},evaluate_candidate=lambda *a:None,
            independent_acceptance=lambda *a:None,authorize=lambda r:True)

if __name__=='__main__':unittest.main()
