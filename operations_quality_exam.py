"""Prepare the existing pinned-SSH authority protocol; never dispatch on import/CLI.

Public files only. No private evaluator, local replacement ledger, key access,
remote calls, deployment, provider probing or automatic retries.
"""
import base64
import importlib.util
import json
from pathlib import Path
from hashlib import sha256

import quality_exam_admission as q
from code_investigator import review_request
from operations_oracle_groq_presence import comparison_source_bundle, prepare_comparison_dispatch


ROOT=Path(__file__).resolve().parent


def operator_proof(parts, anchor, now, *, permission_receipt_sha256=None):
    """Trusted operator's approved bounded policy; never inferred from AI output."""
    spec=importlib.util.spec_from_file_location('exam_existing_policy',ROOT/'tests/ai_model_evaluation/budget.py')
    budget=importlib.util.module_from_spec(spec);spec.loader.exec_module(budget)
    proof={k:True for k in ('owner_inference_approved','custody_independently_reviewed',
        'free_plan_confirmed','no_billing_enabled','oracle_inference_approved','synthetic_only',
        'tokenizer_verified','oracle_context_verified','reservation_accounting_approved',
        'evaluator_channel_verified','first_case_permission_discovery_approved','unknown_balance_owner_approved')}
    proof.update(model=q.PRIMARY,approval_scope=q.SCOPE,scope_sha256=q.CONFIG_SHA256,
        historical_calls_sha256=anchor,maximum_exam_calls=3,automatic_retries=0,automatic_fallback=False,
        accounting_policy_sha256=budget.RESERVATION_POLICY_SHA256,
        source_bundle_sha256=parts['bundle_sha256'],manifest_sha256=q.digest(parts['manifest']),expires_at=now+240,
        permission_admission_policy='first-case-authority-receipt-v1',model_permissions_confirmed=False,
        permission_receipt_sha256=permission_receipt_sha256,quota_admission_policy='owner-approved-unknown-balance-v1',
        remaining_quotas_confirmed=False,requests_remaining=None,tokens_remaining_minute=None,
        tokens_remaining_day=None,configured_requests_per_minute=30,configured_requests_per_day=1000,
        configured_tokens_per_minute=8000,configured_tokens_per_day=200000)
    return proof


def components(root=ROOT):
    root=Path(root)
    config=q.prepare((root/'reports/quality-009-dot-public-handoff-20261203.json').read_bytes())
    spec=importlib.util.spec_from_file_location('public_exam_corpus',root/'tests/ai_model_evaluation/corpus.py')
    corpus=importlib.util.module_from_spec(spec);spec.loader.exec_module(corpus)
    public=json.loads((root/'tests/ai_model_evaluation/corpus.json').read_text())
    manifest=json.loads((root/'tests/ai_model_evaluation/manifest.json').read_text())
    # Do not call corpus.load()/investigator_envelope(): they read the old oracle.
    envelopes={e['id']:review_request(corpus.request_for_fixture(e['fixture'])) for e in public['cases']}
    bundle,bundle_hash=comparison_source_bundle(root)
    return {'config':config,'manifest':manifest,'initial_envelopes':envelopes,
        'bundle':bundle,'bundle_sha256':bundle_hash}


def prepare_operation(parts, *, action, expected_calls, approval=None, case=None, verdict=None):
    """Return the reviewed command/stdin only. Caller still needs SSH authorization.

    Enrollment/status/verdict are keyless. Execution requires the complete fresh
    purpose-specific proof, rechecked by the authority before reserve/key read.
    """
    if action not in ('exam-enroll','exam-status','exam-verdict','execute','recover','ack'):
        raise ValueError('Fixed exam authority operations only')
    if type(expected_calls) is not int or not 11<=expected_calls<=14:
        raise ValueError('Preserved contest plus at most three exam attempts required')
    proof=dict(approval or {})
    if action=='execute' and (proof.get('owner_inference_approved') is not True
            or proof.get('reservation_accounting_approved') is not True or proof.get('approval_scope')!=q.SCOPE
            or proof.get('source_bundle_sha256')!=parts['bundle_sha256']):
        raise ValueError('No real execution packet without distinct inference approval')
    spec=importlib.util.spec_from_file_location('exam_existing_budget',ROOT/'tests/ai_model_evaluation/budget.py')
    budget=importlib.util.module_from_spec(spec);spec.loader.exec_module(budget)
    data={'protocol':'filip-guard-comparison-dispatch-v1','action':action,
        'expected_reserved_calls':expected_calls,'manifest':parts['manifest'],'initial_envelopes':parts['initial_envelopes']}
    if action=='exam-enroll':data['exam_config']=parts['config']
    if action in ('execute','recover','ack'):
        if case not in q.IDS:raise ValueError('Exact independent exam case required')
        data.update(model=q.PRIMARY,case_id=case,turn=1)
    if action=='execute':
        counter=budget.ConservativeInputReservation(owner_approved=True)
        payload=parts['config']['cases'][case]['envelope']
        from code_investigator import InvestigationRequest, SourceFile, Evidence
        from advisor_groq import comparison_body
        r=payload['request']
        req=InvestigationRequest(case,tuple(SourceFile(s['path'],s['content']) for s in r['sources']),
            tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in r['observations']),r['available_probes'])
        body,request_hash=comparison_body(req,q.PRIMARY,profile='frozen-v1')
        packet={'body':base64.b64encode(body).decode(),'request_sha256':sha256(body).hexdigest(),
            'investigation_sha256':request_hash,'input_tokens':None,'input_token_reservation':counter(json.loads(body)),
            'input_accounting':budget.RESERVATION_ACCOUNTING,'reserved_tokens':budget.RESERVED_TOKENS_PER_CALL,'network_authority':False}
        data.update(packet=packet,exam_config=parts['config'],token_receipt=counter.receipt(json.loads(body)))
    if action=='exam-verdict':
        if type(verdict) is not dict:raise ValueError('Reviewed evaluator verdict required')
        data.update(verdict)
    if action=='ack':
        if type(verdict) is not dict or set(verdict)!={'response_sha256'}:raise ValueError('Exact retained ACK required')
        data.update(verdict)
    return prepare_comparison_dispatch(parts['bundle'],data,
        expected_bundle_sha256=parts['bundle_sha256'],expected_manifest_sha256=q.digest(parts['manifest']),
        expected_envelopes_sha256=q.digest(parts['initial_envelopes']),admission=proof,
        expected_reservation_policy_sha256=budget.RESERVATION_POLICY_SHA256)


