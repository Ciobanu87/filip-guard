"""New synthetic resource-bound audit; no external collection, repair or inference."""
import json, os, platform, resource, time
from collections import Counter
from hyper_observability import Statistics, COMPONENTS, METRICS, Topology, Span, StormControl
from incident_diagnostics_lab import Incident

def metrics(max_series):
    s=Statistics(max_series=max_series);counts=Counter();start=time.perf_counter();cpu=time.process_time()
    for i in range(100):
        for component in sorted(COMPONENTS):
            for metric in sorted(METRICS):
                for _ in range(32):
                    result=s.observe('synthetic-'+str(i),component,metric,0.1 if metric=='error_rate' else 10)
                counts[result.status]+=1
    return {'configured_series':max_series,'requested_series':100*len(COMPONENTS)*len(METRICS),'status_counts':dict(counts),'wall_ms':round((time.perf_counter()-start)*1000,3),'cpu_ms':round((time.process_time()-cpu)*1000,3),'peak_process_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}

def topology_cost():
    topo=Topology([('application','database'),('database','application')]);key=Incident('synthetic','trace',1);result=[]
    for n in (16,64,256):
        spans=[Span(key,'trace','s'+str(i),None if i==0 else 's'+str(i-1),'application' if i%2==0 else 'database',i,1,True) for i in range(n)]
        start=time.perf_counter();cpu=time.process_time()
        for _ in range(100):observed=topo.analyze(key,spans)
        result.append({'spans':n,'evaluations':100,'wall_ms':round((time.perf_counter()-start)*1000,3),'cpu_ms':round((time.process_time()-cpu)*1000,3),'status':observed['status']})
    return result

if __name__=='__main__':
    key=Incident('synthetic','queue',1);queue=StormControl(2);first=queue.offer(key,1);duplicate=queue.offer(key,1);queue.pop();after_pop=queue.offer(key,1)
    print(json.dumps({'scope':'local synthetic, one x86 CPU affinity, no Oracle or network','arch':platform.machine(),'python':platform.python_version(),'cpu_affinity_count':len(os.sched_getaffinity(0)),'metrics_default':metrics(1000),'metrics_candidate_config_only':metrics(4000),'topology':topology_cost(),'storm_queue_observation':{'first':first,'while_pending':duplicate,'after_pop':after_pop},'rss_peak_process_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},indent=2))
