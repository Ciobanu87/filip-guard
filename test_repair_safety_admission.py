from dataclasses import replace
from hashlib import sha256
import unittest
from repair_safety_admission import SafetyAssessment, enforce
from test_common_autofix import CommonAutoFixTests

class AdmissionTests(CommonAutoFixTests):
    def setUp(self):
        super().setUp()
        self.rejected_phase=None
        self.phases=[]
        def assess(original,candidate,evidence,phase):
            self.phases.append(phase)
            return SafetyAssessment(original.revision,sha256(candidate.encode()).hexdigest(),
                phase!=self.rejected_phase,True,True,True,'no-interruption',True)
        self.engine.safety_assessor=assess
    def test_reject_at_each_boundary_without_any_write(self):
        for phase in ('propose','approve','apply','prewrite'):
            with self.subTest(phase=phase):
                self.rejected_phase=phase
                with self.assertRaises(PermissionError):
                    plan,token=self.approved();self.apply(plan,token)
                self.assertEqual(self.adapter.writes,[])
                self.rejected_phase=None
    def test_flags_unknown_impact_and_wrong_binding_are_rejected(self):
        original=self.adapter.current
        safe=SafetyAssessment(original.revision,sha256(b'new source').hexdigest(),True,True,True,True,'no-interruption',True)
        enforce(original,'new source',safe)
        for key in ('isolated_tests_passed','regression_checks_passed','critical_workflows_preserved','recovery_feasible','outcome_known'):
            with self.assertRaises(PermissionError):enforce(original,'new source',replace(safe,**{key:False}))
        for change in ({'impact':'unknown'},{'impact':'requires-downtime'},{'original_revision':'stale'},{'candidate_sha256':'0'*64}):
            with self.assertRaises(PermissionError):enforce(original,'new source',replace(safe,**change))
    def test_admission_failure_emits_only_opaque_monitor_event(self):
        from unittest.mock import patch
        self.rejected_phase='propose'
        with patch('operations_events.record') as record:
            with self.assertRaises(PermissionError):self.proposed()
        args=record.call_args.args
        self.assertEqual(args[:2],('autofix','failed'))
        self.assertEqual(len(args[2]),64)
        self.assertNotIn('source',args[2])

    def test_real_target_cannot_be_enabled_by_model_or_assessor(self):
        from repair_safety_admission import laboratory_only
        for host in ('https://shop.example.com','https://test.example.com'):
            with self.assertRaises(PermissionError):laboratory_only(replace(self.adapter.current,origin=host))

def load_tests(loader, tests, pattern):
    return unittest.TestSuite(AdmissionTests(name) for name in AdmissionTests.__dict__ if name.startswith('test_'))

if __name__=='__main__':unittest.main()
