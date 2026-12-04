"""Deterministic synthetic workload; measures local process, not Oracle capacity."""
import json, platform, resource, time
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from hyper_observability import Engine, Topology, Change, structured_span
from incident_diagnostics_lab import Event, Incident

def workload(n):
    engine=Engine(Topology([('edge','application'),('application','database')]), max(200,2*n))
    start=time.perf_counter();cpu=time.process_time()
    tp=fp=tn=fn=precursors=0
    keys=[];signals={}
    for i in range(n):
        tenant='synthetic-'+str(i)
        for value in (98,99,100,101,102,100,99,101)*2:
            engine.statistics.observe(tenant,'application','latency_ms',value)
        for j in range(20):
            result=engine.statistics.observe(tenant,'application','latency_ms',98+j%5)
            fp+=result.anomaly;tn+=not result.anomaly
        for _ in range(5):
            result=engine.statistics.observe(tenant,'application','latency_ms',120);precursors+=result.precursor
        for _ in range(5):
            result=engine.statistics.observe(tenant,'application','latency_ms',160);tp+=result.anomaly;fn+=not result.anomaly
        signals[tenant]=result
        engine.changes.append(Change(tenant,'database','deploy',500))
        keys.append(Incident(tenant,'incident-a',1))
        if i%5<2:keys.append(Incident(tenant,'incident-b',1))
    def assess(key):
        events=[Event(key,'started','controller','admission_ok',1000),Event(key,'stop','controller','stopped',1001)]
        spans=[structured_span(key,{'trace_id':'trace','span_id':'a','parent_id':None,'component':'application','at_ms':1000,'duration_ms':20,'error':True}),structured_span(key,{'trace_id':'trace','span_id':'b','parent_id':'a','component':'database','at_ms':1001,'duration_ms':10,'error':True})]
        return engine.assess(key,events,spans,'application',1001,[signals[key.tenant]])
    with ThreadPoolExecutor(max_workers=8) as pool: results=list(pool.map(assess,keys+keys))
    elapsed=time.perf_counter()-start;cpu_elapsed=time.process_time()-cpu
    count=len(keys);sizes=[len(r['packet']) for r in results]
    return {'clients':n,'synthetic_incidents':count,'submitted_including_duplicates':len(results),'queued':sum(r['queue_status']=='queued' for r in results),'deduplicated':sum(r['queue_status']=='deduplicated' for r in results),'held':sum(r['queue_status'].startswith('held') for r in results),'alert_intents':sum(r['alert_intent'] is not None for r in results),'synthetic_anomaly_tp':tp,'fp':fp,'tn':tn,'fn':fn,'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None,'synthetic_precursors_detected':precursors,'synthetic_precursors_expected':n*5,'wall_ms':round(elapsed*1000,3),'cpu_ms':round(cpu_elapsed*1000,3),'packet_median_bytes':median(sizes),'packet_max_bytes':max(sizes),'worker_threads':8}

if __name__=='__main__':
    results=[workload(n) for n in (10,25,50,100)]
    print(json.dumps({'schema':'hyper-observability-synthetic-benchmark-v1','environment':{'architecture':platform.machine(),'python':platform.python_version(),'system':platform.system(),'peak_process_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},'runs':results,'oracle_measured':False,'ai_calls':0,'customer_operations':0,'scope':'local synthetic workload; not real-world precision or Oracle capacity'},indent=2))
