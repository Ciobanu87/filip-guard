"""Owner-approved corpus admission with unknown external daily balance.

Only trusted operator protocol calls reach this module. It never executes
candidate code, reads credentials, performs network I/O or resets history.
"""
import hashlib
import json
import math

SCOPE='gpt-oss-controlled-batches-182-unknown-daily-balance'
POLICY='owner-20261130-controlled-pairs-160000-61-182-89-v1'
POLICY_SHA256=hashlib.sha256(POLICY.encode()).hexdigest()
TOKEN_CAP=160000
CATEGORIES=('commerce-booking','web-code','database','wordpress-custom','configuration-security')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def order():return [group+'-'+str(i) for i in range(1,7) for group in CATEGORIES]


def models_for(ledger,case):
    models=['openai/gpt-oss-120b','openai/gpt-oss-20b']
    if order().index(case)%2:models.reverse()
    return models


def _authorized(db,ledger,rows):
    if not ledger._final_policy(db,rows) or len(ledger._terminal_failure_rows(db,rows))!=(3 if has_v2(db) else 2):
        raise ValueError('Both historical failures must remain reconciled')
    expected=(POLICY,POLICY_SHA256,ledger.manifest,182,89,160000,61)
    if db.execute('SELECT * FROM controlled_contest_authorization').fetchall()!=[expected]:
        raise ValueError('Exact controlled batch authorization required')
    qualified=db.execute("SELECT model,case_id FROM calls WHERE state='complete' AND case_id IN (?,?)",
        ('calibration-final-qualification','calibration')).fetchall()
    if ('openai/gpt-oss-120b','calibration-final-qualification') not in qualified or ('openai/gpt-oss-20b','calibration') not in qualified:
        raise ValueError('Both retained successful qualifications required')


def authorize(ledger,*,owner_approved=False):
    if owner_approved is not True:raise ValueError('Explicit unknown-balance batch approval required')
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE');rows=ledger._validate(db)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='controlled_contest_authorization'").fetchone():
            _authorized(db,ledger,rows);return
        if len(rows)!=4 or not ledger._final_policy(db,rows):raise ValueError('Start from the four preserved qualification attempts')
        if any(r[5]!='complete' and r not in ledger._terminal_failure_rows(db,rows) for r in rows):
            raise ValueError('Unresolved qualification history')
        db.execute('CREATE TABLE controlled_contest_authorization '
            '(policy TEXT PRIMARY KEY,policy_sha256 TEXT,manifest TEXT,total_calls INTEGER,model_calls INTEGER,token_cap INTEGER,gap INTEGER)')
        db.execute('INSERT INTO controlled_contest_authorization VALUES (?,?,?,?,?,?,?)',
            (POLICY,POLICY_SHA256,ledger.manifest,182,89,160000,61))
        db.execute('CREATE TABLE controlled_pairs '
            '(case_id TEXT PRIMARY KEY,nonce TEXT NOT NULL,state TEXT NOT NULL,started REAL NOT NULL,results TEXT NOT NULL)')
        _authorized(db,ledger,rows)


def eligibility(ledger,rows,now,needed):
    recent=[r for r in rows if r[4]>now-86400-60]
    charge=sum(ledger._token_charge(r) for r in recent)
    if charge+needed<=TOKEN_CAP:return True,now
    for cutoff in sorted({r[4]+86400+61 for r in recent}):
        retained=sum(ledger._token_charge(r) for r in rows if r[4]>cutoff-86400-60)
        if retained+needed<=TOKEN_CAP:return False,cutoff
    raise ValueError('Cannot establish internal eligibility')


