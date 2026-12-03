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


if __name__=='__main__':
    try:
        r=run();print(json.dumps({k:r[k] for k in ('status','case_id','confirmed_new_attempts','prior_verdict_registered')}))
    except Exception:
        print('{"status":"quality-009-stopped","automatic_retry":false,"automatic_fallback":false}')
        raise SystemExit(1)
