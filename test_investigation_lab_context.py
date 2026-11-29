import json
import unittest
from code_investigator import lab_profile_digest,recent_change_evidence,SourceFile,InvestigationHeld
from repair_investigation_loop import InvestigationLoop,SimulationTranscriptProvider,Evaluation
from test_repair_investigation_loop import request,candidate

class LabContextTests(unittest.TestCase):
    def profile(self,**changes):
        return lab_profile_digest(**(dict(runtime='python',version='3.12.14',components={'sqlite':'3.45.1'},settings_sha256='a'*64)|changes))
    def loop(self,profile):
        provider=SimulationTranscriptProvider([candidate()])
        loop=InvestigationLoop(provider,reproduce=lambda r:Evaluation(False,1,('mismatch',)),
            probes={'reproduce':lambda r:Evaluation(False,1,('mismatch',))},
            evaluate_candidate=lambda *a:Evaluation(True,2),independent_acceptance=lambda *a:Evaluation(True,3),
            authorize=lambda r:True,lab_profile=profile)
        return loop,provider
    def test_version_and_configuration_changes_invalidate_exact_profile(self):
        for change in ({'version':'3.11.9'},{'components':{'sqlite':'3.44.0'}},{'settings_sha256':'b'*64}):
            self.assertNotEqual(self.profile(),self.profile(**change))
        with self.assertRaises(InvestigationHeld):self.profile(version='unknown')
    def test_missing_match_and_drift_stop_before_provider(self):
        loop,provider=self.loop(lambda r:False)
        self.assertEqual(loop.run(request())['status'],'held');self.assertEqual(provider.calls,0)
        calls=[self.profile(),self.profile(version='3.11.9')]
        loop,provider=self.loop(lambda r:calls.pop(0))
        self.assertEqual(loop.run(request())['status'],'held');self.assertEqual(provider.calls,0)
    def test_stable_profile_is_visible_only_as_a_digest(self):
        loop,provider=self.loop(lambda r:self.profile())
        self.assertEqual(loop.run(request())['status'],'accepted-proposal')
        self.assertIn(self.profile(),provider.requests[0][1]['content'])
    def test_changes_correlate_without_turning_logs_or_overlap_into_cause(self):
        evidence=recent_change_evidence((SourceFile('logic.py','value=1\n'),),
            (SourceFile('logic.py','value=2\n'),),observed_paths=('logic.py',))
        body=json.loads(evidence.text)
        self.assertFalse(body['root_cause_proven']);self.assertFalse(body['tools_authorized'])
        self.assertTrue(body['changes'][0]['observed_path_overlap'])
        self.assertNotIn('value=',evidence.text)
    def test_no_change_and_bad_observation_do_not_invent_evidence(self):
        sources=(SourceFile('logic.py','value=1\n'),)
        self.assertEqual(json.loads(recent_change_evidence(sources,sources).text)['changes'],[])
        with self.assertRaises(InvestigationHeld):recent_change_evidence(sources,sources,observed_paths=('outside.py',))

if __name__=='__main__':unittest.main()
