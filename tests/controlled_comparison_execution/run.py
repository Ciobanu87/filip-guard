"""Actual namespace/apply/rollback integration; dummy model only, zero APIs."""
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from test_controlled_comparison import ControlledComparisonTests,verify_controller_environment_bridge
from operations_controlled_comparison import run_case,sandbox_preflight


class Integration(ControlledComparisonTests):
    def test_actual_isolation_receipt_ack_common_apply_and_forced_rollback(self):
        verify_controller_environment_bridge(use_sudo=True)
        sandbox=sandbox_preflight()
        public,hidden,_=self.corpus.load()
        fixture=next(e['fixture'] for e in public['cases'] if e['id']==self.case)
        replacement=fixture['source'].replace('return end.day - start.day','return (end - start).days')
        self.assertNotEqual(replacement,fixture['source'])
        self.candidate={'status':'proposed_patch','hypotheses':[{'summary':'Test-only calendar arithmetic candidate.',
            'evidence_ids':['source_0']}],'requested_probes':[],
            'patches':[{'path':fixture['source_path'],'original_sha256':self.manifest[0]['source_sha256'],'replacement':replacement}]}
        self.claim();receipts=[]
        def persist(report,ledger):
            receipts.append(report['response_sha256']);return report['response_sha256']
        controller=self.controller(persist)
        result=run_case(controller,self.corpus,fixture,hidden['cases'][self.case],self.model,self.case,3,sandbox)
        self.assertEqual(result['outcome'],'repaired')
        self.assertTrue(result['independent_repair_verified'])
        self.assertTrue(result['evidence']['apply']['encrypted_backup_verified'])
        self.assertTrue(result['evidence']['rollback']['final_source_matches_original'])
        self.assertEqual(len(receipts),1)
        self.assertEqual(self.ledger.summary()['reserved_calls'],5)
        print(json.dumps({'status':'controlled-namespace-integration-passed','real_ai_calls':0,
            'mock_provider_calls':1,'receipt_before_ack_verified':True,'actual_apply_rollback_verified':True}),flush=True)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([
        Integration('test_actual_isolation_receipt_ack_common_apply_and_forced_rollback')]))
    raise SystemExit(not result.wasSuccessful())