def claim(ledger,nonce,*,now):
    import re
    if not re.fullmatch('[a-f0-9]{64}',nonce):raise ValueError('Fixed operator lease nonce required')
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE');rows=ledger._validate(db);_authorized(db,ledger,rows)
        terminal=ledger._terminal_failure_rows(db,rows)
        if any(r[5]!='complete' and r not in terminal for r in rows):raise ValueError('Any new uncertain or failed attempt holds the contest')
        pairs={r[0]:r for r in db.execute('SELECT case_id,nonce,state,started,results FROM controlled_pairs')}
        if any(r[2] in ('running','incident') for r in pairs.values() if not (has_v2(db) and r[0]=='commerce-booking-1')):raise ValueError('Active or incident pair cannot be replaced')
        remaining=[case for case in order() if case not in pairs]
        if not remaining:return {'status':'controlled-contest-complete','attempts_consumed':len(rows)}
        case=remaining[0];limit=ledger.case_call_limit(case)
        admitted,eligible=eligibility(ledger,rows,now,2*limit*7096)
        if not admitted:return {'status':'controlled-budget-wait','eligible_after':eligible,'attempts_consumed':len(rows),'external_daily_balance_verified':False}
        if len(rows)+2*limit>182:raise ValueError('Total attempt headroom insufficient')
        db.execute('INSERT INTO controlled_pairs VALUES (?,?,?,?,?)',(case,nonce,'running',now,'{}'))
        return {'status':'controlled-pair-admitted','case_id':case,'models':models_for(ledger,case),
            'maximum_calls_per_model':limit,'maximum_pair_tokens':2*limit*7096,
            'nonce':nonce,'attempts_consumed':len(rows),'external_daily_balance_verified':False}


def validate_admission(ledger,proof,model,case,now,remaining_calls):
    gates=('free_plan_confirmed','oracle_inference_approved','synthetic_only','tokenizer_verified','oracle_context_verified',
        'controlled_batches_approved','unknown_daily_balance_approved','reservation_accounting_approved')
    if (proof.get('approval_scope')!=SCOPE or proof.get('controlled_policy_sha256')!=POLICY_SHA256
            or proof.get('manifest_sha256')!=ledger.manifest or proof.get('model')!=model
            or any(proof.get(k) is not True for k in gates)
            or proof.get('remaining_quotas_confirmed') is not False
            or type(proof.get('expires_at')) not in (int,float) or not now<=proof['expires_at']<=now+300
            or case not in order() or case=='commerce-booking-1' and proof.get('comparison_protocol')=='schema-v2'):raise ValueError('Explicit bounded unknown-balance scope required')
    with ledger._connection() as db:
        rows=ledger._validate(db);_authorized(db,ledger,rows)
        if has_v2(db) and proof.get('comparison_protocol')!='schema-v2':raise ValueError('Versioned protocol proof required')
        pair=db.execute('SELECT nonce,state,results FROM controlled_pairs WHERE case_id=?',(case,)).fetchone()
        if pair is None or pair[:2]!=(proof.get('batch_nonce'),'running'):raise ValueError('Active exact pair lease required')
        results=json.loads(pair[2]);pending=[m for m in models_for(ledger,case) if m not in results]
        if not pending or pending[0]!=model:raise ValueError('Frozen model order required')
        turn=ledger.case_call_limit(case)-remaining_calls+1
        if not 1<=turn<=ledger.case_call_limit(case):raise ValueError('Case turn budget exhausted')
        terminal=ledger._terminal_failure_rows(db,rows)
        for row in rows:
            if row in terminal or row[5]=='complete':continue
            if row[:3]!=(model,case,turn) or row[5] not in ('reserved','received'):
                raise ValueError('New uncertain or failed history blocks admission')
        recent=[r for r in rows if r[4]>now-86400-60]
        if sum(ledger._token_charge(r) for r in recent)>TOKEN_CAP:raise ValueError('Internal rolling quota consumed')


def finish_model(ledger,case,nonce,model,result):
    if (type(result) is not dict or result.get('model')!=model or result.get('case_id')!=case
            or result.get('independent_checkpoint_confirmed') is not True
            or type(result.get('evidence_sha256')) is not str or len(result['evidence_sha256'])!=64):
        raise ValueError('Independent persisted evaluator evidence required')
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE');rows=ledger._validate(db);_authorized(db,ledger,rows)
        pair=db.execute('SELECT nonce,state,results FROM controlled_pairs WHERE case_id=?',(case,)).fetchone()
        if pair is None or pair[:2]!=(nonce,'running'):raise ValueError('Active batch lease required')
        results=json.loads(pair[2])
        if model in results:
            if results[model]!=result:raise ValueError('Completed outcome cannot change')
            return
        pending=[m for m in models_for(ledger,case) if m not in results]
        if not pending or pending[0]!=model:raise ValueError('Fixed paired order required')
        if any(r[5]!='complete' for r in rows if r[0]==model and r[1]==case):raise ValueError('Pending response must be acknowledged')
        count=sum(r[0]==model and r[1]==case for r in rows)
        if not 1<=count<=ledger.case_call_limit(case):raise ValueError('Model outcome must bind charged calls')
        results[model]=result
        state='complete' if len(results)==2 else 'running'
        db.execute('UPDATE controlled_pairs SET state=?,results=? WHERE case_id=?',(state,json.dumps(results,sort_keys=True),case))


