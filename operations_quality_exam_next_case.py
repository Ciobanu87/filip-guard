"""Register an owner-relayed independent verdict, then at most one next case.

Reuses the original broker/SQLite/SSH and immutable receipts. No inference retry,
fallback, case-one replay, automatic third case or public-registry trust.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import time

import quality_exam_admission as q
from operations_quality_exam import components, prepare_operation, operator_proof
from operations_quality_exam_case1 import BUNDLE, COMMAND
from operations_oracle_groq_presence import dispatch_comparison
from operations_oracle_ssh_probe import ComparisonDispatchHeld

REQUEST=Path('deployment/quality-009-next-case-request.json')


def reviewed_verdict(parts, request, prior, forwarded):
    case=request['case_id'];index=q.IDS.index(case)
    if index not in (1,2) or request.get('owner_private_relay_verified') is not True:
        raise ValueError('Authenticated owner relay for the immediate previous case required')
    previous=q.IDS[index-1];receipt=prior['receipt'];patches=receipt.get('candidate',{}).get('patches',[])
    if len(patches)!=1 or prior.get('case_id')!=previous or receipt.get('case_id')!=previous:
        raise ValueError('Exact previous candidate required')
    sealed=parts['config']['cases'][previous]
    expected={'case_id':previous,'accepted':True,'scope_sha256':q.CONFIG_SHA256,
        'receipt_sha256':q.digest(receipt),'response_sha256':receipt['response_sha256'],
        'candidate_sha256':sha256(patches[0]['replacement'].encode()).hexdigest(),
        'oracle_sha256':sealed['oracle_sha256'],'evaluator_sha256':sealed['evaluator_sha256']}
    if (prior.get('receipt_sha256')!=expected['receipt_sha256']
            or type(forwarded.get('accepted')) is not bool
            or any(forwarded.get(k)!=v for k,v in expected.items())):
        raise ValueError('Owner-relayed verdict differs from exact retained candidate or seals')
    return {k:expected[k] for k in ('case_id','accepted','candidate_sha256','oracle_sha256','evaluator_sha256')}


def run(request_path=REQUEST, *, output=None, dispatch=dispatch_comparison, clock=time.time):
    if (os.environ.get('FG_QUALITY_EXAM_AUTHORIZED')!='1'
            or os.environ.get('FG_OCI_COMPARISON_AUTHORIZED')!='1'
            or os.environ.get('GITHUB_REPOSITORY')!='Ciobanu87/filip-guard'
            or os.environ.get('GITHUB_REF')!='refs/heads/filip-guard-development'):
        raise ValueError('Existing live exam authorization required')
    request=json.loads(Path(request_path).read_text())
    if (request.get('owner_approved') is not True or request.get('launch_authorization_consumed') is not False
            or request.get('maximum_exam_calls')!=3 or request.get('maximum_calls_this_job')!=1
            or request.get('automatic_retries')!=0 or request.get('automatic_fallback') is not False
            or request.get('budget_lei')!=0 or request.get('case_id') not in q.IDS[1:]):
        raise ValueError('Exact unconsumed bounded continuation required')
    case=request['case_id'];index=q.IDS.index(case);before=11+index
    output=Path(output or f'reports/quality-009-live-case{index+1}-20261203.json')
    parts=components()
    command,_=prepare_operation(parts,action='exam-enroll',expected_calls=11)
    if parts['bundle_sha256']!=BUNDLE or sha256(command.encode()).hexdigest()!=COMMAND:
        raise ValueError('Previously CI-validated runtime required')
    prior=json.loads(Path(request['prior_receipt_path']).read_text())
    forwarded=json.loads(Path(request['owner_verdict_path']).read_text())
    verdict=reviewed_verdict(parts,request,prior,forwarded)
    result={'schema':'quality-009-real-next-case-v1','case_id':case,'model':q.PRIMARY,
        'scope_sha256':q.CONFIG_SHA256,'source_bundle_sha256':BUNDLE,'maximum_new_attempts':1,
        'maximum_exam_attempts':3,'automatic_retries':0,'automatic_fallback':False,'budget_lei':0,
        'key_exported':False,'inference_dispatch_started':False,'confirmed_new_attempts':0,
        'prior_verdict_registered':False,'evaluator_verdict':None,'next_case_authorized':False,
        'status':'keyless-verdict-admission'}
    def save():
        output.parent.mkdir(parents=True,exist_ok=True)
        tmp=output.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');tmp.replace(output)
    def operation(action, expected_calls, **kwargs):
        command,payload=prepare_operation(parts,action=action,expected_calls=expected_calls,**kwargs)
        return dispatch(command,payload)
    save()
    try:
        state=operation('exam-status',before)
        permission=state.get('first_case_permission_evidence') or {}
        first=json.loads(Path('reports/quality-009-live-case1-20261203.json').read_text())
        if (state.get('scope_sha256')!=q.CONFIG_SHA256
                or state.get('historical_calls_sha256')!=first['historical_calls_sha256']
                or state.get('ledger',{}).get('reserved_calls')!=before
                or permission.get('receipt_sha256')!=first['receipt_sha256']
                or permission.get('response_sha256')!=first['receipt']['response_sha256']):
            raise ValueError('Original authority and first permission receipt must match')
        # Fresh proof is trusted operator input. The public model/verdict cannot
        # set this flag; the owner explicitly forwarded the private verdict.
        proof=operator_proof(parts,state['historical_calls_sha256'],clock(),
            permission_receipt_sha256=permission['receipt_sha256'])
        proof['trusted_evaluator_channel']=True
        registered=operation('exam-verdict',before,approval=proof,verdict=verdict)
        if (registered.get('scope_sha256')!=q.CONFIG_SHA256
                or registered.get('ledger',{}).get('reserved_calls')!=before):
            raise ValueError('Verdict registration not confirmed')
        result.update(prior_verdict_registered=True,prior_case_verdict=verdict,
            historical_calls_sha256=state['historical_calls_sha256'],status='prior-verdict-registered')
        save()
        # Existing broker enforces >=61 s, global ceiling, all previous immutable
        # positive verdicts, reservations and one attempt per fixed case ID.
        result.update(status='single-dispatch-started',inference_dispatch_started=True,confirmed_new_attempts=None)
        save()
        receipt=operation('execute',before,approval=proof,case=case)
        if (receipt.get('status')!='received-awaiting-client-ack' or receipt.get('model')!=q.PRIMARY
                or receipt.get('case_id')!=case or receipt.get('turn')!=1):
            raise ValueError('Exact durable next-case receipt required')
        result.update(status='receipt-retained-awaiting-ack',confirmed_new_attempts=1,
            receipt=receipt,receipt_sha256=q.digest(receipt),total_exam_attempts=index+1)
        save()
        ack=operation('ack',before+1,case=case,verdict={'response_sha256':receipt['response_sha256']})
        if ack.get('status')!='comparison-response-acknowledged':raise ValueError('ACK uncertain; stop')
        result.update(acknowledged=True,status='awaiting-independent-Dot-verdict'
            if (receipt.get('candidate') or {}).get('status')=='proposed_patch' else 'stopped-non-candidate')
        save();return result
    except Exception as error:
        result['status']='stopped-at-first-error' if result['inference_dispatch_started'] else 'stopped-keyless-admission'
        result['automatic_recovery_or_retry']=False
        if type(error) is ComparisonDispatchHeld:
            result.update(failure_code=error.failure_code,failed_operation_dispatch_state=error.dispatch_state)
            if error.dispatch_state=='not_reserved' and result['confirmed_new_attempts'] is None:
                result.update(status='stopped-before-reservation',confirmed_new_attempts=0)
        save()
        raise ValueError('Continuation stopped; no inference retry') from None


# New pins never replace BUNDLE/COMMAND of the original stopped campaign.
V2_BUNDLE = 'b6dc149ebcdc7062c765fd8490966f130f53119baa14164812141b5bebd3fb41'


def validate_v2_request(parts, request, now):
    import math
    gates=('owner_approved','four_total_attempts_approved','single_case2_v2_attempt_approved',
        'resume_after_stop_approved','free_plan_currently_verified','no_billing_enabled',
        'v2_custody_confirmed','evaluator_channel_verified')
    if (type(request) is not dict or any(request.get(g) is not True for g in gates)
            or request.get('launch_authorization_consumed') is not False
            or type(request.get('maximum_exam_calls')) is not int or request['maximum_exam_calls']!=4
            or type(request.get('maximum_calls_this_job')) is not int or request['maximum_calls_this_job']!=1
            or type(request.get('automatic_retries')) is not int or request['automatic_retries']!=0
            or request.get('automatic_fallback') is not False
            or type(request.get('budget_lei')) is not int or request['budget_lei']!=0
            or request.get('case_id') not in q.V2_TURNS
            or request.get('scope_sha256')!=q.V2_CONFIG_SHA256
            or request.get('source_bundle_sha256')!=parts['bundle_sha256']
            or parts['bundle_sha256']!=V2_BUNDLE):
        raise ValueError('Approved exact v2 scope, fresh Free/quota and independent custody required')
    checked=request.get('account_evidence_at')
    if type(checked) not in (int,float) or not math.isfinite(checked) or not 0<=now-checked<=300:
        raise ValueError('Current verified account evidence required; historical screenshots are not current quota')
    policy=request.get('quota_admission_policy','verified')
    if policy=='owner-approved-unknown-balance-v1':
        if (request.get('unknown_balance_owner_approved') is not True
                or request.get('remaining_quotas_confirmed') is not False
                or any(request.get(k) is not None for k in
                    ('requests_remaining','tokens_remaining_minute','tokens_remaining_day'))):
            raise ValueError('Existing unknown-balance consent required; no invented balance')
        for field,minimum in (('configured_requests_per_minute',1),('configured_requests_per_day',2),
                ('configured_tokens_per_minute',7096),('configured_tokens_per_day',14192)):
            if type(request.get(field)) is not int or request[field]<minimum:
                raise ValueError('Insufficient configured quotas for supplement')
        return
    if policy!='verified' or request.get('remaining_quotas_confirmed') is not True:
        raise ValueError('Verified quota or explicit approved unknown-balance policy required')
    minimum_calls=2 if request['case_id']==q.IDS[1] else 1
    for field,minimum in (('requests_remaining',minimum_calls),('tokens_remaining_minute',7096),
                            ('tokens_remaining_day',minimum_calls*7096)):
        if type(request.get(field)) is not int or request[field]<minimum:
            raise ValueError('Verified quota insufficient for remaining supplement')


def reviewed_v2_verdict(parts, prior, forwarded, *, trusted_channel=False):
    if trusted_channel is not True or type(forwarded) is not dict:
        raise ValueError('Authenticated independent private verdict relay required')
    receipt=prior['receipt'];case=receipt.get('case_id');turn=receipt.get('turn')
    patches=(receipt.get('candidate') or {}).get('patches',[])
    if case!=q.IDS[1] or turn!=2 or len(patches)!=1 or prior.get('acknowledged') is not True:
        raise ValueError('Acknowledged case2 v2 candidate required')
    c=parts['config']['cases'][case]
    expected={'case_id':case,'turn':turn,'accepted':True,'scope_sha256':q.V2_CONFIG_SHA256,
        'receipt_sha256':q.digest(receipt),'response_sha256':receipt['response_sha256'],
        'candidate_sha256':sha256(patches[0]['replacement'].encode()).hexdigest(),
        'oracle_sha256':c['oracle_sha256'],'evaluator_sha256':c['evaluator_sha256']}
    if (prior.get('receipt_sha256')!=expected['receipt_sha256']
            or type(forwarded.get('accepted')) is not bool
            or any(forwarded.get(k)!=v for k,v in expected.items())):
        raise ValueError('Private verdict differs from exact v2 candidate/receipt/seals')
    return {k:expected[k] for k in ('case_id','turn','accepted','receipt_sha256',
                                   'candidate_sha256','oracle_sha256','evaluator_sha256')}


def run_v2(request_path=Path('deployment/quality-009-v2-request.json'), *, output=None,
           dispatch=dispatch_comparison, clock=time.time):
    from operations_quality_exam import v2_components, prepare_v2_operation
    if (os.environ.get('FG_QUALITY_EXAM_AUTHORIZED')!='1'
            or os.environ.get('FG_OCI_COMPARISON_AUTHORIZED')!='1'
            or os.environ.get('GITHUB_REPOSITORY')!='Ciobanu87/filip-guard'
            or os.environ.get('GITHUB_REF')!='refs/heads/filip-guard-development'):
        raise ValueError('Explicit development-only v2 execution authority required')
    request=json.loads(Path(request_path).read_text());parts=v2_components()
    validate_v2_request(parts,request,clock())  # Before any SSH or credential access.
    case=request['case_id'];turn=q.V2_TURNS[case];before=13 if turn==2 else 14
    result={'schema':'quality-009-v2-supplement-result-v1','case_id':case,'turn':turn,
        'scope_sha256':q.V2_CONFIG_SHA256,'source_bundle_sha256':parts['bundle_sha256'],
        'maximum_exam_attempts':4,'maximum_new_attempts':1,'previous_attempts_preserved':2,
        'automatic_retries':0,'automatic_fallback':False,'budget_lei':0,
        'inference_dispatch_started':False,'confirmed_new_attempts':0,
        'status':'keyless-v2-preparation','next_case_authorized':False}
    output=Path(output or f'reports/quality-009-v2-case{2 if turn==2 else 3}-result.json')
    if output.exists():raise ValueError('Local operation already recorded; no automatic replay')
    def save():
        output.parent.mkdir(parents=True,exist_ok=True)
        tmp=output.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');tmp.replace(output)
    proof={g:True for g in ('owner_inference_approved','four_total_attempts_approved',
        'single_case2_v2_attempt_approved','resume_after_stop_approved','custody_independently_reviewed',
        'v2_custody_confirmed','free_plan_confirmed','no_billing_enabled','oracle_inference_approved',
        'synthetic_only','tokenizer_verified','oracle_context_verified','reservation_accounting_approved',
        'evaluator_channel_verified')}
    # The policy constant is part of the production runtime, not a test oracle.
    # Load directly as the existing operator does, without corpus/hidden fixtures.
    import importlib.util
    spec=importlib.util.spec_from_file_location('v2_operator_budget',Path(__file__).parent/'tests/ai_model_evaluation/budget.py')
    budget=importlib.util.module_from_spec(spec);spec.loader.exec_module(budget)
    proof.update(model=q.PRIMARY,approval_scope=q.V2_SCOPE,scope_sha256=q.V2_CONFIG_SHA256,
        manifest_sha256=q.digest(parts['manifest']),
        source_bundle_sha256=parts['bundle_sha256'],maximum_exam_calls=4,automatic_retries=0,
        automatic_fallback=False,accounting_policy_sha256=budget.RESERVATION_POLICY_SHA256,
        expires_at=clock()+240,**{k:request[k] for k in ('requests_remaining','tokens_remaining_minute','tokens_remaining_day')})
    proof.update(remaining_quotas_confirmed=request['remaining_quotas_confirmed'])
    for field in ('quota_admission_policy','unknown_balance_owner_approved','configured_requests_per_minute',
                  'configured_requests_per_day','configured_tokens_per_minute','configured_tokens_per_day'):
        if field in request:proof[field]=request[field]
    def operation(action,expected_calls,**kwargs):
        command,payload=prepare_v2_operation(parts,action=action,expected_calls=expected_calls,approval=proof,**kwargs)
        return dispatch(command,payload)
    save()
    try:
        if turn==2:
            enrollment=operation('exam-v2-enroll',before)
            proof['baseline_sha256']=enrollment['baseline_sha256']
        state=operation('exam-v2-status',before)
        if (state.get('scope_sha256')!=q.V2_CONFIG_SHA256 or state.get('ledger',{}).get('reserved_calls')!=before):
            raise ValueError('Exact stopped authority or v2 supplement count required')
        first=json.loads(Path('reports/quality-009-live-case1-20261203.json').read_text())
        if (state.get('first_case_permission_evidence') or {}).get('receipt_sha256')!=first['receipt_sha256']:
            raise ValueError('Original first-case permission receipt mismatch')
        proof.update(baseline_sha256=state['baseline_sha256'],permission_receipt_sha256=first['receipt_sha256'])
        if case==q.IDS[2]:
            prior=json.loads(Path(request['prior_receipt_path']).read_text())
            forwarded=json.loads(Path(request['owner_verdict_path']).read_text())
            verdict=reviewed_v2_verdict(parts,prior,forwarded,trusted_channel=request.get('owner_private_relay_verified') is True)
            proof['trusted_evaluator_channel']=True
            registered=operation('exam-v2-verdict',before,verdict=verdict)
            if registered.get('ledger',{}).get('reserved_calls')!=before:raise ValueError('Verdict registration uncertain')
        validate_v2_request(parts,request,clock())
        result.update(status='single-v2-dispatch-started',inference_dispatch_started=True,confirmed_new_attempts=None)
        save()
        receipt=operation('execute',before,case=case)
        if (receipt.get('status')!='received-awaiting-client-ack' or receipt.get('model')!=q.PRIMARY
                or receipt.get('case_id')!=case or receipt.get('turn')!=turn):
            raise ValueError('Exact retained v2 response required')
        result.update(status='receipt-retained-awaiting-ack',confirmed_new_attempts=1,
            receipt=receipt,receipt_sha256=q.digest(receipt),total_exam_attempts=before-11+1)
        save()
        ack=operation('ack',before+1,case=case,verdict={'response_sha256':receipt['response_sha256']})
        if ack.get('status')!='comparison-response-acknowledged':raise ValueError('ACK uncertain; STOP')
        result.update(acknowledged=True,status='awaiting-independent-Dot-verdict'
            if (receipt.get('candidate') or {}).get('status')=='proposed_patch' else 'stopped-non-candidate')
        save();return result
    except Exception as error:
        result.update(status='stopped-v2-no-retry',automatic_recovery_or_retry=False)
        if type(error) is ComparisonDispatchHeld:
            result.update(failure_code=error.failure_code,failed_operation_dispatch_state=error.dispatch_state)
            if error.dispatch_state=='not_reserved' and result['confirmed_new_attempts'] is None:
                result['confirmed_new_attempts']=0
            elif error.dispatch_state=='reserved_failed' and result['confirmed_new_attempts'] is None:
                result.update(confirmed_new_attempts=1,total_exam_attempts=before-11+1)
        save();raise ValueError('V2 supplement stopped; no repeated inference') from None


if __name__=='__main__':
    try:
        import sys
        r=run_v2() if sys.argv[1:]==['--v2'] else run()
        print(json.dumps({k:r[k] for k in ('status','case_id','confirmed_new_attempts','prior_verdict_registered')}))
    except Exception:
        print('{"status":"quality-009-stopped","automatic_retry":false,"automatic_fallback":false}')
        raise SystemExit(1)
