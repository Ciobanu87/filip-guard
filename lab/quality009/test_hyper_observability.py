import json, unittest
from concurrent.futures import ThreadPoolExecutor
from hyper_observability import *
from incident_diagnostics_lab import Event, Incident, ReviewedMemory

KEY=Incident('tenant-test','incident-test',1)
OTHER=Incident('tenant-other','incident-test',1)
TOPO=Topology([('application','database'),('edge','application')])
def span(key=KEY, trace='trace-secret', sid='span-secret', parent=None, component='application', at=100, error=True):
    return structured_span(key,{'trace_id':trace,'span_id':sid,'parent_id':parent,'component':component,'at_ms':at,'duration_ms':10,'error':error})
def event(key=KEY): return Event(key,'event-secret','controller','stopped',100)
def packet(**changes):
    args={'key':KEY,'events':[event()],'spans':[span()],'topology':TOPO,'change_stream':ChangeStream(),'component':'application','at_ms':100,'signals':()};args.update(changes);return json.loads(incident_packet(**args))

class TestHyper(unittest.TestCase):
    def test_graph_observed_edges_no_cause(self):
        r=TOPO.analyze(KEY,[span(),span(sid='child',parent='span-secret',component='database',at=101)]);self.assertEqual(r['observed_edges'],(('application','database'),));self.assertEqual(r['dependency_candidates'],('database',));self.assertFalse(r['cause_confirmed'])
    def test_missing_parent(self): self.assertEqual(TOPO.analyze(KEY,[span(parent='missing')])['status'],'partial')
    def test_cycle(self): self.assertEqual(TOPO.analyze(KEY,[span(parent='child'),span(sid='child',parent='span-secret')])['status'],'held')
    def test_conflicting_span(self): self.assertEqual(TOPO.analyze(KEY,[span(),span(at=101)])['status'],'held')
    def test_cross_tenant_span(self):
        with self.assertRaises(ValueError): TOPO.analyze(KEY,[span(key=OTHER)])
    def test_otel_projection_rejects_raw(self):
        with self.assertRaises(ValueError): structured_span(KEY,{'message':'PRIVATE'})
    def test_exception_chain_redacts(self):
        e=ValueError('PRIVATE');e.__cause__=TimeoutError('PRIVATE');r=exception_categories(e,'transport',KEY);self.assertEqual(r.chain,('validation','timeout'));self.assertNotIn('PRIVATE',str(r))
    def test_exception_cycle(self):
        e=ValueError();e.__cause__=e;self.assertTrue(exception_categories(e,'unknown',KEY).truncated)
    def test_anomaly_and_precursor(self):
        s=Statistics();self.assertEqual(s.observe(KEY.tenant,'application','latency_ms',100).status,'warming')
        for _ in range(7): s.observe(KEY.tenant,'application','latency_ms',100)
        self.assertTrue(s.observe(KEY.tenant,'application','latency_ms',120).precursor);self.assertTrue(s.observe(KEY.tenant,'application','latency_ms',150).anomaly);self.assertFalse(s.observe(KEY.tenant,'application','latency_ms',101).anomaly)
    def test_stats_tenant_isolation_and_capacity(self):
        s=Statistics(max_series=1);s.observe(KEY.tenant,'application','latency_ms',100);self.assertEqual(s.observe(OTHER.tenant,'application','latency_ms',100).status,'held_capacity')
    def test_metric_nan_and_range(self):
        for value in (float('nan'),float('inf'),-1,101):
            with self.assertRaises(ValueError): Statistics().observe(KEY.tenant,'application','cpu_pct',value)
    def test_change_scope_time_topology(self):
        s=ChangeStream();s.append(Change(KEY.tenant,'database','deploy',50));s.append(Change(OTHER.tenant,'database','schema',60));s.append(Change(KEY.tenant,'database','rollback',101));s.append(Change(KEY.tenant,'cache','configuration',50));r=s.correlate(KEY,'application',100,TOPO);self.assertEqual(r['kinds'],('deploy',));self.assertFalse(r['cause_confirmed'])
    def test_change_overflow_explicit(self):
        s=ChangeStream(1);s.append(Change(KEY.tenant,'database','deploy',50));s.append(Change(KEY.tenant,'database','rollback',60));self.assertTrue(s.correlate(KEY,'application',100,TOPO)['history_incomplete'])
    def test_storm_dedup_priority_capacity(self):
        s=StormControl(2);self.assertEqual(s.offer(KEY,1),'queued');self.assertEqual(s.offer(KEY,1),'deduplicated');self.assertEqual(s.offer(KEY,3),'held_priority_conflict');self.assertEqual(s.offer(OTHER,3),'queued');self.assertEqual(s.offer(Incident('third','i',1),1),'held_capacity');self.assertEqual(s.pop(),OTHER);self.assertEqual(s.pop(),KEY);self.assertIsNone(s.pop())
    def test_packet_redaction_and_unknown(self):
        r=packet();s=json.dumps(r);self.assertNotIn(KEY.tenant,s);self.assertNotIn('secret',s);self.assertEqual(r['root_cause'],'unknown');self.assertFalse(r['inference_authorized']);self.assertFalse(r['writes_authorized']);self.assertTrue(r['alert_required'])
    def test_packet_cross_tenant_signal(self):
        with self.assertRaises(ValueError): packet(signals=[Signal(OTHER.tenant,'application','latency_ms','observed',True)])
    def test_packet_chain_redaction(self):
        r=packet(chains=[exception_categories(ValueError('PRIVATE'),'response_validation',KEY)]);self.assertEqual(r['exception_categories'][0]['chain'],['validation']);self.assertNotIn('PRIVATE',str(r))
    def test_packet_cross_incident_chain(self):
        with self.assertRaises(ValueError): packet(chains=[exception_categories(ValueError(),'unknown',OTHER)])
    def test_packet_stale_or_unrelated_signal(self):
        with self.assertRaises(ValueError): packet(at_ms=300001,signals=[Signal(KEY.tenant,'application','latency_ms','observed',True)])
        with self.assertRaises(ValueError): packet(signals=[Signal(KEY.tenant,'cache','latency_ms','observed',True)])
    def test_packet_held_graph(self):
        r=packet(spans=[span(parent='child'),span(sid='child',parent='span-secret')]);self.assertEqual(r['graph_status'],'held');self.assertEqual(r['dependency_candidates'],[])
    def test_memory_reference_flag(self):
        ev=Event(KEY,'failure','authority','phase_failure',100,'transport','connect','dns_failed');r=packet(events=[ev],reviewed_memory=ReviewedMemory([('transport','dns_failed','private-review')]));self.assertTrue(r['reviewed_reference_available']);self.assertNotIn('private-review',str(r))
    def test_engine_100_concurrent_tenants(self):
        engine=Engine(TOPO,100);keys=[Incident('tenant'+str(i),'incident',1) for i in range(100)]
        def assess(k): return engine.assess(k,[event(k)],[span(k)],'application',100)
        with ThreadPoolExecutor(max_workers=8) as pool: results=list(pool.map(assess,keys+keys))
        self.assertEqual(sum(r['queue_status']=='queued' for r in results),100);self.assertEqual(sum(r['queue_status']=='deduplicated' for r in results),100);self.assertEqual(sum(r['alert_intent'] is not None for r in results),100);self.assertTrue(all(len(r['packet'])<=MAX_PACKET for r in results))

if __name__=='__main__':unittest.main()
