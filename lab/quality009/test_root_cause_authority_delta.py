"""Targeted regressions for Dot's authority-context finding; no private holdout."""
import unittest
from root_cause_interpretation_lab import interpret
from test_root_cause_interpretation_lab import KEY, fixture
from incident_diagnostics_lab import Event

def failure(phase,stage,code,source='authority'):
    return Event(KEY,'failure','authority' if source=='authority' else source,'phase_failure',100,phase,stage,code)

class TestAuthorityDelta(unittest.TestCase):
    def test_credential_competing_evidence(self):
        r=interpret(KEY,fixture('capacity_exhausted'),[failure('credential','input','key_not_found')]);self.assertEqual(r['root_cause'],'unknown');self.assertIn('verified_local_credential_phase_metadata',r['required_evidence'])
    def test_transport_competing_evidence(self):
        r=interpret(KEY,fixture('version_mismatch'),[failure('transport','connect','dns_failed')]);self.assertEqual(r['root_cause'],'unknown');self.assertIn('verified_transport_phase_metadata',r['required_evidence'])
    def test_http_competing_evidence(self):
        r=interpret(KEY,fixture('configuration_missing'),[Event(KEY,'failure','authority','phase_failure',100,'http','http','http_error',400,'json_validate_failed')]);self.assertEqual(r['root_cause'],'unknown');self.assertIn('verified_http_status_and_allowlisted_provider_code',r['required_evidence'])
    def test_unbound_even_matching_phase(self):
        r=interpret(KEY,fixture('dependency_unavailable'),[failure('transport','connect','connection_failed')]);self.assertEqual(r['status'],'unknown');self.assertIn('bind_authority_failure_to_same_intervention',r['required_evidence']);self.assertIn('verify_before_after_artifact_binding',r['required_evidence'])
    def test_positive_without_competing_evidence(self):
        r=interpret(KEY,fixture('version_mismatch'));self.assertEqual(r['status'],'confirmed_in_fixture');self.assertEqual(r['required_evidence'],())
    def test_positive_controller_advisory_only(self):
        r=interpret(KEY,fixture('version_mismatch'),[failure('transport','connect','dns_failed','controller')]);self.assertEqual(r['status'],'confirmed_in_fixture')
    def test_additional_evidence_when_probe_missing(self):
        r=interpret(KEY,fixture('capacity_exhausted',complete=False),[failure('unknown','provider','response_rejected')]);self.assertIn('config_present',r['required_evidence']);self.assertIn('verified_exact_failure_phase',r['required_evidence'])
    def test_novel_evidence_needs_specific(self):
        r=interpret(KEY,fixture('novel'));self.assertEqual(r['root_cause'],'unknown');self.assertIn('compare_verified_component_state_with_baseline',r['required_evidence']);self.assertIn('capture_failure_phase_and_time_window',r['required_evidence'])
    def test_current_public_quality009_needs_private_evidence(self):
        ev=[Event(KEY,'admission','controller','admission_ok',1),Event(KEY,'reservation','controller','reservation',2),Event(KEY,'stop','controller','stopped',3),Event(KEY,'access','operator','access_blocked',4)]
        r=interpret(KEY,[],ev);self.assertEqual(r['root_cause'],'unknown');self.assertTrue({'authenticated_read_only_diagnostic','verify_reserved_slot_identity','verify_diagnostic_integrity','verify_receipt_presence'}<=set(r['required_evidence']));self.assertFalse(r['writes_authorized']);self.assertFalse(r['inference_authorized'])
    def test_missing_diagnostic_not_normal(self):
        r=interpret(KEY,fixture(normal=True),[Event(KEY,'missing','authority','diagnostic_missing',100)]);self.assertEqual(r['status'],'unknown');self.assertIn('verify_diagnostic_presence',r['required_evidence'])
    def test_conflict_retains_specific_requests(self):
        r=interpret(KEY,fixture('configuration_missing'),[failure('credential','input','key_invalid'),Event(KEY,'other','authority','phase_failure',101,'transport','connect','dns_failed')]);self.assertEqual(r['status'],'held_conflict');self.assertIn('verified_transport_phase_metadata',r['required_evidence']);self.assertIn('reconcile_conflicting_evidence',r['required_evidence'])

if __name__=='__main__': unittest.main()
