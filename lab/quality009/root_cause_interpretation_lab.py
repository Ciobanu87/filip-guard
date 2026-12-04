"""Conservative deterministic interpretation of *synthetic* verified observations.

No live probes, credentials, provider calls, repair execution, or deployment hooks.
The trusted lab harness supplies typed facts; these are not an authentication API.
"""
from dataclasses import dataclass
from incident_diagnostics_lab import Incident, identifier, correlate

PROBES = {'config_present':'configuration_missing','capacity_available':'capacity_exhausted',
          'version_compatible':'version_mismatch','dependency_ready':'dependency_unavailable'}
CAUSES = frozenset(PROBES.values())
SOURCES = {'monitor','probe','counterfactual','controller'}
SYMPTOMS = frozenset({'operation_failed','response_delayed','dependency_error'})

@dataclass(frozen=True)
class Fact:
    key: Incident
    evidence_id: str
    source: str
    name: str
    value: bool
    def __post_init__(self):
        allowed = set(PROBES)|SYMPTOMS|{'symptom_reproduced'}|{'isolated_recovery_'+c for c in CAUSES}
        if type(self.key) is not Incident or not identifier(self.evidence_id) or self.source not in SOURCES or self.name not in allowed or type(self.value) is not bool:
            raise ValueError('invalid synthetic evidence')

def _credible(fact):
    if fact.name in PROBES: return fact.source == 'probe'
    if fact.name in SYMPTOMS or fact.name == 'symptom_reproduced': return fact.source == 'monitor'
    return fact.source == 'counterfactual'

def interpret(key, facts, events=()):
    """Return a fixture-bounded finding, or abstain and request specific evidence.

    A failed symptom or timestamp correlation alone can never prove a cause.
    Unknown real-world causes remain out of scope even when a fixture confirms.
    """
    if type(key) is not Incident or len(facts)>256 or len(events)>256:
        raise ValueError('invalid incident or evidence limit')
    seen={}; values={}; conflict=False; ignored=0
    for f in facts:
        if type(f) is not Fact or f.key!=key: raise ValueError('cross-incident evidence')
        # Untrusted advisory duplicates cannot manufacture an evidence conflict.
        if not _credible(f):ignored+=1;continue
        identity=(f.source,f.evidence_id)
        if identity in seen:
            if seen[identity]!=f: conflict=True
            continue
        seen[identity]=f
        if f.name in values and values[f.name]!=f.value: conflict=True
        values[f.name]=f.value
    observed=correlate(key,events)
    symptoms=tuple(sorted(s for s in SYMPTOMS if values.get(s) is True))
    result={'status':'unknown','root_cause':'unknown','hypotheses':(), 'required_evidence':(),
            'confirmed_scope':'none','symptoms':symptoms,'ignored_untrusted':ignored,'alert_required':bool(symptoms or observed.get('alert_required')),
            'writes_authorized':False,'inference_authorized':False}
    if conflict or observed['status']=='held_conflicting_evidence':
        result.update(status='held_conflict',required_evidence=('reconcile_conflicting_evidence',),alert_required=True);return result
    missing=tuple(sorted(p for p in PROBES if p not in values))
    candidates=tuple(sorted(PROBES[p] for p in PROBES if values.get(p) is False))
    result['hypotheses']=candidates
    successful={c for c in CAUSES if values.get('isolated_recovery_'+c) is True}
    ruled_out={PROBES[p] for p in PROBES if values.get(p) is True}
    if successful & ruled_out or (all(values.get(s) is False for s in SYMPTOMS) and (successful or values.get('symptom_reproduced') is True)):
        result.update(status='held_conflict',required_evidence=('reconcile_counterfactuals',),alert_required=True);return result
    # A verified normal state does not emit a false alarm merely on an advisory.
    if not symptoms and all(values.get(s) is False for s in SYMPTOMS) and not missing and not candidates and not observed.get('alert_required') and values.get('symptom_reproduced') is not True:
        result.update(status='normal',alert_required=False);return result
    if not symptoms:
        result['required_evidence']=tuple(sorted(set(missing)|{s for s in SYMPTOMS if s not in values}|{'verify_symptom_state'}));return result
    if missing:
        result['required_evidence']=missing;return result
    if len(candidates)!=1:
        result['required_evidence']=('isolate_independent_causes',) if candidates else ('investigate_new_cause_with_independent_evidence',);return result
    candidate=candidates[0]
    required=[]
    if values.get('symptom_reproduced') is not True:required.append('reproduce_symptom_in_fixture')
    if values.get('isolated_recovery_'+candidate) is not True:required.append('verify_isolated_counterfactual_'+candidate)
    # A second successful counterfactual contradicts unique attribution.
    if any(values.get('isolated_recovery_'+c) is True for c in CAUSES-{candidate}):
        result.update(status='held_conflict',required_evidence=('reconcile_counterfactuals',),alert_required=True);return result
    if required:result['required_evidence']=tuple(required);return result
    result.update(status='confirmed_in_fixture',root_cause=candidate,confirmed_scope='synthetic_catalogue_only',required_evidence=())
    return result

def interpret_many(entries):
    """Independent incident scopes, bounded batch; never mix evidence across tenants."""
    if len(entries)>1000: raise ValueError('batch capacity exceeded')
    out={}
    for key,facts,events in entries:
        if key in out: raise ValueError('duplicate incident in batch')
        out[key]=interpret(key,facts,events)
    return out