def halt(ledger,nonce):
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE');ledger._validate(db)
        db.execute("UPDATE controlled_pairs SET state='incident' WHERE nonce=? AND state='running'",(nonce,))


def snapshot(ledger):
    with ledger._connection() as db:
        rows=ledger._validate(db);_authorized(db,ledger,rows)
        result={'manifest':ledger.manifest,'calls':db.execute('SELECT * FROM calls ORDER BY started,model').fetchall(),
            'audit':db.execute('SELECT * FROM failure_reconciliation_audit').fetchall(),
            'authorization':db.execute('SELECT * FROM requalification_authorization').fetchall(),
            'final_authorization':db.execute('SELECT * FROM final_qualification_authorization').fetchall(),
            'second_diagnostic':list(ledger._second_failure(db,rows)[1]),
            'controlled_authorization':db.execute('SELECT * FROM controlled_contest_authorization').fetchall(),
            'pairs':db.execute('SELECT * FROM controlled_pairs').fetchall()}
        if has_v2(db):
            result['schema_v2_authorization']=db.execute('SELECT * FROM controlled_schema_v2').fetchall()
            result['schema_v2_diagnostic']=db.execute('SELECT * FROM failure_diagnostics WHERE model=? AND case_id=? AND turn=1',('openai/gpt-oss-20b','commerce-booking-1')).fetchall()
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='controller_intent_resolution'").fetchone():
            result['intent_resolution_audit']=db.execute('SELECT * FROM controller_intent_resolution').fetchall()
    result['qualification_responses']=[ledger.recover_response('openai/gpt-oss-120b','calibration-final-qualification',1),
        ledger.recover_response('openai/gpt-oss-20b','calibration',1)]
    return result


def import_snapshot(ledger,data):
    """New disposable CI mirror, never replaces either persistent owner journal."""
    if data.get('manifest')!=ledger.manifest:raise ValueError('Exact authority history required')
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if ledger._validate(db):raise ValueError('Never overwrite controller history')
        db.executemany('INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?)',data['calls'])
        schemas=[('failure_reconciliation_audit','history_sha256 TEXT PRIMARY KEY,evidence TEXT','audit',2),
            ('requalification_authorization','policy TEXT PRIMARY KEY,failure_sha256 TEXT,manifest TEXT,evaluation_calls INTEGER,two_turn_case TEXT','authorization',5),
            ('final_qualification_authorization','policy TEXT PRIMARY KEY,failures_sha256 TEXT,diagnostic_sha256 TEXT,manifest TEXT,evaluation_calls INTEGER,two_turn_case TEXT','final_authorization',6),
            ('controlled_contest_authorization','policy TEXT PRIMARY KEY,policy_sha256 TEXT,manifest TEXT,total_calls INTEGER,model_calls INTEGER,token_cap INTEGER,gap INTEGER','controlled_authorization',7),
            ('controlled_pairs','case_id TEXT PRIMARY KEY,nonce TEXT,state TEXT,started REAL,results TEXT','pairs',5)]
        for name,definition,key,columns in schemas:
            db.execute('CREATE TABLE '+name+' ('+definition+')')
            db.executemany('INSERT INTO '+name+' VALUES ('+','.join('?' for _ in range(columns))+')',data[key])
        db.execute('INSERT INTO failure_diagnostics VALUES (?,?,?,?,?,?)',
            ('openai/gpt-oss-120b','calibration-requalification',1)+tuple(data['second_diagnostic']))
        if 'schema_v2_authorization' in data:
            db.execute('CREATE TABLE controlled_schema_v2 (policy TEXT PRIMARY KEY,failure TEXT,diagnostic TEXT,retained TEXT,pair_hash TEXT,initial TEXT)')
            db.executemany('INSERT INTO controlled_schema_v2 VALUES (?,?,?,?,?,?)',data['schema_v2_authorization'])
            db.executemany('INSERT INTO failure_diagnostics VALUES (?,?,?,?,?,?)',data['schema_v2_diagnostic'])
        if 'intent_resolution_audit' in data:
            db.execute('CREATE TABLE controller_intent_resolution (policy TEXT PRIMARY KEY,model TEXT,case_id TEXT,turn INTEGER,packet_sha256 TEXT,evidence_sha256 TEXT,history_sha256 TEXT,nonce_hash TEXT)')
            db.executemany('INSERT INTO controller_intent_resolution VALUES (?,?,?,?,?,?,?,?)',data['intent_resolution_audit'])
        _authorized(db,ledger,ledger._validate(db))
    for receipt in data['qualification_responses']:ledger.retain_response(receipt)

