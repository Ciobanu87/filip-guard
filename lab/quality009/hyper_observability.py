"""Bounded, vendor-neutral offline observability engine; no collection or repair execution.

Adapters must authenticate and integrity-check telemetry before handing it here.
Only structured, allowlisted metadata is accepted. No raw log or OTLP exporter.
"""
from collections import deque
from dataclasses import dataclass
from heapq import heappop, heappush
from math import isfinite
from statistics import median
from threading import Lock
import json

from incident_diagnostics_lab import Event, Incident, correlate, offline_advisory_input, identifier, PHASES, AlertIntents, ReviewedMemory

METRICS = frozenset({'latency_ms','error_rate','cpu_pct','memory_pct','queue_depth'})
COMPONENTS = frozenset({'edge','application','database','cache','worker','provider','journal'})
CHANGE_KINDS = frozenset({'deploy','configuration','dependency','schema','rollback'})
MAX_PACKET = 4096

def finite_number(x): return type(x) in (int,float) and isfinite(x) and 0 <= x <= 10**12

@dataclass(frozen=True)
class Span:
    key: Incident
    trace_id: str
    span_id: str
    parent_id: str | None
    component: str
    at_ms: int
    duration_ms: int
    error: bool
    def __post_init__(self):
        if (type(self.key) is not Incident or not identifier(self.trace_id) or not identifier(self.span_id)
                or (self.parent_id is not None and not identifier(self.parent_id)) or self.component not in COMPONENTS
                or type(self.at_ms) is not int or self.at_ms < 0 or type(self.duration_ms) is not int or not 0 <= self.duration_ms <= 10**9 or type(self.error) is not bool):
            raise ValueError('invalid span')

def structured_span(key, attributes):
    """OTel-compatible adapter boundary: projected trace/span/parent, component,
    timestamp, duration, error status. Raw attributes and messages disallowed.
    """
    if type(attributes) is not dict or set(attributes) != {'trace_id','span_id','parent_id','component','at_ms','duration_ms','error'}:
        raise ValueError('unexpected span attributes')
    return Span(key,**attributes)

@dataclass(frozen=True)
class ExceptionChain:
    key: Incident
    phase: str
    chain: tuple
    truncated: bool
    def __post_init__(self):
        if type(self.key) is not Incident or self.phase not in PHASES or type(self.chain) is not tuple or not 1<=len(self.chain)<=8 or any(x not in ('timeout','permission','io','validation','unknown') for x in self.chain) or type(self.truncated) is not bool:raise ValueError('invalid exception chain')

def exception_categories(exc, phase, key):
    """Capture exception chaining without messages, traceback, or arbitrary classes."""
    if phase not in PHASES or not isinstance(exc,BaseException): raise ValueError('invalid exception input')
    seen=set(); chain=[]
    while exc is not None and len(chain)<8 and id(exc) not in seen:
        seen.add(id(exc))
        category = ('timeout' if isinstance(exc,TimeoutError) else 'permission' if isinstance(exc,PermissionError) else
                    'io' if isinstance(exc,OSError) else 'validation' if isinstance(exc,ValueError) else 'unknown')
        chain.append(category)
        exc=exc.__cause__ if exc.__cause__ is not None else (None if exc.__suppress_context__ else exc.__context__)
    return ExceptionChain(key,phase,tuple(chain),exc is not None)

class Topology:
    """Fixed component dependencies and observed trace edges; never proves cause."""
    def __init__(self, edges):
        self.edges=frozenset(edges)
        if any(type(a) is not str or type(b) is not str or a not in COMPONENTS or b not in COMPONENTS or a==b for a,b in self.edges): raise ValueError('invalid topology')
    def related(self,a,b): return a==b or (a,b) in self.edges
    def analyze(self,key,spans):
        if len(spans)>256: raise ValueError('span bound exceeded')
        by_id={}; conflicts=False
        for s in spans:
            if type(s) is not Span or s.key!=key: raise ValueError('cross-incident span')
            k=(s.trace_id,s.span_id)
            if k in by_id and by_id[k]!=s: conflicts=True
            by_id[k]=s
        observed=set(); candidates=set(); missing=0; invalid=0
        for s in by_id.values():
            if s.parent_id is None: continue
            seen={(s.trace_id,s.span_id)}; current=s
            while current.parent_id is not None:
                k=(current.trace_id,current.parent_id)
                if k in seen: invalid+=1;break
                seen.add(k); parent=by_id.get(k)
                if parent is None: missing+=1;break
                if parent.at_ms>current.at_ms: invalid+=1;break
                if current is s and parent.component!=s.component:
                    observed.add((parent.component,s.component))
                    if parent.error and s.error and (parent.component,s.component) in self.edges: candidates.add(s.component)
                current=parent
        return {'status':'held' if conflicts or invalid else 'partial' if missing else 'observed',
                'configured_edges':len(self.edges),'observed_edges':tuple(sorted(observed)),
                'error_components':tuple(sorted({s.component for s in by_id.values() if s.error})),
                'dependency_candidates':tuple(sorted(candidates)), 'missing_parent_paths':missing,'invalid_paths':invalid,'cause_confirmed':False}

