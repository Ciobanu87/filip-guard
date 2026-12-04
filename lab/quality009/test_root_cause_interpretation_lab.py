import unittest
from root_cause_interpretation_lab import *
from incident_diagnostics_lab import Event, accept_offline_advisory

KEY=Incident('synthetic-tenant','root-cause',1)
def fact(name,value,source='probe',key=KEY,evidence_id=None): return Fact(key,evidence_id or name,source,name,value)
def fixture(cause=None,key=KEY,normal=False,complete=True,proof=True):
    out=[fact(p,c!=cause,'probe',key) for p,c in PROBES.items()]
    out += [fact(s,not normal,'monitor',key) for s in SYMPTOMS]
    if not normal and proof:
        out.append(fact('symptom_reproduced',True,'monitor',key))
        if cause in CAUSES: out.append(fact('isolated_recovery_'+cause,True,'counterfactual',key))
    if not complete: out=out[1:]
    return out

class TestInterpretation(unittest.TestCase):
    def test_same_symptoms_distinct_causes(self):
        for cause in CAUSES:
            with self.subTest(cause=cause):
                result=interpret(KEY,fixture(cause));self.assertEqual(result['root_cause'],cause);self.assertEqual(result['confirmed_scope'],'synthetic_catalogue_only')
    def test_multiple_symptoms_single_cause(self):
        r=interpret(KEY,fixture('configuration_missing'));self.assertEqual(len(r['symptoms']),3);self.assertEqual(r['root_cause'],'configuration_missing')
    def test_unknown_novel_error(self):
        r=interpret(KEY,fixture('novel'));self.assertEqual(r['root_cause'],'unknown');self.assertIn('investigate_new_cause_with_independent_evidence',r['required_evidence'])
    def test_incomplete(self):
        r=interpret(KEY,fixture('capacity_exhausted',complete=False));self.assertEqual(r['root_cause'],'unknown');self.assertIn('config_present',r['required_evidence'])
    def test_requires_counterfactual(self):
        r=interpret(KEY,fixture('capacity_exhausted',proof=False));self.assertEqual(r['root_cause'],'unknown');self.assertIn('verify_isolated_counterfactual_capacity_exhausted',r['required_evidence'])
    def test_missing_reproduction(self):
        r=interpret(KEY,[f for f in fixture('version_mismatch') if f.name!='symptom_reproduced']);self.assertIn('reproduce_symptom_in_fixture',r['required_evidence'])
    def test_conflicting_probe(self):
        r=interpret(KEY,fixture('configuration_missing')+[fact('config_present',True,evidence_id='conflict')]);self.assertEqual(r['status'],'held_conflict');self.assertEqual(r['root_cause'],'unknown')
    def test_duplicate_identity_conflict(self):
        r=interpret(KEY,fixture('configuration_missing')+[fact('config_present',True)]);self.assertEqual(r['status'],'held_conflict')
    def test_duplicate_same_is_idempotent(self):
        f=fixture('version_mismatch');self.assertEqual(interpret(KEY,f),interpret(KEY,f+f))
    def test_ambiguous_two_candidates(self):
        f=[x for x in fixture('configuration_missing') if x.name!='capacity_available']+[fact('capacity_available',False)]
        r=interpret(KEY,f);self.assertEqual(r['root_cause'],'unknown');self.assertEqual(len(r['hypotheses']),2);self.assertIn('isolate_independent_causes',r['required_evidence'])
    def test_conflicting_counterfactual(self):
        r=interpret(KEY,fixture('configuration_missing')+[fact('isolated_recovery_version_mismatch',True,'counterfactual')]);self.assertEqual(r['status'],'held_conflict')
    def test_misleading_controller_ignored(self):
        f=fixture('version_mismatch')+[fact('config_present',False,'controller')]
        r=interpret(KEY,f);self.assertEqual(r['root_cause'],'version_mismatch');self.assertEqual(r['ignored_untrusted'],1)
    def test_controller_cannot_supply_proof(self):
        f=fixture('version_mismatch',proof=False)+[fact('symptom_reproduced',True,'controller'),fact('isolated_recovery_version_mismatch',True,'controller')]
        r=interpret(KEY,f);self.assertEqual(r['root_cause'],'unknown');self.assertEqual(r['ignored_untrusted'],2)
    def test_normal_no_alert(self):
        r=interpret(KEY,fixture(normal=True));self.assertEqual(r['status'],'normal');self.assertFalse(r['alert_required'])
    def test_false_controller_alarm_normal(self):
        r=interpret(KEY,fixture(normal=True)+[fact('operation_failed',True,'controller')]);self.assertEqual(r['status'],'normal');self.assertFalse(r['alert_required'])
    def test_conflicting_untrusted_duplicate_no_alarm(self):
        f=fixture(normal=True)+[fact('operation_failed',True,'controller'),fact('operation_failed',False,'controller')]
        r=interpret(KEY,f);self.assertEqual(r['status'],'normal');self.assertFalse(r['alert_required'])
    def test_normal_with_inconsistent_counterfactual_held(self):
        r=interpret(KEY,fixture(normal=True)+[fact('isolated_recovery_configuration_missing',True,'counterfactual')]);self.assertEqual(r['status'],'held_conflict');self.assertEqual(r['root_cause'],'unknown')
    def test_normal_conflicting_verified_event(self):
        r=interpret(KEY,fixture(normal=True),[Event(KEY,'stop','controller','stopped',1)]);self.assertEqual(r['status'],'unknown');self.assertTrue(r['alert_required'])
    def test_missing_all_no_cause(self):
        r=interpret(KEY,[]);self.assertEqual(r['root_cause'],'unknown');self.assertFalse(r['alert_required']);self.assertTrue(r['required_evidence'])
    def test_quality009_public_only(self):
        events=[Event(KEY,'admission','controller','admission_ok',1),Event(KEY,'reserve','controller','reservation',2),Event(KEY,'stop','controller','stopped',3),Event(KEY,'access','operator','access_blocked',4)]
        r=interpret(KEY,[],events);self.assertEqual(r['root_cause'],'unknown');self.assertTrue(r['alert_required']);self.assertTrue(r['required_evidence'])
    def test_ai_unavailable_no_change(self):
        r=interpret(KEY,fixture('novel'));before=r.copy();self.assertEqual(accept_offline_advisory(r,None)['status'],'unavailable');self.assertEqual(r,before)
    def test_cross_tenant_rejected(self):
        other=Incident('other','root-cause',1)
        with self.assertRaises(ValueError):interpret(KEY,fixture('version_mismatch',other))
    def test_simultaneous_isolation(self):
        other=Incident('other','root-cause',1);r=interpret_many([(KEY,fixture('version_mismatch'),()),(other,fixture(normal=True,key=other),())]);self.assertEqual(r[KEY]['root_cause'],'version_mismatch');self.assertEqual(r[other]['status'],'normal')
    def test_invalid_unstructured(self):
        with self.assertRaises(ValueError): fact('raw-private',True)
    def test_bound(self):
        with self.assertRaises(ValueError): interpret(KEY,fixture('version_mismatch')*300)

if __name__=='__main__':unittest.main()
