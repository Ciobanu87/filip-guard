"""Protocol tightening and privacy-safe diagnostics; no model calls."""
import unittest
from unittest.mock import patch
from advisor_provider import OllamaProvider
from code_investigator import CodeInvestigator,InvestigationHeld,local_response_schema
from repair_investigation_loop import Evaluation,InvestigationLoop
from test_repair_investigation_loop import request,candidate,SimulationTranscriptProvider

class ResponseProtocolTests(unittest.TestCase):
    def test_dispositions_exclude_contradictory_patch_and_probe_combinations(self):
        schema=local_response_schema({'logic.py':{'original_sha256':'a'*64}},{'source_0':True},{'reproduce':'known'})
        branches={b['properties']['status']['enum'][0]:b['properties'] for b in schema['oneOf']}
        self.assertEqual(branches['proposed_patch']['requested_probes']['maxItems'],0)
        self.assertEqual(branches['needs_probe']['patches']['maxItems'],0)
        self.assertEqual(branches['abstain']['patches']['maxItems'],0)
        self.assertEqual(branches['abstain']['requested_probes']['maxItems'],0)
        schema=local_response_schema({'logic.py':{'original_sha256':'a'*64}},{'source_0':True},{})
        self.assertNotIn('needs_probe',[b['properties']['status']['enum'][0] for b in schema['oneOf']])
    def test_invalid_model_response_stays_rejected_with_only_allowlisted_error_code(self):
        response=candidate();response['requested_probes']=['reproduce']
        provider=OllamaProvider('qwen3:0.6b')
        with patch.object(provider,'generate',return_value=response):
            with self.assertRaises(InvestigationHeld) as caught:
                CodeInvestigator(provider,local_inference_authorized=True,call_admission=lambda digest:True).investigate(request())
        self.assertEqual(caught.exception.safe_code,'contradictory_disposition')
    def test_unknown_exception_text_cannot_leak_through_loop_report(self):
        loop=InvestigationLoop(SimulationTranscriptProvider([candidate()]),
            reproduce=lambda req:(_ for _ in ()).throw(InvestigationHeld('private-runtime-canary')),
            probes={'reproduce':lambda req:Evaluation(False,1,('known',))},
            evaluate_candidate=lambda *args:Evaluation(True,1),independent_acceptance=lambda *args:Evaluation(True,1),authorize=lambda req:True)
        report=loop.run(request());self.assertEqual(report['status'],'held')
        self.assertNotIn('private-runtime-canary',str(report));self.assertNotIn('contract_failure_code',report)

if __name__=='__main__':unittest.main()
