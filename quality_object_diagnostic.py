"""Prepare one held case-2 diagnostic and verify existing private-journal receipts.

No reserve, provider, key, ACK, CLI, workflow or migration capability. A prospective
turn3 is NOT admitted by the frozen live broker. Reading an exact future receipt
cannot authorize a new call or unlock case3. Caller-tagged offline output is never
accepted as an authority receipt.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from advisor_provider import strict_json
from advisor_groq_object_profile import OBJECT,prepare_profile,canonical
from code_investigator import InvestigationHeld,validate_response

CASE='q009-exhibit-cues-v1'
MODEL='openai/gpt-oss-120b'
TURN=3
ROOT=Path(__file__).resolve().parent


def digest(value):return sha256(canonical(value).encode()).hexdigest()


def prepare_diagnostic(request):
    if request.target_id!=CASE:raise InvestigationHeld('Only the remaining case2 diagnostic may be prepared')
    packet=prepare_profile(request,MODEL,profile=OBJECT,offline_object_enabled=True)
    contract={'schema':'quality-009-object-single-diagnostic-v1','case_id':CASE,'turn':TURN,'model':MODEL,
        'manifest_sha256':digest(strict_json((ROOT/'tests/ai_model_evaluation/manifest.json').read_text())),
        'profile':OBJECT,'profile_sha256':packet.profile_sha256,'body_sha256':packet.body_sha256,
        'request_sha256':packet.request_sha256,'historical_exam_attempts':3,'maximum_exam_attempts':4,
        'authority_calls_before':14,'authority_calls_after':15,'maximum_new_calls':1,
        'automatic_retries':0,'automatic_fallback':False,'budget_lei':0,'reserved_tokens':7096,
        'source_sha256':{name:sha256((ROOT/name).read_bytes()).hexdigest() for name in
            ('quality_object_diagnostic.py','advisor_groq_object_profile.py','code_investigator.py',
             'quality_object_v3_runtime.py','quality_object_v3_transport.py',
             'operations_quality_object_v3.py','.github/workflows/quality-009-v3.yml')}}
    return {'contract':contract,'scope_sha256':digest(contract),'owner_inference_approved':False,
        'live_enabled':False,'ready_for_live_execution':False,'expected_authority_before_sha256':None,
        'blockers':['Owner explicitly stopped inference; no fresh approval.',
            'Independent final Dot review and exact final CI8/8 required.',
            'Actual unchanged14-row authority baseline must be pinned; no replacement ledger.',
            'Frozen v1/v2 broker rejects prospective turn3; only separately reviewed v3 route may admit it.'],
        'next_case_authorized':False}


def authority_baseline_sha256(db):
    """Commit all existing ledger tables, excluding only the new exact slot."""
    snapshot={}
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        if name.startswith('sqlite_'):continue
        if not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,80}',name):raise ValueError()
        rows=db.execute('SELECT * FROM "'+name+'"').fetchall()
        if name in ('calls','response_store','failure_diagnostics'):
            rows=[r for r in rows if r[:3]!=(MODEL,CASE,TURN)]
        snapshot[name]=sorted(rows,key=canonical)
    if not {'binding','calls','response_store','failure_diagnostics'}<=set(snapshot):raise ValueError()
    return digest(snapshot)


def verify_stored_receipt(journal,request,claimed,*,expected_authority_before_sha256):
    """Read only. Trust private persisted authority state, never caller assertions.

    expected baseline is an independently retained authority observation, not an
    echo from claimed. This checks durable provenance to the exact charged slot;
    it does not certify TLS retrospectively or approve a live experiment.
    """
    plan=prepare_diagnostic(request)
    return verify_bound_receipt(journal,request,claimed,contract=plan['contract'],scope_sha256=plan['scope_sha256'],
        expected_authority_before_sha256=expected_authority_before_sha256)


def verify_bound_receipt(journal,request,claimed,*,contract,scope_sha256,expected_authority_before_sha256):
    """Authority-side verifier; contract/scope are externally pinned launcher inputs."""
    if type(expected_authority_before_sha256) is not str or not re.fullmatch('[a-f0-9]{64}',expected_authority_before_sha256):
        raise InvestigationHeld('Independently pinned original authority baseline required')
    if digest(contract)!=scope_sha256:raise InvestigationHeld('Pinned diagnostic scope required')
    journal=Path(journal)
    try:
        info=journal.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077 or info.st_nlink!=1):raise ValueError()
        db=sqlite3.connect(journal.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            db.execute('PRAGMA query_only=ON')
            # Keep baseline, slot and retained response in ONE read snapshot.
            db.execute('BEGIN')
            if db.execute('SELECT manifest FROM binding').fetchall()!=[(contract['manifest_sha256'],)]:raise ValueError()
            baseline=authority_baseline_sha256(db)
            rows=db.execute('SELECT model,case_id,turn,digest,started,state,input_tokens,output_tokens,response_digest FROM calls ORDER BY model,case_id,turn').fetchall()
            slot=[r for r in rows if r[:3]==(MODEL,CASE,TURN)]
            before=[r for r in rows if r[:3]!=(MODEL,CASE,TURN)]
            if len(rows)!=15 or len(slot)!=1 or len(before)!=14 or baseline!=expected_authority_before_sha256:raise ValueError()
            row=slot[0]
            if row[3]!=contract['body_sha256'] or row[5] not in ('received','complete'):raise ValueError()
            stored=db.execute('SELECT body,body_digest FROM response_store WHERE model=? AND case_id=? AND turn=?',(MODEL,CASE,TURN)).fetchone()
        finally:db.close()
        if not stored or type(stored[0]) is not str or len(stored[0].encode())>65536:raise ValueError()
        body,body_digest=stored
        if sha256(body.encode()).hexdigest()!=body_digest:raise ValueError()
        report=strict_json(body)
        if type(claimed) is not dict or canonical(claimed)!=canonical(report):raise ValueError()
        required={'status','model','case_id','turn','origin','candidate','usage','response_sha256','writes_authorized'}
        if (type(report) is not dict or set(report)!=required or report['status']!='received-awaiting-client-ack'
                or (report['model'],report['case_id'],report['turn'])!=(MODEL,CASE,TURN)
                or type(report['turn']) is not int or report['writes_authorized'] is not False):raise ValueError()
        origin=report['origin']
        pins={'scope_sha256':scope_sha256,'profile':OBJECT,'profile_sha256':contract['profile_sha256'],
            'body_sha256':contract['body_sha256'],'request_sha256':contract['request_sha256'],
            'authority_before_sha256':expected_authority_before_sha256,'model':MODEL,'case_id':CASE,'turn':TURN}
        if (type(origin) is not dict or set(origin)!=set(pins)|{'raw_response_sha256','exchange_nonce'}
                or any(origin.get(k)!=v for k,v in pins.items()) or type(origin.get('turn')) is not int):raise ValueError()
        for field in ('raw_response_sha256','exchange_nonce'):
            if type(origin[field]) is not str or not re.fullmatch('[a-f0-9]{64}',origin[field]):raise ValueError()
        usage=report['usage']
        if (type(usage) is not dict or set(usage)!={'prompt_tokens','completion_tokens','total_tokens'}
                or any(type(v) is not int for v in usage.values())
                or not 0<usage['prompt_tokens']<=3000 or not 0<usage['completion_tokens']<=4096
                or usage['total_tokens']!=usage['prompt_tokens']+usage['completion_tokens']
                or row[6:8]!=(usage['prompt_tokens'],usage['completion_tokens'])):raise ValueError()
        # Store only validated response fields; existing validator adds read-only provenance.
        checked=validate_response(request,report['candidate'],request_sha256=contract['request_sha256'])
        bound=digest({'origin':origin,'candidate':report['candidate'],'usage':usage})
        if report['response_sha256']!=bound or row[8]!=bound:raise ValueError()
    except Exception:
        raise InvestigationHeld('Private authority receipt binding rejected; no retry or promotion') from None
    return {'authority_binding_verified':True,'receipt_sha256':body_digest,'response_sha256':bound,
        'profile':OBJECT,'case_id':CASE,'turn':TURN,'candidate':checked,'exam_attempts_consumed':4,
        'receipt_source':'existing-private-authority-journal','writes_authorized':False,
        'inference_authorized':False,'next_case_authorized':False,'tls_independently_reverified':False}