@dataclass(frozen=True)
class Signal:
    tenant: str
    component: str
    metric: str
    status: str
    anomaly: bool = False
    precursor: bool = False
    at_ms: int = 0
    def __post_init__(self):
        if not identifier(self.tenant) or self.component not in COMPONENTS or self.metric not in METRICS or self.status not in ('observed','warming','held_capacity') or type(self.anomaly) is not bool or type(self.precursor) is not bool or (self.anomaly and self.precursor) or (self.status!='observed' and (self.anomaly or self.precursor)) or type(self.at_ms) is not int or self.at_ms<0:
            raise ValueError('invalid statistical signal')

class Statistics:
    """Bounded per-tenant rolling median/MAD; predictive signal is not a diagnosis."""
    def __init__(self, max_series=1000, window=32, minimum=8):
        if not 8<=minimum<=window<=64 or not 1<=max_series<=10000: raise ValueError('invalid bounds')
        self.max_series=max_series;self.window=window;self.minimum=minimum;self._series={};self._lock=Lock()
    def observe(self,tenant,component,metric,value,at_ms=0):
        if not identifier(tenant) or component not in COMPONENTS or metric not in METRICS or not finite_number(value) or type(at_ms) is not int or at_ms<0: raise ValueError('invalid metric')
        if metric in ('cpu_pct','memory_pct') and value>100 or metric=='error_rate' and value>1: raise ValueError('metric range')
        key=(tenant,component,metric)
        with self._lock:
            if key not in self._series:
                if len(self._series)>=self.max_series:return Signal(tenant,component,metric,'held_capacity',at_ms=at_ms)
                self._series[key]=deque(maxlen=self.window)
            series=self._series[key]
            if len(series)<self.minimum:
                series.append(float(value));return Signal(tenant,component,metric,'warming',at_ms=at_ms)
            center=median(series);mad=median(abs(x-center) for x in series)
            floor=0.005 if metric=='error_rate' else 1.0
            scale=max(1.4826*mad,abs(center)*0.05,floor)
            score=abs(value-center)/scale; anomaly=score>=6; precursor=3<=score<6
            # Do not train on anomalous or precursor samples.
            if not anomaly and not precursor:series.append(float(value))
            return Signal(tenant,component,metric,'observed',anomaly,precursor,at_ms)

@dataclass(frozen=True)
class Change:
    tenant: str
    component: str
    kind: str
    at_ms: int
    def __post_init__(self):
        if not identifier(self.tenant) or self.component not in COMPONENTS or self.kind not in CHANGE_KINDS or type(self.at_ms) is not int or self.at_ms<0: raise ValueError('invalid change')

class ChangeStream:
    def __init__(self,capacity=1024):
        if not 1<=capacity<=10000:raise ValueError('invalid capacity')
        self._changes=deque(maxlen=capacity);self._lock=Lock();self._capacity=capacity;self._evictions=0
    def append(self,change):
        if type(change) is not Change:raise ValueError('invalid change')
        with self._lock:
            if len(self._changes)==self._capacity:self._evictions+=1
            self._changes.append(change)
    def correlate(self,key,component,at_ms,topology,window_ms=300000):
        if type(key) is not Incident or component not in COMPONENTS or type(at_ms) is not int or type(window_ms) is not int or not 0<=window_ms<=3600000:raise ValueError('invalid change query')
        with self._lock:
            matched=[c for c in self._changes if c.tenant==key.tenant and 0<=at_ms-c.at_ms<=window_ms and topology.related(component,c.component)]
            incomplete=self._evictions>0
        return {'kinds':tuple(sorted({c.kind for c in matched})), 'count':len(matched),'history_incomplete':incomplete,'cause_confirmed':False}

