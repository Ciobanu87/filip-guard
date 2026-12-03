"""One owner-approved real exam attempt through the existing Oracle authority.

No loop, retry, fallback, model probe, new journal or evaluator impersonation.
Only the existing installed key can be read by the admitted remote broker.
"""
import json
import os
from pathlib import Path
import time

import quality_exam_admission as q
from operations_quality_exam import components, prepare_operation, operator_proof
from operations_oracle_groq_presence import dispatch_comparison
from operations_oracle_ssh_probe import ComparisonDispatchHeld

BUNDLE = 'db982fd361e3537893a91b28b4169b3f4558fcbf08007723977a4b628e0c419a'
COMMAND = 'eee9d72f8c9d7c3eb59c354ba95a69898f55d5892efb13aad47aede9df3d8b58'
OUTPUT = Path('reports/quality-009-live-case1-20261203.json')


def run(output=OUTPUT, *, dispatch=dispatch_comparison, clock=time.time):
    if (os.environ.get('FG_QUALITY_EXAM_AUTHORIZED') != '1'
            or os.environ.get('FG_OCI_COMPARISON_AUTHORIZED') != '1'
            or os.environ.get('GITHUB_REPOSITORY') != 'Ciobanu87/filip-guard'
            or os.environ.get('GITHUB_REF') != 'refs/heads/filip-guard-development'):
        raise ValueError('Distinct live exam authorization required')
    from hashlib import sha256
    parts = components()
    if parts['bundle_sha256'] != BUNDLE:
        raise ValueError('Previously CI-validated source required')
    command, _ = prepare_operation(parts, action='exam-enroll', expected_calls=11)
    if sha256(command.encode()).hexdigest() != COMMAND:
        raise ValueError('Reviewed launcher required')
    result = {'schema':'quality-009-real-case1-v1', 'case_id':q.IDS[0],
        'model':q.PRIMARY,'scope_sha256':q.CONFIG_SHA256,'source_bundle_sha256':BUNDLE,
        'maximum_new_attempts':1,'maximum_exam_attempts':3,'automatic_retries':0,
        'automatic_fallback':False,'budget_lei':0,'key_exported':False,
        'evaluator_verdict':None,'next_case_authorized':False,
        'inference_dispatch_started':False,'confirmed_new_attempts':0,
        'status':'keyless-preparation'}
    def save():
        output.parent.mkdir(parents=True, exist_ok=True)
        # A local duplicate is for delivery only; Oracle remains the authority.
        temporary=output.with_suffix('.tmp')
        temporary.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
        temporary.replace(output)
    save()
    def operation(action, expected_calls, **kwargs):
        command, payload=prepare_operation(parts,action=action,expected_calls=expected_calls,**kwargs)
        return dispatch(command,payload)
    try:
        bound=operation('exam-enroll',11)
        state=operation('exam-status',11)
        anchor=bound.get('historical_calls_sha256')
        if (bound.get('scope_sha256')!=q.CONFIG_SHA256 or state.get('scope_sha256')!=q.CONFIG_SHA256
                or not isinstance(anchor,str) or len(anchor)!=64
                or state.get('historical_calls_sha256')!=anchor
                or state.get('ledger',{}).get('reserved_calls')!=11):
            raise ValueError('Original eleven-attempt authority binding required')
        proof=operator_proof(parts,anchor,clock())
        result.update(status='single-dispatch-started',inference_dispatch_started=True,
            confirmed_new_attempts=None,historical_calls_sha256=anchor)
        save()  # Mark uncertainty before the only inference-capable SSH operation.
        receipt=operation('execute',11,approval=proof,case=q.IDS[0])
        if (receipt.get('status')!='received-awaiting-client-ack' or receipt.get('model')!=q.PRIMARY
                or receipt.get('case_id')!=q.IDS[0] or receipt.get('turn')!=1):
            raise ValueError('Exact durable first-case receipt required')
        result.update(status='receipt-retained-awaiting-ack',confirmed_new_attempts=1,
            receipt=receipt,receipt_sha256=q.digest(receipt))
        save()  # Preserve exact returned receipt even if the following ACK fails.
        ack=operation('ack',12,case=q.IDS[0],verdict={'response_sha256':receipt['response_sha256']})
        if ack.get('status')!='comparison-response-acknowledged':
            raise ValueError('Receipt ACK uncertain; stop')
        candidate=receipt.get('candidate') or {}
        result['status']='awaiting-independent-Dot-verdict' if candidate.get('status')=='proposed_patch' else 'stopped-non-candidate'
        result['acknowledged']=True
        save()
        return result
    except Exception as error:
        result['status']='stopped-keyless-preparation' if not result['inference_dispatch_started'] else 'stopped-at-first-error'
        # No raw stderr, secret, exception or provider error body is exported.
        result['automatic_recovery_or_retry']=False
        if type(error) is ComparisonDispatchHeld:
            result.update(failure_code=error.failure_code,failed_operation_dispatch_state=error.dispatch_state)
            if error.dispatch_state=='not_reserved' and result['confirmed_new_attempts'] is None:
                result.update(status='stopped-before-reservation',confirmed_new_attempts=0)
        save()
        raise ValueError('Exam stopped; inspect durable evidence without re-inference') from None


if __name__ == '__main__':
    try:
        result=run()
        print(json.dumps({k:result[k] for k in ('status','case_id','confirmed_new_attempts','next_case_authorized')}))
    except Exception:
        print('{"status":"quality-009-stopped","automatic_retry":false,"automatic_fallback":false}')
        raise SystemExit(1)