V2_POLICY='owner-20261201-schema-v2-29-pairs-six-history'
V2_SHA256=hashlib.sha256(V2_POLICY.encode()).hexdigest()

def has_v2(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='controlled_schema_v2'").fetchone())

def v2_terminal(db,ledger,rows):
    audit=db.execute('SELECT * FROM controlled_schema_v2').fetchall()
    if len(audit)!=1 or audit[0][0]!=V2_POLICY:raise ValueError('Exact schema-v2 audit required')
    policy,failure,diagnostic,retained,pair_hash,initial=audit[0]
    candidates=[r for r in rows if r[:3]==('openai/gpt-oss-20b','commerce-booking-1',1)]
    if len(candidates)!=1 or candidates[0][5:]!=('failed',None,None) or digest(candidates[0])!=failure:
        raise ValueError('Original failed 20B attempt cannot change')
    row=db.execute('SELECT request_digest,body,body_digest FROM failure_diagnostics WHERE model=? AND case_id=? AND turn=1',
        ('openai/gpt-oss-20b','commerce-booking-1')).fetchone()
    if not row or row[0]!=candidates[0][3] or hashlib.sha256(row[1].encode()).hexdigest()!=row[2] or row[2]!=diagnostic:
        raise ValueError('Original provider failure diagnostic cannot change')
    error=json.loads(row[1])
    expected={'code':'http_error','stage':'http','http_status':400,'provider_code':'json_validate_failed','provider_type':'invalid_request_error'}
    if any(error.get(k)!=v for k,v in expected.items()):raise ValueError('Only the recorded JSON generation rejection is reconciled')
    receipt=db.execute('SELECT state,response_digest FROM calls WHERE model=? AND case_id=? AND turn=1',
        ('openai/gpt-oss-120b','commerce-booking-1')).fetchone()
    pair=db.execute('SELECT * FROM controlled_pairs WHERE case_id=?',('commerce-booking-1',)).fetchone()
    if receipt!=('complete',retained) or pair is None or digest(pair)!=pair_hash:
        raise ValueError('Historical successful evaluation and incident lease must remain unchanged')
    history=[r for r in rows if r[1] in ('calibration','calibration-requalification','calibration-final-qualification','commerce-booking-1')]
    if len(history)!=6 or digest(sorted(history))!=initial:raise ValueError('All six original attempts must remain unchanged')
    return candidates[0]

def authorize_v2(ledger,*,owner_approved=False):
    if owner_approved is not True:raise ValueError('Owner schema-v2 and 29-pair approval required')
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE');rows=ledger._validate(db)
        if has_v2(db):v2_terminal(db,ledger,rows);return
        _authorized(db,ledger,rows)
        if len(rows)!=6:raise ValueError('Migration must preserve exactly six initial attempts')
        failed=[r for r in rows if r[:3]==('openai/gpt-oss-20b','commerce-booking-1',1)]
        if len(failed)!=1:raise ValueError('Exact retained failed case required')
        diag=db.execute('SELECT body_digest FROM failure_diagnostics WHERE model=? AND case_id=? AND turn=1',
            ('openai/gpt-oss-20b','commerce-booking-1')).fetchone()
        receipt=db.execute('SELECT response_digest FROM calls WHERE model=? AND case_id=? AND turn=1',
            ('openai/gpt-oss-120b','commerce-booking-1')).fetchone()
        pair=db.execute('SELECT * FROM controlled_pairs WHERE case_id=?',('commerce-booking-1',)).fetchone()
        if not diag or not receipt or not pair or pair[2]!='incident':raise ValueError('Preserved complete incident evidence required')
        outcomes=json.loads(pair[4])
        if set(outcomes)!={'openai/gpt-oss-120b'} or outcomes['openai/gpt-oss-120b'].get('outcome')!='repaired':
            raise ValueError('Original successful 120B evaluation must be retained')
        db.execute('CREATE TABLE controlled_schema_v2 (policy TEXT PRIMARY KEY,failure TEXT,diagnostic TEXT,retained TEXT,pair_hash TEXT,initial TEXT)')
        db.execute('INSERT INTO controlled_schema_v2 VALUES (?,?,?,?,?,?)',
            (V2_POLICY,digest(failed[0]),diag[0],receipt[0],digest(pair),digest(sorted(rows))))
        v2_terminal(db,ledger,rows)

INTENT_RECOVERY_POLICY='owner-20261201-confirmed-unsubmitted-eighth-intent'

def resume_unsubmitted(ledger,case,model,turn,nonce,packet_sha256,evidence_sha256,peer_evidence_sha256,*,owner_approved=False):
    """Adopt the existing lease only after checking the exact absent call slot.

    Never deletes a call, overwrites an incident or executes/retries inference.
    Atomic reservation's unique model/case/turn still arbitrates a late sender.
    """
    import re
    if (owner_approved is not True or (case,model,turn)!=('web-code-1','openai/gpt-oss-120b',1)
            or any(type(v) is not str or not re.fullmatch('[a-f0-9]{64}',v)
                for v in (nonce,packet_sha256,evidence_sha256,peer_evidence_sha256))):
        raise ValueError('Exact owner-approved eighth-intent reconciliation required')
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE');rows=ledger._validate(db);_authorized(db,ledger,rows)
        if not has_v2(db) or len(rows)!=7:raise ValueError('Only seven confirmed authority calls may resume')
        if db.execute('SELECT 1 FROM calls WHERE model=? AND case_id=? AND turn=?',(model,case,turn)).fetchone():
            raise ValueError('Existing reservation/response requires recovery, never send')
        terminal=ledger._terminal_failure_rows(db,rows)
        if any(r[5]!='complete' and r not in terminal for r in rows):raise ValueError('Other uncertainty holds recovery')
        pair=db.execute('SELECT nonce,state,results FROM controlled_pairs WHERE case_id=?',(case,)).fetchone()
        if pair is None or pair[:2]!=(nonce,'running'):raise ValueError('Preserve exact running lease; never reset an incident')
        results=json.loads(pair[2]);peer='openai/gpt-oss-20b'
        if set(results)!={peer} or results[peer].get('evidence_sha256')!=peer_evidence_sha256:
            raise ValueError('Saved peer evaluation must match independent checkpoint')
        completed=[r for r in rows if r[:3]==(peer,case,1)]
        if len(completed)!=1 or completed[0][5]!='complete':raise ValueError('Completed peer response required')
        definition='policy TEXT PRIMARY KEY,model TEXT,case_id TEXT,turn INTEGER,packet_sha256 TEXT,evidence_sha256 TEXT,history_sha256 TEXT,nonce_hash TEXT'
        expected=(INTENT_RECOVERY_POLICY,model,case,turn,packet_sha256,evidence_sha256,digest(sorted(rows)),digest(nonce))
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='controller_intent_resolution'").fetchone():
            db.execute('CREATE TABLE controller_intent_resolution ('+definition+')')
            db.execute('INSERT INTO controller_intent_resolution VALUES (?,?,?,?,?,?,?,?)',expected)
        elif db.execute('SELECT * FROM controller_intent_resolution').fetchall()!=[expected]:
            raise ValueError('Earlier reconciliation cannot change')
        return {'status':'controlled-existing-pair-resumed','case_id':case,'models':[model],
            'maximum_calls_per_model':ledger.case_call_limit(case),'nonce':nonce,'attempts_consumed':7,
            'history_sha256':expected[6],'evidence_sha256':evidence_sha256}
