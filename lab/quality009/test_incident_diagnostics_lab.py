import unittest
from concurrent.futures import ThreadPoolExecutor
from incident_diagnostics_lab import Incident, Event, correlate, correlate_many, AlertIntents, ReviewedMemory, offline_advisory_input, accept_offline_advisory, events_from_lab_projection
from test_quality009_failure_lab import fixture, inspect

KEY=Incident('synthetic-tenant','case2',1)
def e(kind, *, key=KEY, source='controller', event_id=None, at_ms=0, **kwargs):
    return Event(key,event_id or kind,source,kind,at_ms,**kwargs)

def failure(phase,stage,code,**kw): return e('phase_failure',source='authority',phase=phase,stage=stage,code=code,**kw)

class TestIncident(unittest.TestCase):
    def test_public_stop_unknown(self):
        r=correlate(KEY,[e('admission_ok'),e('reservation'),e('stopped'),e('access_blocked',source='operator')]);self.assertEqual(r['cause'],'unknown');self.assertEqual(r['phase'],'unknown');self.assertTrue(r['reservation_observed']);self.assertTrue(r['alert_required'])
    def test_phases_distinct(self):
        for phase,stage,code in [('credential','input','key_not_found'),('transport','connect','dns_failed'),('http','http','http_error'),('response_validation','json','invalid_json'),('journal_receipt','unknown','response_rejected')]:
            with self.subTest(phase=phase):
                r=correlate(KEY,[failure(phase,stage,code)]);self.assertEqual(r['phase'],phase);self.assertEqual(r['code'],code);self.assertEqual(r['cause'],'unknown')
    def test_provider_rejection_not_model_fault(self):
        r=correlate(KEY,[failure('http','http','http_error',http=400,provider_code='json_validate_failed')]);self.assertEqual(r['finding'],'provider_rejected_generation_or_contract');self.assertEqual(r['cause'],'unknown')
    def test_generic_not_provider_cause(self):
        r=correlate(KEY,[failure('unknown','provider','response_rejected')]);self.assertEqual(r['cause'],'unknown');self.assertNotIn('finding',r)
    def test_immediate_local_finding(self):
        r=correlate(KEY,[failure('transport','connect','dns_failed')]);self.assertEqual(r['finding'],'dns_resolution_failed');self.assertEqual(r['cause'],'unknown')
    def test_controller_cannot_prove_phase(self):
        r=correlate(KEY,[e('phase_failure',phase='credential',stage='input',code='key_not_found')]);self.assertEqual(r['phase'],'unknown')
    def test_conflict(self):
        r=correlate(KEY,[e('stopped',event_id='same'),e('reservation',event_id='same')]);self.assertEqual(r['status'],'held_conflicting_evidence');self.assertEqual(r['cause'],'unknown')
    def test_failure_conflict(self):
        r=correlate(KEY,[failure('transport','connect','dns_failed',event_id='a'),failure('credential','input','key_not_found',event_id='b')]);self.assertEqual(r['status'],'held_conflicting_evidence');self.assertEqual(r['cause'],'unknown')
    def test_dedup(self):
        event=e('stopped');self.assertEqual(correlate(KEY,[event,event])['observations'],('stopped',))
    def test_tenant_isolation(self):
        second=Incident('other-tenant','case2',1);other=e('receipt_retained',key=second)
        with self.assertRaises(ValueError): correlate(KEY,[other])
        r=correlate_many([e('stopped'),other]);self.assertEqual(r[KEY]['observations'],('stopped',));self.assertEqual(r[second]['observations'],('receipt_retained',))
    def test_ai_unavailable(self):
        r=correlate(KEY,[e('stopped')]);before=r.copy();self.assertEqual(accept_offline_advisory(r,None)['status'],'unavailable');self.assertEqual(before,r)
    def test_ai_hypotheses_only(self):
        r=correlate(KEY,[e('stopped')]);self.assertEqual(accept_offline_advisory(r,{'hypotheses':['transport']})['status'],'hypotheses_only');self.assertEqual(r['cause'],'unknown')
    def test_ai_extras_rejected(self):
        r=correlate(KEY,[e('stopped')]);self.assertEqual(accept_offline_advisory(r,{'hypotheses':['transport'],'cause':'proved'})['status'],'rejected');self.assertEqual(accept_offline_advisory(r,{'hypotheses':['arbitrary private text']})['status'],'rejected')
    def test_ai_input_allowlist(self):
        self.assertEqual(offline_advisory_input({'phase':'PRIVATE','stage':'PRIVATE','code':'PRIVATE','http_status':True,'provider_code':'PRIVATE','hypotheses':['PRIVATE'],'secret':'PRIVATE'}),{})
    def test_memory_reference_not_action(self):
        m=ReviewedMemory([('transport','dns_failed','review-1')]);r=correlate(KEY,[failure('transport','connect','dns_failed')]);self.assertEqual(m.lookup(r)['status'],'reference_only_not_authorization');self.assertIsNone(m.lookup(correlate(KEY,[e('stopped')])))
    def test_alert_thread_safe(self):
        r=correlate(KEY,[e('stopped')]);a=AlertIntents();other=Incident('other','case2',1)
        with ThreadPoolExecutor(max_workers=8) as pool: results=list(pool.map(lambda _:a.next(KEY,r),range(32)))
        self.assertEqual(sum(v is not None for v in results),1);self.assertEqual(a.next(other,r)['delivery'],'not_sent')
    def test_no_secret_capture(self):
        with self.assertRaises(ValueError): e('phase_failure',source='authority',phase='credential',stage='input',code='PRIVATE')
    def test_existing_readonly_projection(self):
        r=correlate(KEY,events_from_lab_projection(KEY,inspect(fixture()),0));self.assertEqual(r['finding'],'provider_rejected_generation_or_contract');self.assertEqual(r['cause'],'unknown')
    def test_legacy_generic_projection_stays_unknown(self):
        r=correlate(KEY,events_from_lab_projection(KEY,inspect(fixture(raw='{"stage":"provider","code":"response_rejected"}')),0));self.assertEqual(r['phase'],'unknown');self.assertEqual(r['cause'],'unknown')

if __name__=='__main__': unittest.main()
