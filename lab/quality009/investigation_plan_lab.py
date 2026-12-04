"""Offline evidence-request planner. Produces review requirements, never actions.

No live probes, credentials, connectors, authorization grants or executors.
Only fixed, allowlisted evidence requests from the synthetic interpreter.
"""
from root_cause_interpretation_lab import PROBES, CAUSES, SYMPTOMS, PHASE_EVIDENCE, interpret

REQUIREMENTS={
    'authenticated_read_only_diagnostic':(0,'access_review','independent approval of authenticated read-only diagnostic route','approved route and exact scope documented'),
    'verify_reserved_slot_identity':(1,'metadata_review','sanitized slot identity and run binding','exact slot/run binding independently verified'),
    'verify_diagnostic_integrity':(2,'metadata_review','sanitized diagnostic presence and integrity result','integrity and request binding verified or explicitly missing'),
    'verify_receipt_presence':(2,'metadata_review','sanitized receipt presence and integrity result','receipt present/absent verified; no ACK'),
    'reconcile_conflicting_evidence':(0,'evidence_review','conflicting observations and their provenance','conflict reconciled independently or held'),
    'reconcile_counterfactuals':(0,'evidence_review','contradictory isolated test observations','inconsistency resolved or held'),
    'bind_authority_failure_to_same_intervention':(1,'evidence_review','incident/intervention/time-window linkage','authority observation tied to same intervention or left unbound'),
    'verify_before_after_artifact_binding':(2,'evidence_review','sanitized before/after artifact provenance','same intervention and window independently verified'),
    'reconcile_competing_failure_phase':(2,'evidence_review','independent observations for competing phases','alternative explanation excluded or retained as hypothesis'),
    'verify_diagnostic_presence':(1,'metadata_review','sanitized diagnostic presence result','presence or absence recorded'),
    'verify_exact_failure_phase':(2,'metadata_review','allowlisted phase observation','phase independently verified or unknown'),
    'verify_symptom_state':(1,'evidence_review','verified symptom observation','affected operation and symptom state resolved'),
    'reproduce_symptom_in_fixture':(3,'synthetic_review','existing isolated fixture reproduction evidence','same symptom reproduced only in synthetic fixture'),
    'isolate_independent_causes':(2,'evidence_review','candidate-specific observations','alternative causes separated or uncertainty retained'),
    'separate_candidate_specific_evidence':(2,'evidence_review','evidence attributed to each candidate','no shared symptom used as proof of unique cause'),
    'verify_independent_counterfactual_artifacts':(3,'synthetic_review','existing isolated counterfactual artifacts','independent linkage verified or held'),
    'investigate_new_cause_with_independent_evidence':(2,'evidence_review','independent observations outside current catalogue','new hypothesis reviewed, not declared proven'),
    'capture_failure_phase_and_time_window':(1,'evidence_review','sanitized phase and time-window observation','phase and incident window established or unknown'),
    'compare_verified_component_state_with_baseline':(2,'evidence_review','verified component-state comparison','difference measured without assuming causality'),
    'inspect_related_dependency_observations':(2,'evidence_review','sanitized related dependency observations','association distinguished from cause'),
}
for _name in PHASE_EVIDENCE.values():
    REQUIREMENTS[_name]=(2,'metadata_review','phase-specific allowlisted observation','independent phase evidence verified or missing')
for _name in PROBES:
    REQUIREMENTS[_name]=(2,'synthetic_review','missing typed fixture observation','existing verified fixture fact supplied; no live probe')
for _name in SYMPTOMS:
    REQUIREMENTS[_name]=(1,'evidence_review','missing symptom observation','symptom state verified or unknown')
for _cause in CAUSES:
    REQUIREMENTS['verify_isolated_counterfactual_'+_cause]=(3,'synthetic_review','existing candidate-specific counterfactual artifact','isolated effect verified in synthetic fixture only')

def build_investigation_plan(result):
    """Prioritized requirements with explicit hold/stop boundaries, no execution."""
    base={'schema':'synthetic-investigation-plan-v1','steps':(), 'writes_authorized':False,'inference_authorized':False,'live_access_authorized':False}
    if type(result) is not dict or result.get('status') not in ('unknown','held_conflict','normal','confirmed_in_fixture'):
        return {**base,'status':'held_invalid_result'}
    needs=result.get('required_evidence')
    if type(needs) not in (tuple,list) or len(needs)>32 or any(type(n) is not str or n not in REQUIREMENTS for n in needs):
        return {**base,'status':'held_unknown_requirement'}
    if result['status'] in ('normal','confirmed_in_fixture'):
        if needs:return {**base,'status':'held_inconsistent_result'}
        return {**base,'status':'no_investigation_required_in_fixture'}
    if not needs:return {**base,'status':'held_missing_evidence_request'}
    access_block='authenticated_read_only_diagnostic' in needs
    steps=[]
    for name in sorted(set(needs),key=lambda n:(REQUIREMENTS[n][0],n)):
        priority,kind,artifact,acceptance=REQUIREMENTS[name]
        # A blocked access boundary takes precedence. No request in this plan
        # authorizes acquiring real data or running a live diagnostic.
        state='review_required'
        if access_block:state='blocked_pending_distinct_approval' if name=='authenticated_read_only_diagnostic' else 'deferred_until_access_review'
        steps.append({'priority':priority,'requirement':name,'kind':kind,'artifact':artifact,'acceptance':acceptance,'state':state})
    return {**base,'status':'blocked_access' if access_block else 'evidence_review_required','steps':tuple(steps),'stop_condition':'unverified_missing_or_conflicting_evidence_remains_unknown'}

def assess_with_plan(key,facts,events=()):
    result=interpret(key,facts,events)
    return {'diagnosis':result,'investigation_plan':build_investigation_plan(result)}