class StormControl:
    """Thread-safe bounded priority queue. No silent loss, writes or execution."""
    def __init__(self,capacity=1000):
        if not 1<=capacity<=10000:raise ValueError('invalid capacity')
        self._capacity=capacity;self._heap=[];self._pending={};self._serial=0;self._lock=Lock()
    def offer(self,key,priority):
        if type(key) is not Incident or type(priority) is not int or not 0<=priority<=3:raise ValueError('invalid incident')
        with self._lock:
            if key in self._pending:return 'deduplicated' if self._pending[key]==priority else 'held_priority_conflict'
            if len(self._pending)>=self._capacity:return 'held_capacity'
            self._serial+=1;self._pending[key]=priority;heappush(self._heap,(-priority,self._serial,key));return 'queued'
    def pop(self):
        with self._lock:
            if not self._heap:return None
            _,_,key=heappop(self._heap);del self._pending[key];return key

def incident_packet(key,events,spans,topology,change_stream,component,at_ms,signals,chains=(),reviewed_memory=None):
    """Deterministic analysis and compact provider-neutral evidence projection.

    No trace, tenant, incident, credential, raw log, or free-text leaves this function.
    """
    if len(events)>256 or len(signals)>16 or len(chains)>8:raise ValueError('evidence bound exceeded')
    if type(key) is not Incident or type(topology) is not Topology or type(change_stream) is not ChangeStream:raise ValueError('invalid context')
    report=correlate(key,events);graph=topology.analyze(key,spans);changes=change_stream.correlate(key,component,at_ms,topology)
    for s in signals:
        if type(s) is not Signal or s.tenant!=key.tenant or not topology.related(component,s.component) or not 0<=at_ms-s.at_ms<=300000:raise ValueError('cross-tenant, stale or unrelated statistical signal')
    for c in chains:
        if type(c) is not ExceptionChain or c.key!=key:raise ValueError('cross-incident or invalid exception chain')
    if reviewed_memory is not None and type(reviewed_memory) is not ReviewedMemory:raise ValueError('invalid reviewed memory')
    packet={'schema':'hyper-incident-packet-v1','diagnostic':offline_advisory_input(report),
            'observations':report['observations'],'impact':report.get('impact','unknown'), 'root_cause':'unknown',
            'graph_status':graph['status'],'observed_components':graph['error_components'],'trace_edges':graph['observed_edges'],
            'dependency_candidates':graph['dependency_candidates'] if graph['status']!='held' else (), 'missing_parent_paths':graph['missing_parent_paths'],'invalid_paths':graph['invalid_paths'],
            'change_kinds':changes['kinds'],'change_count':changes['count'],'change_history_incomplete':changes['history_incomplete'],
            'anomaly_count':sum(s.anomaly for s in signals),'precursor_count':sum(s.precursor for s in signals),'statistic_incomplete':any(s.status!='observed' for s in signals),
            'exception_categories':tuple({'phase':c.phase,'chain':c.chain,'truncated':c.truncated} for c in chains),'reviewed_reference_available':reviewed_memory is not None and reviewed_memory.lookup(report) is not None,
            'alert_required':bool(report['alert_required'] or graph['status']=='held' or any(s.anomaly for s in signals)),
            'writes_authorized':False,'inference_authorized':False}
    packed=json.dumps(packet,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if len(packed)>MAX_PACKET:raise ValueError('packet bound exceeded')
    return packed

class Engine:
    """Offline bounded components with an explicit alert and queue handoff."""
    def __init__(self,topology, capacity=1000):
        self.topology=topology;self.statistics=Statistics();self.changes=ChangeStream();self.storm=StormControl(capacity);self.alerts=AlertIntents()
        self._session=set();self._session_lock=Lock();self._session_limit=min(10000,capacity*4)
    def assess(self,key,events,spans,component,at_ms,signals=(),chains=(),memory=None):
        packed=incident_packet(key,events,spans,self.topology,self.changes,component,at_ms,signals,chains,memory)
        report=json.loads(packed)
        with self._session_lock:
            if key not in self._session and len(self._session)>=self._session_limit:
                return {'packet':packed,'queue_status':'held_session_capacity','alert_intent':{'kind':'administrator_review_required','incident':key,'delivery':'not_sent'}}
            self._session.add(key)
        queued=self.storm.offer(key,3 if report['alert_required'] else 1)
        # Capacity or priority conflict is explicit, never silent loss.
        alert=self.alerts.next(key,{'alert_required':report['alert_required'] or queued.startswith('held')})
        return {'packet':packed,'queue_status':queued,'alert_intent':alert}
