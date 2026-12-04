"""Offline synthetic incident triage; no provider, notification, or repair execution.

Input must come from an already authenticated, integrity-checked local adapter.
That adapter is deliberately not implemented here. Nothing grants live access.
"""
from dataclasses import dataclass
from threading import Lock
import re

from quality009_failure_lab import STAGES, CODES, PROVIDER_CODES

PHASES = frozenset({'admission','credential','transport','http','response_validation','journal_receipt','unknown'})
KINDS = frozenset({'admission_ok','reservation','stopped','phase_failure','diagnostic_missing','receipt_retained','access_blocked'})
SOURCES = frozenset({'controller','authority','operator'})
HYPOTHESES = frozenset({'credential','transport','http','response_validation','journal_receipt','unknown'})
RULES = {
    ('credential','key_not_found'): ('local_credential_missing','verify_authorized_credential_configuration','validate_presence_before_admission'),
    ('credential','key_invalid'): ('local_credential_invalid','review_authorized_credential_configuration','validate_format_before_admission'),
    ('transport','dns_failed'): ('dns_resolution_failed','review_approved_dns_configuration','monitor_resolution_health'),
    ('transport','tls_failed'): ('tls_validation_failed','review_certificate_and_hostname_configuration','monitor_certificate_validity'),
    ('response_validation','invalid_json'): ('local_json_rejected','inspect_sanitized_contract_diagnostics','offline_contract_regression'),
    ('journal_receipt','response_rejected'): ('journal_or_receipt_phase_failed','inspect_read_only_receipt_integrity','verify_receipt_persistence_offline'),
}

def identifier(value):
    return type(value) is str and re.fullmatch('[a-zA-Z0-9_-]{1,64}', value) is not None

@dataclass(frozen=True)
class Incident:
    tenant: str
    incident: str
    run: int
    def __post_init__(self):
        if not identifier(self.tenant) or not identifier(self.incident) or type(self.run) is not int or self.run <= 0:
            raise ValueError('invalid incident identity')

@dataclass(frozen=True)
class Event:
    key: Incident
    event_id: str
    source: str
    kind: str
    at_ms: int
    phase: str = 'unknown'
    stage: str = 'unknown'
    code: str = 'unknown'
    http: int | None = None
    provider_code: str | None = None
    def __post_init__(self):
        if (type(self.key) is not Incident or not identifier(self.event_id) or self.source not in SOURCES or self.kind not in KINDS
                or type(self.at_ms) is not int or self.at_ms < 0 or self.phase not in PHASES or self.stage not in STAGES or self.code not in CODES):
            raise ValueError('invalid structured event')
        if self.http is not None and (type(self.http) is not int or not 100 <= self.http <= 599): raise ValueError('invalid HTTP metadata')
        if self.provider_code is not None and self.provider_code not in PROVIDER_CODES: raise ValueError('invalid provider code')
        if self.kind != 'phase_failure' and (self.phase != 'unknown' or self.stage != 'unknown' or self.code != 'unknown' or self.http is not None or self.provider_code is not None):
            raise ValueError('unexpected causal metadata')

def correlate(key, trusted_events):
    """Only exact-key events from trusted adapter; dedup and conflict fail closed."""
    unique = {}
    for event in trusted_events:
        if type(event) is not Event or event.key != key:
            raise ValueError('cross-incident or invalid evidence')
        k = (event.source, event.event_id)
        if k in unique and unique[k] != event:
            return {'status':'held_conflicting_evidence','cause':'unknown','alert_required':True,'observations':(), 'hypotheses':()}
        unique[k] = event
    events = tuple(sorted(unique.values(), key=lambda e:(e.at_ms,e.source,e.event_id)))
    observations = tuple(dict.fromkeys(e.kind for e in events))
    # Public/controller/operator reports establish observations but cannot
    # establish a private authority phase or prove the underlying cause.
    failures = [e for e in events if e.kind == 'phase_failure' and e.source == 'authority']
    facts = {(e.phase,e.stage,e.code,e.http,e.provider_code) for e in failures}
    r = {'status':'triaged','observations':observations,'cause':'unknown','phase':'unknown','impact':'unknown','remediation':'inspect_authorized_evidence','prevention':'capture_distinct_phases','hypotheses':(), 'alert_required':any(e.kind in ('stopped','access_blocked','phase_failure') for e in events)}
    if 'stopped' in observations:
        r['impact']='operation_not_accepted'
    if 'reservation' in observations:
        r['reservation_observed']=True
    if len(facts) > 1:
        r['status']='held_conflicting_evidence';r['alert_required']=True;return r
    if not facts:
        if 'stopped' in observations: r['hypotheses']=tuple(sorted(HYPOTHESES-{'unknown'}))
        return r
    phase,stage,code,http,provider=next(iter(facts))
    r.update(phase=phase,stage=stage,code=code)
    if http is not None: r['http_status']=http
    if provider is not None: r['provider_code']=provider
    if phase == 'http' and stage == 'http' and http == 400 and provider == 'json_validate_failed':
        r.update(finding='provider_rejected_generation_or_contract',remediation='inspect_authorized_contract_evidence',prevention='validate_contract_offline',hypotheses=('response_validation','unknown'))
    elif (phase,code) in RULES and phase != 'journal_receipt':
        cause,action,prevention=RULES[phase,code]
        # A typed phase failure demonstrates the immediate failure mode, not
        # an upstream root cause. Keep the root cause explicitly unknown.
        r.update(finding=cause,remediation=action,prevention=prevention)
    elif (phase,code) in RULES:
        finding,action,prevention=RULES[phase,code];r.update(finding=finding,remediation=action,prevention=prevention)
    else:
        r['hypotheses']=(phase,) if phase in HYPOTHESES else ('unknown',)
    return r

