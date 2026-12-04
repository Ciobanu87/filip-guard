"""One separately admitted Object diagnostic in the ORIGINAL journal, no factory.

Only a pinned private launcher supplies proof/contract, credential callback and
fixed TLS transport. Original fourteen rows are verified by the unchanged legacy
runtime before the single additive slot. No new ledger, migration or verdict.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import time
from advisor_provider import strict_json
from advisor_diagnostics import AdvisorFailure
from advisor_groq_object_profile import prepare_profile,review_offline_response,OBJECT,canonical
from code_investigator import InvestigationRequest,SourceFile,Evidence
from quality_object_diagnostic import CASE,MODEL,TURN,digest,authority_baseline_sha256,verify_bound_receipt


def validate_proof(proof,contract,scope,bundle_sha,now,action):
    """Pure native + nonroot gate. It runs before descriptor/SSH and repeats before reserve."""
    import math,re
    if type(proof) is dict and proof.get('authorization_kind')=='v3-receipt-only':
        fields={'authorization_kind','owner_receipt_access_approved','scope_sha256','code_bundle_sha256',
                'case_id','turn','model','body_sha256','authority_before_sha256','maximum_new_calls',
                'automatic_retries','automatic_fallback','budget_lei','response_sha256'}
        metadata={'parent_commit','ci_run_id','ci_source_commit','source_sha256','dot_review_path','dot_review_sha256','operator_delivery'}
        if (not fields<=set(proof) or set(proof)-fields-metadata or action not in ('recover','ack')
                or proof['owner_receipt_access_approved'] is not True
                or proof['scope_sha256']!=scope or proof['code_bundle_sha256']!=bundle_sha
                or (proof['case_id'],proof['model'],proof['turn'])!=(contract['case_id'],contract['model'],contract['turn'])
                or type(proof['turn']) is not int or proof['body_sha256']!=contract['body_sha256']
                or any(type(proof[k]) is not int or proof[k]!=0 for k in ('maximum_new_calls','automatic_retries','budget_lei'))
                or proof['automatic_fallback'] is not False
                or type(proof['authority_before_sha256']) is not str
                or not re.fullmatch('[a-f0-9]{64}',proof['authority_before_sha256'])):
            raise ValueError('Exact authenticated receipt-only capability required')
        response=proof['response_sha256']
        if (action=='ack' or response is not None) and (type(response) is not str or not re.fullmatch('[a-f0-9]{64}',response)):
            raise ValueError('Exact receipt digest required')
        if action=='ack':
            d=proof.get('operator_delivery')
            fields={'schema','channel','operator','receipt_sha256','received_bytes_sha256','response_sha256','confirmation_sha256'}
            if (type(d) is not dict or set(d)!=fields or d['schema']!='v3-owner-private-delivery-v1'
                    or d['channel']!='original-authenticated-owner-relay' or d['operator']!='Ciobanu87'
                    or any(type(d[k]) is not str or not re.fullmatch('[a-f0-9]{64}',d[k]) for k in
                        ('receipt_sha256','received_bytes_sha256','response_sha256','confirmation_sha256'))
                    or d['receipt_sha256']!=d['received_bytes_sha256'] or d['response_sha256']!=response):
                raise ValueError('Authenticated exact private operator delivery confirmation required before ACK')
        return
    if action=='ack':raise ValueError('Inference authorization cannot ACK operator delivery')
    gates=('live_enabled','ready_for_live_execution','owner_inference_approved','single_v3_diagnostic_approved','resume_after_stop_approved',
        'free_plan_confirmed','no_billing_enabled','custody_independently_reviewed','evaluator_channel_verified',
        'dot_v3_route_reviewed','exact_ci_8_success','synthetic_only','reservation_accounting_approved')
    if (action not in ('status','execute','recover','ack') or type(proof) is not dict
            or any(proof.get(g) is not True for g in gates)
            or proof.get('owner_approval_kind')!='new-explicit-v3-approval-after-stop'
            or type(proof.get('owner_approval_provenance')) is not str or not 1<=len(proof['owner_approval_provenance'])<=500
            or proof.get('launch_authorization_consumed') is not False
            or proof.get('scope_sha256')!=scope or proof.get('code_bundle_sha256')!=bundle_sha
            or (contract.get('case_id'),contract.get('turn'),contract.get('model'),contract.get('profile'))
                !=('q009-exhibit-cues-v1',3,'openai/gpt-oss-120b','documented-object-v3')
            or type(proof.get('maximum_exam_attempts')) is not int or proof['maximum_exam_attempts']!=4
            or type(proof.get('maximum_new_calls')) is not int or proof['maximum_new_calls']!=1
            or type(proof.get('automatic_retries')) is not int or proof['automatic_retries']!=0
            or proof.get('automatic_fallback') is not False or type(proof.get('budget_lei')) is not int or proof['budget_lei']!=0):
        raise ValueError('Explicit separately reviewed one-shot v3 approval required')
    if (type(proof.get('ci_source_commit')) is not str or not re.fullmatch('[a-f0-9]{40}',proof['ci_source_commit'])
            or type(proof.get('dot_review_sha256')) is not str or not re.fullmatch('[a-f0-9]{64}',proof['dot_review_sha256'])):
        raise ValueError('Pinned CI source and independent review artifact required')
    for key in ('account_evidence_at','expires_at'):
        if type(proof.get(key)) not in (int,float) or not math.isfinite(proof[key]):raise ValueError('Fresh evidence required')
    if type(now) not in (int,float) or not math.isfinite(now) or not 0<=now-proof['account_evidence_at']<=300 or not now<=proof['expires_at']<=now+300:
        raise ValueError('Fresh evidence required')
    if proof.get('quota_admission_policy')=='owner-approved-unknown-balance-v1':
        if (proof.get('unknown_balance_owner_approved') is not True or proof.get('remaining_quotas_confirmed') is not False
                or any(proof.get(k) is not None for k in ('requests_remaining','tokens_remaining_minute','tokens_remaining_day'))):raise ValueError('Explicit unknown-balance consent required')
        for k,minimum in (('configured_requests_per_minute',1),('configured_requests_per_day',1),
                ('configured_tokens_per_minute',7096),('configured_tokens_per_day',7096)):
            if type(proof.get(k)) is not int or proof[k]<minimum:raise ValueError('Configured quota insufficient')
    elif proof.get('quota_admission_policy')=='verified':
        if proof.get('remaining_quotas_confirmed') is not True:raise ValueError('Verified quota required')
        for k,minimum in (('requests_remaining',1),('tokens_remaining_minute',7096),('tokens_remaining_day',7096)):
            if type(proof.get(k)) is not int or proof[k]<minimum:raise ValueError('Verified quota insufficient')
    else:raise ValueError('Reviewed quota policy required')
    if action!='status':
        if proof.get('permission_admission_policy')!='original-accepted-case1-receipt' or type(proof.get('first_case_permission_receipt_sha256')) is not str or not re.fullmatch('[a-f0-9]{64}',proof['first_case_permission_receipt_sha256']):
            raise ValueError('Retained original case1 permission evidence required')
    if action!='status' and (type(proof.get('authority_before_sha256')) is not str
            or not re.fullmatch('[a-f0-9]{64}',proof['authority_before_sha256'])):raise ValueError('Exact original authority baseline required')


def packet_for(context):
    r=context['request'];c=context['contract']
    request=InvestigationRequest(r['target_id'],tuple(SourceFile(s['path'],s['content']) for s in r['sources']),
        tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in r['observations']),r['available_probes'])
    packet=prepare_profile(request,MODEL,profile=OBJECT,offline_object_enabled=True)
    if (request.target_id!=CASE or digest(c)!=context['scope_sha256']
            or any(getattr(packet,k)!=c[k] for k in ('profile','model','body_sha256','request_sha256','profile_sha256'))):raise ValueError('Exact diagnostic packet required')
    return request,packet


@contextmanager
def connection(path,*,write=False):
    path=Path(path);parent=path.parent.lstat();info=path.lstat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=os.getuid() or parent.st_mode & 0o077
            or not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077 or info.st_nlink!=1):
        raise ValueError('Original private authority required')
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=rw' if write else path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        if write:db.execute('PRAGMA synchronous=FULL')
        else:db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield db
        db.commit()
    except BaseException:db.rollback();raise
    finally:db.close()


def history(runtime,journal,db,context):
    """Legacy validation is used ONLY while original fourteen rows are present."""
    c=context['contract']
    ledger=runtime.ComparisonLedger(journal,manifest_sha256=c['manifest_sha256'])
    rows=ledger._validate(db)
    exams=[r for r in rows if r[1].startswith('q009-')]
    if (len(rows)!=14 or {(r[1],r[2],r[5]) for r in exams}!=
            {('q009-editorial-queue-v1',1,'complete'),(CASE,1,'failed'),(CASE,2,'failed')}
            or any(r[0]!=MODEL for r in exams)):raise ValueError('Exact three consumed attempts required')
    import quality_exam_admission as q
    q.read_v2_scope(db)  # Original thirteen-row seals/receipt/verdict remain intact.
    return rows,authority_baseline_sha256(db)


def observed_usage(raw):
    try:
        if type(raw) is not bytes or len(raw)>65536:return None
        result=strict_json(raw.decode('utf-8'));usage=result.get('usage')
        if (result.get('model')!=MODEL or type(usage) is not dict
                or any(type(usage.get(k)) is not int for k in ('prompt_tokens','completion_tokens','total_tokens'))
                or not 0<usage['prompt_tokens']<=131072 or not 0<usage['completion_tokens']<=131072
                or usage['total_tokens']!=usage['prompt_tokens']+usage['completion_tokens']):return None
        return {k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens')}
    except Exception:return None


def process(runtime,context,action,proof,*,journal,key_provider,exchange,clock=time.time):
    c=context['contract'];scope=context['scope_sha256'];bundle=context['code_bundle_sha256']
    validate_proof(proof,c,scope,bundle,clock(),action)
    request,packet=packet_for(context)
    if action=='status':
        with connection(journal) as db:
            rows,anchor=history(runtime,journal,db,context)
            first=db.execute('SELECT body FROM response_store WHERE model=? AND case_id=? AND turn=1',(MODEL,'q009-editorial-queue-v1')).fetchone()
            permission=digest(strict_json(first[0]))
        return {'status':'v3-original-authority-observed','authority_before_sha256':anchor,
            'authority_calls':14,'first_case_permission_receipt_sha256':permission,'exam_attempts_consumed':3,'inference_calls_this_operation':0,'next_case_authorized':False}
    if action in ('recover','ack'):
        with connection(journal) as db:
            stored=db.execute('SELECT body FROM response_store WHERE model=? AND case_id=? AND turn=?',(MODEL,CASE,TURN)).fetchone()
        if stored is None:raise ValueError('No durable response; do not re-infer')
        report=strict_json(stored[0])
        verify_bound_receipt(journal,request,report,contract=c,scope_sha256=scope,
            expected_authority_before_sha256=proof['authority_before_sha256'])
        if proof.get('response_sha256') is not None and proof['response_sha256']!=report['response_sha256']:
            raise ValueError('Stored receipt differs from expected response')
        if action=='ack':
            if (proof.get('response_sha256')!=report['response_sha256']
                    or proof['operator_delivery']['receipt_sha256']!=sha256(canonical(report).encode()).hexdigest()):
                raise ValueError('Exact operator-received receipt ACK required')
            with connection(journal,write=True) as db:
                if authority_baseline_sha256(db)!=proof['authority_before_sha256']:raise ValueError('History changed')
                row=db.execute('SELECT state,response_digest FROM calls WHERE model=? AND case_id=? AND turn=?',(MODEL,CASE,TURN)).fetchone()
                if row not in (('received',report['response_sha256']),('complete',report['response_sha256'])):raise ValueError('Exact receipt ACK required')
                db.execute("UPDATE calls SET state='complete' WHERE model=? AND case_id=? AND turn=?",(MODEL,CASE,TURN))
            return {'status':'v3-response-acknowledged','exam_attempts_consumed':4,'inference_calls_this_operation':0,'next_case_authorized':False}
        return retained(report)
    # Commit the fourth and final exam reservation before key read/transport.
    with connection(journal,write=True) as db:
        rows,anchor=history(runtime,journal,db,context)
        if anchor!=proof['authority_before_sha256']:raise ValueError('Original authority changed')
        first=db.execute('SELECT body FROM response_store WHERE model=? AND case_id=? AND turn=1',(MODEL,'q009-editorial-queue-v1')).fetchone()
        if first is None or digest(strict_json(first[0]))!=proof['first_case_permission_receipt_sha256']:raise ValueError('Original case1 permission differs')
        now=clock();validate_proof(proof,c,scope,bundle,now,action)
        if now-max(r[4] for r in rows)<61:raise ValueError('Global pacing hold')
        charge=sum(runtime.ComparisonLedger._token_charge(r) for r in rows if r[4]>now-86460)
        if charge+7096>160000:raise ValueError('Conservative daily reservation exhausted')
        if any(r[0]==MODEL and r[3]==packet.body_sha256 for r in rows):raise ValueError('Exact request already consumed')
        db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?)',(MODEL,CASE,TURN,packet.body_sha256,now,'reserved',None,None,None))
    key=None;observed=None
    try:
        validate_proof(proof,c,scope,bundle,clock(),action)
        nonce=secrets.token_hex(32)  # Created by authority, never model/caller input.
        from advisor_credentials import valid_groq_key
        key=valid_groq_key(key_provider())
        raw=exchange(packet.body,key,60);key=None
        observed=observed_usage(raw)
        if clock()-now>=60:raise ValueError('Diagnostic deadline consumed')
        checked=review_offline_response(request,packet,raw,offline_object_enabled=True)
        candidate={k:checked['candidate'][k] for k in ('status','hypotheses','requested_probes','patches')}
        origin={k:c[k] for k in ('profile','profile_sha256','body_sha256','request_sha256','model','case_id','turn')}
        origin.update(scope_sha256=scope,authority_before_sha256=anchor,
            raw_response_sha256=sha256(raw).hexdigest(),exchange_nonce=nonce)
        report={'status':'received-awaiting-client-ack','model':MODEL,'case_id':CASE,'turn':TURN,
            'origin':origin,'candidate':candidate,'usage':checked['usage'],'writes_authorized':False}
        report['response_sha256']=digest({k:report[k] for k in ('origin','candidate','usage')})
        body=canonical(report)
        with connection(journal,write=True) as db:
            if authority_baseline_sha256(db)!=anchor:raise ValueError('Original authority changed')
            row=db.execute('SELECT digest,state FROM calls WHERE model=? AND case_id=? AND turn=?',(MODEL,CASE,TURN)).fetchone()
            if row!=(packet.body_sha256,'reserved'):raise ValueError('One retained reservation required')
            db.execute('INSERT INTO response_store VALUES(?,?,?,?,?)',(MODEL,CASE,TURN,body,sha256(body.encode()).hexdigest()))
            db.execute("UPDATE calls SET state='received',input_tokens=?,output_tokens=?,response_digest=? WHERE model=? AND case_id=? AND turn=?",
                (checked['usage']['prompt_tokens'],checked['usage']['completion_tokens'],report['response_sha256'],MODEL,CASE,TURN))
        verify_bound_receipt(journal,request,report,contract=c,scope_sha256=scope,expected_authority_before_sha256=anchor)
        return retained(report)
    except Exception as error:
        safe=runtime.sanitized_failure_diagnostic(error.diagnostic if type(error) is AdvisorFailure else {'stage':'provider','code':'response_rejected'})
        persisted=False
        try:
            with connection(journal,write=True) as db:
                if authority_baseline_sha256(db)!=anchor:raise ValueError('Original authority changed')
                row=db.execute('SELECT state FROM calls WHERE model=? AND case_id=? AND turn=?',(MODEL,CASE,TURN)).fetchone()
                if row!=('reserved',):raise ValueError('Receipt may already be durable; hold without rewriting')
                body=canonical(safe)
                db.execute('INSERT INTO failure_diagnostics VALUES(?,?,?,?,?,?)',(MODEL,CASE,TURN,packet.body_sha256,body,sha256(body.encode()).hexdigest()))
                db.execute("UPDATE calls SET state='failed',input_tokens=?,output_tokens=? WHERE model=? AND case_id=? AND turn=?",
                    (observed['prompt_tokens'] if observed else None,observed['completion_tokens'] if observed else None,MODEL,CASE,TURN))
                persisted=True
        except Exception:pass
        return {'status':'v3-stopped-after-reservation','confirmed_new_attempts':1,'exam_attempts_consumed':4,
            'diagnostic_persisted':persisted,'observed_usage':observed,'reserved_tokens':7096,'automatic_retry':False,'automatic_fallback':False,'next_case_authorized':False}
    finally:key=None


def retained(report):
    return {'status':'v3-receipt-retained','receipt':report,'receipt_sha256':sha256(canonical(report).encode()).hexdigest(),
        'confirmed_new_attempts':1,'exam_attempts_consumed':4,'next_case_authorized':False,'writes_authorized':False}
