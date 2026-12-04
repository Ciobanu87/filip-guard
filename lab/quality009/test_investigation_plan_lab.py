import unittest
from investigation_plan_lab import assess_with_plan, build_investigation_plan
from test_root_cause_interpretation_lab import KEY, fixture
from incident_diagnostics_lab import Event

def quality009_events():
    return [Event(KEY,'reserve','controller','reservation',1),Event(KEY,'stop','controller','stopped',2),Event(KEY,'access','operator','access_blocked',3)]

class TestInvestigationPlan(unittest.TestCase):
    def test_quality009_first_access_boundary(self):
        a=assess_with_plan(KEY,[],quality009_events());p=a['investigation_plan'];self.assertEqual(a['diagnosis']['root_cause'],'unknown');self.assertEqual(p['status'],'blocked_access');self.assertEqual(p['steps'][0]['requirement'],'authenticated_read_only_diagnostic');self.assertTrue(all(s['state']=='deferred_until_access_review' for s in p['steps'][1:]));self.assertFalse(p['live_access_authorized']);self.assertFalse(p['writes_authorized']);self.assertFalse(p['inference_authorized'])
    def test_quality009_artifact_requirements(self):
        p=assess_with_plan(KEY,[],quality009_events())['investigation_plan'];steps={s['requirement']:s for s in p['steps']};self.assertIn('verify_reserved_slot_identity',steps);self.assertIn('verify_diagnostic_integrity',steps);self.assertIn('verify_receipt_presence',steps);self.assertLess(steps['verify_reserved_slot_identity']['priority'],steps['verify_diagnostic_integrity']['priority'])
    def test_competing_phase_plan(self):
        event=Event(KEY,'authority','authority','phase_failure',100,'transport','connect','dns_failed');p=assess_with_plan(KEY,fixture('configuration_missing'),[event])['investigation_plan'];self.assertEqual(p['status'],'evidence_review_required');self.assertEqual(p['steps'][0]['requirement'],'bind_authority_failure_to_same_intervention');self.assertIn('verified_transport_phase_metadata',{s['requirement'] for s in p['steps']});self.assertTrue(all(s['artifact'] and s['acceptance'] for s in p['steps']))
    def test_novel_cause_plan(self):
        p=assess_with_plan(KEY,fixture('novel'))['investigation_plan'];self.assertEqual(p['status'],'evidence_review_required');self.assertIn('compare_verified_component_state_with_baseline',{s['requirement'] for s in p['steps']});self.assertIn('inspect_related_dependency_observations',{s['requirement'] for s in p['steps']})
    def test_missing_probe_specific(self):
        p=assess_with_plan(KEY,fixture('capacity_exhausted',complete=False))['investigation_plan'];self.assertEqual([s['requirement'] for s in p['steps']],['config_present'])
    def test_conflict_precedes_other_requirements(self):
        p=build_investigation_plan({'status':'held_conflict','required_evidence':('verify_exact_failure_phase','reconcile_conflicting_evidence')});self.assertEqual(p['steps'][0]['requirement'],'reconcile_conflicting_evidence')
    def test_no_plan_from_normal_or_confirmed_fixture(self):
        for facts in (fixture(normal=True),fixture('version_mismatch')):
            p=assess_with_plan(KEY,facts)['investigation_plan'];self.assertEqual(p['status'],'no_investigation_required_in_fixture');self.assertEqual(p['steps'],());self.assertFalse(p['live_access_authorized'])
    def test_unknown_requirement_fails_closed(self):
        p=build_investigation_plan({'status':'unknown','required_evidence':('PRIVATE_RAW_TEXT',)});self.assertEqual(p['status'],'held_unknown_requirement');self.assertNotIn('PRIVATE_RAW_TEXT',str(p))
    def test_incomplete_or_inconsistent_result_held(self):
        self.assertEqual(build_investigation_plan({'status':'unknown','required_evidence':()})['status'],'held_missing_evidence_request');self.assertEqual(build_investigation_plan({'status':'normal','required_evidence':('config_present',)})['status'],'held_inconsistent_result')
    def test_dedup_and_no_permission(self):
        p=build_investigation_plan({'status':'unknown','required_evidence':('config_present','config_present')});self.assertEqual(len(p['steps']),1);self.assertFalse(p['live_access_authorized']);self.assertFalse(p['inference_authorized'])

if __name__=='__main__':unittest.main()