def correlate_many(events):
    groups={}
    for event in events:
        if type(event) is not Event: raise ValueError('invalid evidence')
        groups.setdefault(event.key,[]).append(event)
    return {key:correlate(key,items) for key,items in groups.items()}

def events_from_lab_projection(key, projection, at_ms):
    """Consume only trusted output of the existing synthetic read-only lab.

    Historic generic stage/code are not rewritten as a precise root cause.
    A caller must not pass arbitrary unverified JSON to this adapter.
    """
    if type(projection) is not dict or projection.get('schema')!='lab-failure-metadata-v1' or projection.get('run')!=key.run:
        raise ValueError('invalid lab projection')
    events=[]
    if projection.get('state') in ('failed','reserved'):
        events.append(Event(key,'lab-reservation','authority','reservation',at_ms))
    if projection.get('diagnostic_present') is False:
        events.append(Event(key,'lab-missing','authority','diagnostic_missing',at_ms))
    if projection.get('diagnostic_present') is True:
        if projection.get('diagnostic_integrity') is not True: raise ValueError('unverified diagnostic')
        stage,code=projection.get('stage'),projection.get('code')
        phase='unknown'
        if stage=='http':phase='http'
        elif stage in ('connect','send','read') and code in ('dns_failed','tls_failed','connection_failed','network_failed','timeout'):phase='transport'
        events.append(Event(key,'lab-failure','authority','phase_failure',at_ms,phase,stage,code,projection.get('http_status'),projection.get('provider_code')))
    if projection.get('receipt_present') is True:
        if projection.get('receipt_integrity') is not True: raise ValueError('unverified receipt')
        events.append(Event(key,'lab-receipt','authority','receipt_retained',at_ms))
    return tuple(events)

def offline_advisory_input(result):
    # No identifiers, raw logs, files, free text, credentials, or payloads.
    out={}
    for key,allowed in (('phase',PHASES),('stage',STAGES),('code',CODES),('provider_code',PROVIDER_CODES)):
        value=result.get(key)
        if type(value) is str and value in allowed: out[key]=value
    http=result.get('http_status')
    if type(http) is int and 100<=http<=599: out['http_status']=http
    ideas=result.get('hypotheses',())
    if type(ideas) in (tuple,list) and len(ideas)<=len(HYPOTHESES) and all(type(v) is str and v in HYPOTHESES for v in ideas): out['hypotheses']=tuple(ideas)
    return out

def accept_offline_advisory(result, candidate):
    """Stub contract for GPT-OSS; no call, no fallback, no write or proof."""
    if candidate is None: return {'status':'unavailable','hypotheses':()}
    if type(candidate) is not dict or set(candidate) != {'hypotheses'} or type(candidate['hypotheses']) is not list:
        return {'status':'rejected','hypotheses':()}
    ideas=candidate['hypotheses']
    if len(ideas)>5 or any(type(v) is not str or v not in HYPOTHESES for v in ideas) or len(set(ideas))!=len(ideas):
        return {'status':'rejected','hypotheses':()}
    return {'status':'hypotheses_only','hypotheses':tuple(ideas),'cause_unchanged':result.get('cause','unknown')=='unknown'}

class AlertIntents:
    """Thread-safe, in-memory dedupe. Does not send notifications."""
    def __init__(self): self._seen=set();self._lock=Lock()
    def next(self,key,result):
        if not result.get('alert_required'): return None
        with self._lock:
            if key in self._seen: return None
            self._seen.add(key)
        return {'kind':'administrator_review_required','incident':key,'delivery':'not_sent'}

class ReviewedMemory:
    """Synthetic reviewed patterns only; never treats similarity as proof."""
    def __init__(self, trusted_reviewed_patterns):
        # Trusted harness supplies only exact enum patterns and review IDs.
        self._patterns={}
        for phase,code,review_id in trusted_reviewed_patterns:
            if (phase,code) not in RULES or not identifier(review_id): raise ValueError('unreviewed or unknown pattern')
            self._patterns[(phase,code)]=review_id
    def lookup(self,result):
        rule=(result.get('phase'),result.get('code'))
        if rule not in self._patterns or result.get('status')!='triaged' or 'finding' not in result: return None
        return {'review_reference':self._patterns[rule],'remediation':RULES[rule][1],'status':'reference_only_not_authorization'}
