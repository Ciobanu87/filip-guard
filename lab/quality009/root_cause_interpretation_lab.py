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

PHASE_EVIDENCE = {
    'credential':'verified_local_credential_phase_metadata',
    'transport':'verified_transport_phase_metadata',
    'http':'verified_http_status_and_allowlisted_provider_code',
    'response_validation':'verified_response_validation_metadata',
    'journal_receipt':'verified_journal_and_receipt_integrity',
    'admission':'verified_admission_phase_metadata',
    'unknown':'verified_exact_failure_phase',
}

def _additional_evidence(events):
    """Fixed requests only, never commands or authorization to obtain evidence."""
    needed=set()
    for event in events:
        if event.kind=='phase_failure' and event.source=='authority':
            needed.update(('bind_authority_failure_to_same_intervention','verify_before_after_artifact_binding',
                           'reconcile_competing_failure_phase',PHASE_EVIDENCE[event.phase]))
        elif event.kind=='access_blocked':
            needed.update(('authenticated_read_only_diagnostic','verify_reserved_slot_identity','verify_diagnostic_integrity','verify_receipt_presence'))
        elif event.kind=='diagnostic_missing':
            needed.update(('verify_diagnostic_presence','verify_exact_failure_phase'))
    return tuple(sorted(needed))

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
    additional=_additional_evidence(events)
    authority_failure=any(e.kind=='phase_failure' and e.source=='authority' for e in events)
    symptoms=tuple(sorted(s for s in SYMPTOMS if values.get(s) is True))
    result={'status':'unknown','root_cause':'unknown','hypotheses':(), 'required_evidence':additional,
            'confirmed_scope':'none','symptoms':symptoms,'ignored_untrusted':ignored,'alert_required':bool(symptoms or observed.get('alert_required')),
            'writes_authorized':False,'inference_authorized':False}
    if conflict or observed['status']=='held_conflicting_evidence':
        result.update(status='held_conflict',required_evidence=tuple(sorted(set(additional)|{'reconcile_conflicting_evidence'})),alert_required=True);return result
    missing=tuple(sorted(p for p in PROBES if p not in values))
    candidates=tuple(sorted(PROBES[p] for p in PROBES if values.get(p) is False))
    result['hypotheses']=candidates
    successful={c for c in CAUSES if values.get('isolated_recovery_'+c) is True}
    ruled_out={PROBES[p] for p in PROBES if values.get(p) is True}
    if successful & ruled_out or (all(values.get(s) is False for s in SYMPTOMS) and (successful or values.get('symptom_reproduced') is True)):
        result.update(status='held_conflict',required_evidence=tuple(sorted(set(additional)|{'reconcile_counterfactuals'})),alert_required=True);return result
    # A verified normal state does not emit a false alarm merely on an advisory.
    if not symptoms and all(values.get(s) is False for s in SYMPTOMS) and not missing and not candidates and not additional and not observed.get('alert_required') and values.get('symptom_reproduced') is not True:
        result.update(status='normal',alert_required=False);return result
    if not symptoms:
        result['required_evidence']=tuple(sorted(set(additional)|set(missing)|{s for s in SYMPTOMS if s not in values}|{'verify_symptom_state'}));return result
    if missing:
        result['required_evidence']=tuple(sorted(set(additional)|set(missing)));return result
    if len(candidates)!=1:
        needs=({'isolate_independent_causes','separate_candidate_specific_evidence','verify_independent_counterfactual_artifacts'} if candidates else
               {'investigate_new_cause_with_independent_evidence','capture_failure_phase_and_time_window','compare_verified_component_state_with_baseline','inspect_related_dependency_observations'})
        result['required_evidence']=tuple(sorted(set(additional)|needs));return result
    candidate=candidates[0]
    required=[]
    if values.get('symptom_reproduced') is not True:required.append('reproduce_symptom_in_fixture')
    if values.get('isolated_recovery_'+candidate) is not True:required.append('verify_isolated_counterfactual_'+candidate)
    # A second successful counterfactual contradicts unique attribution.
    if any(values.get('isolated_recovery_'+c) is True for c in CAUSES-{candidate}):
        result.update(status='held_conflict',required_evidence=tuple(sorted(set(additional)|{'reconcile_counterfactuals'})),alert_required=True);return result
    # Current fixture facts do not contain a verified intervention/time/artifact
    # binding for authority events. Even a matching phase is not proof of causal
    # membership. Preserve uncertainty rather than inventing a linkage.
    if additional or required or authority_failure:
        result['required_evidence']=tuple(sorted(set(additional)|set(required)));return result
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