def plan(root=ROOT):
    parts=components(root)
    return {'scope_sha256':parts['config']['sha256'],'source_bundle_sha256':parts['bundle_sha256'],
        'cases':list(q.IDS),'handoff_sha256':q.HANDOFF,'minimum_calls':3,'maximum_exam_calls':3,
        'reserved_tokens_per_call':7096,'maximum_reserved_tokens':21288,'old_total_ceiling':182,
        'old_history_calls':11,'maximum_history_calls_after_exam':14,'automatic_retries':0,
        'automatic_fallback':False,'inference_authorized':False,'dispatch_performed':False,
        'quota_admission_policies':['verified','owner-approved-unknown-balance-v1'],
        'permission_admission_policies':['verified','first-case-authority-receipt-v1'],
        'first_case_permission_discovery_approved':False,
        'unknown_balance_owner_approved':False,
        'approval_must_include':['purpose-bound owner approval','current Free/no billing and quota evidence',
            'reviewed independent evaluator custody','fresh history anchor matching preserved eleven attempts'],
        'evaluator_required_between_calls':True,'quality_009_completed':False}


if __name__=='__main__':
    print(json.dumps(plan(),indent=2,sort_keys=True))



def v2_components(root=ROOT):
    parts=components(root)
    parts['config']=q.prepare_v2((Path(root)/'reports/quality-009-dot-public-handoff-20261203.json').read_bytes())
    return parts


def prepare_v2_operation(parts, *, action, expected_calls, approval, case=None, verdict=None):
    """Prepare ONLY the additive four-total amendment; no dispatch/key access."""
    if (action not in ('exam-v2-enroll','exam-v2-status','exam-v2-verdict','execute','recover','ack')
            or type(expected_calls) is not int or not 13<=expected_calls<=15
            or type(approval) is not dict or approval.get('approval_scope')!=q.V2_SCOPE
            or approval.get('scope_sha256')!=q.V2_CONFIG_SHA256
            or approval.get('owner_inference_approved') is not True
            or approval.get('four_total_attempts_approved') is not True
            or approval.get('source_bundle_sha256')!=parts['bundle_sha256']):
        raise ValueError('Exact reviewed v2 amendment and source binding required')
    q._v2_config(parts['config'])
    spec=importlib.util.spec_from_file_location('v2_existing_budget',ROOT/'tests/ai_model_evaluation/budget.py')
    budget=importlib.util.module_from_spec(spec);spec.loader.exec_module(budget)
    data={'protocol':'filip-guard-comparison-dispatch-v1','action':action,
        'expected_reserved_calls':expected_calls,'manifest':parts['manifest'],'initial_envelopes':parts['initial_envelopes']}
    if action=='exam-v2-enroll':data['exam_config']=parts['config']
    if action in ('execute','recover','ack'):
        if case not in q.V2_TURNS:raise ValueError('Only the two unaccepted defects may use v2')
        data.update(model=q.PRIMARY,case_id=case,turn=q.V2_TURNS[case])
    if action=='execute':
        from code_investigator import InvestigationRequest, SourceFile, Evidence
        from advisor_groq import comparison_body
        r=parts['config']['cases'][case]['envelope']['request']
        req=InvestigationRequest(case,tuple(SourceFile(s['path'],s['content']) for s in r['sources']),
            tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in r['observations']),r['available_probes'])
        body,request_hash=comparison_body(req,q.PRIMARY,profile='documented-v2')
        counter=budget.ConservativeInputReservation(owner_approved=True)
        payload=json.loads(body)
        data.update(exam_config=parts['config'],token_receipt=counter.receipt(payload),
            packet={'body':base64.b64encode(body).decode(),'request_sha256':sha256(body).hexdigest(),
                'investigation_sha256':request_hash,'input_tokens':None,'input_token_reservation':counter(payload),
                'input_accounting':budget.RESERVATION_ACCOUNTING,'reserved_tokens':7096,'network_authority':False})
    if action=='exam-v2-verdict':
        fields={'case_id','turn','candidate_sha256','receipt_sha256','oracle_sha256','evaluator_sha256','accepted'}
        if type(verdict) is not dict or set(verdict)!=fields:raise ValueError('Exact v2 verdict required')
        data.update(verdict)
    if action=='ack':
        if type(verdict) is not dict or set(verdict)!={'response_sha256'}:raise ValueError('Exact retained ACK required')
        data.update(verdict)
    return prepare_comparison_dispatch(parts['bundle'],data,
        expected_bundle_sha256=parts['bundle_sha256'],expected_manifest_sha256=q.digest(parts['manifest']),
        expected_envelopes_sha256=q.digest(parts['initial_envelopes']),admission=dict(approval),
        expected_reservation_policy_sha256=budget.RESERVATION_POLICY_SHA256)
