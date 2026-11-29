"""Metrics and source binding, without claiming runtime inference."""
import json
from pathlib import Path
import unittest
from code_investigator import validate_response
from maintenance_benchmark import investigation_request, summarize

class BenchmarkContracts(unittest.TestCase):
    def setUp(self):
        self.root=Path(__file__).parent/'tests'/'maintenance_100'
    def read(self,name):return json.loads((self.root/name).read_text())
    def test_eighteen_candidates_bind_only_supplied_source_and_public_contract(self):
        fixtures=self.read('fixtures.json')['fixtures']
        replies=self.read('generated_candidates.json')['responses']
        self.assertEqual(len(fixtures),18)
        for fixture in fixtures:
            reply=replies[fixture['id']]
            result=validate_response(investigation_request(fixture),reply['response'],request_sha256=reply['request_sha256'])
            self.assertEqual(result['status'],'proposed_patch')
    def test_empty_catalogue_execution_is_not_a_repair(self):
        summary=summarize(self.read('cases.json')['cases'],[])
        self.assertEqual(summary['not_executed'],100)
        self.assertEqual(summary['applied_verified'],0)
        self.assertIsNone(summary['autonomous_model_repair_rate'])
    def test_duplicate_or_unlisted_result_is_rejected(self):
        catalogue=self.read('cases.json')['cases']
        record={'id':catalogue[0]['id'],'status':'held','baseline':{'available':True,'passed':False}}
        with self.assertRaises(ValueError):summarize(catalogue,[record,record])
        with self.assertRaises(ValueError):summarize(catalogue,[{**record,'id':'unlisted'}])
    def test_applied_without_successful_followup_is_not_a_verified_repair(self):
        catalogue=self.read('cases.json')['cases']
        check={'passed':True,'available':True}
        record={'id':catalogue[0]['id'],'status':'applied',
            'baseline':{'available':True,'passed':False},'encrypted_backup_verified':True,
            'public':check,'independent':check,'followup_checks':{'passed':False,'available':True}}
        result=summarize(catalogue,[record])
        self.assertEqual(result['applied_verified'],0)
        self.assertEqual(result['applied_without_complete_proof'],1)
        self.assertEqual(result['repair_rate_on_reproduced_available'],0)

    def test_holdouts_are_separate_from_generation_contract(self):
        fixture=self.read('fixtures.json')['fixtures'][0]
        request=investigation_request(fixture)
        self.assertEqual([e.evidence_id for e in request.observations],['contract_1','public_checks_1'])

if __name__=='__main__':unittest.main()
