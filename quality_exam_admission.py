"""Purpose-bound admission extension for the existing comparison authority.

No provider, key, network, new journal or budget. Public Dot packets only.
Enrollment records preparation, never inference permission. The old 182 ceiling,
all historical calls, usage charges and receipts remain in the same journal.
"""
import copy
from hashlib import sha256
import json
import math

SCOPE = 'quality-009-three-independent-cases-v1'
PRIMARY = 'openai/gpt-oss-120b'
IDS = ('q009-editorial-queue-v1', 'q009-exhibit-cues-v1', 'q009-thumbnail-crop-v1')
FREEZE = '38e602cfaa75561961b47f7b622757027f3080de4b77fc3dedd49a994a223466'
HANDOFF = '9fbd582fe1dbb520c81085a5dc0c546590b0a73ac0f4f5c60e11a1ab7a178811'
CONFIG_SHA256 = '0b249baeabc5227ea8a8765a310b1520007ddcdebe405c573e9d0610587dd4d0'


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def is_case(case):
    return type(case) is str and case in IDS


def prepare(raw):
    """Rebuild each exact existing transport packet from the pinned public handoff."""
    from code_investigator import SourceFile, Evidence, InvestigationRequest, review_request
    from advisor_groq import comparison_body
    if type(raw) is not bytes or sha256(raw).hexdigest() != HANDOFF:
        raise ValueError('Pinned Dot public handoff required')
    handoff = json.loads(raw)
    if handoff['freeze'] != FREEZE or tuple(r['public']['id'] for r in handoff['cases']) != IDS:
        raise ValueError('Independent three-case commitment required')
    cases = {}
    for row in handoff['cases']:
        p, c = row['public'], row['commitment']
        if (set(p) != {'id','source','symptom','contract','public_checks'}
                or c['author'] != 'Dot' or c['investigator_freeze_sha256'] != FREEZE
                or digest(p) != c['public_sha256']):
            raise ValueError('Only the committed public material is admitted')
        req = InvestigationRequest(p['id'], (SourceFile('site_logic.py',p['source']),),
            (Evidence('symptom_1','synthetic-observation',p['symptom']),
             Evidence('contract_1','operator-contract',p['contract']),
             Evidence('public_checks_1','public-reproduction',p['public_checks'])), {})
        body, request_hash = comparison_body(req, PRIMARY, profile='frozen-v1')
        expected = {'payload_bytes':len(body),'payload_sha256':sha256(body).hexdigest(),'request_sha256':request_hash}
        if expected != row['transport_commitment']:
            raise ValueError('Transport drift invalidates evaluator handoff')
        cases[p['id']] = {'envelope':review_request(req), 'body_sha256':expected['payload_sha256'],
                         'public_sha256':c['public_sha256'], 'oracle_sha256':c['oracle_sha256'],
                         'evaluator_sha256':c['evaluator_sha256']}
    result = {'scope':SCOPE,'handoff_sha256':HANDOFF,'freeze':FREEZE,'cases':cases}
    return {**result, 'sha256':digest(result)}


def _config(value):
    if type(value) is not dict or set(value) != {'scope','handoff_sha256','freeze','cases','sha256'}:
        raise ValueError('Bound exam configuration required')
    if (value['scope'] != SCOPE or value['handoff_sha256'] != HANDOFF or value['freeze'] != FREEZE
            or tuple(sorted(value['cases'])) != tuple(sorted(IDS))
            or value['sha256'] != CONFIG_SHA256
            or value['sha256'] != digest({k:v for k,v in value.items() if k != 'sha256'})):
        raise ValueError('Exam configuration binding rejected')
    return value


def history(db):
    rows = db.execute('SELECT * FROM calls WHERE case_id NOT IN (?,?,?) ORDER BY model,case_id,turn', IDS).fetchall()
    # Scope is the completed, closed eleven-attempt contest, not a fresh budget.
    if len(rows) != 11 or sum(r[5]=='complete' for r in rows) != 7 or sum(r[5]=='failed' for r in rows) != 4:
        raise ValueError('Retain exactly the closed historical calls; pending/received is not reconciled')
    for model, n, known, charge in ((PRIMARY,6,10528,14192),('openai/gpt-oss-20b',5,9970,14192)):
        group = [r for r in rows if r[0] == model]
        if (len(group) != n or sum((r[6] or 0)+(r[7] or 0) for r in group) != known
                or sum(r[6] is None or r[7] is None for r in group)*7096 != charge):
            raise ValueError('Historical model usage differs from retained evidence')
    return digest(rows)


def read_scope(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='quality009_preparation'").fetchone():
        raise ValueError('Exam scope has not been enrolled; no inference authority')
    rows = db.execute('SELECT config,anchor FROM quality009_preparation').fetchall()
    if len(rows) != 1:
        raise ValueError('Single immutable purpose binding required')
    config = _config(json.loads(rows[0][0]))
    if history(db) != rows[0][1]:
        raise ValueError('Historical calls changed; never reset or rebind')
    return config, rows[0][1]


def enroll(ledger, config):
    """Append metadata to an EXISTING authority; do not authorize or change calls."""
    config = _config(copy.deepcopy(config))
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE'); ledger._validate(db)
        anchor = history(db)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='quality009_preparation'").fetchone():
            existing, old_anchor = read_scope(db)
            if existing != config or old_anchor != anchor:
                raise ValueError('Do not replace an existing exam purpose')
        else:
            db.execute('CREATE TABLE quality009_preparation(scope TEXT PRIMARY KEY, config TEXT NOT NULL, anchor TEXT NOT NULL)')
            db.execute('INSERT INTO quality009_preparation VALUES(?,?,?)',(SCOPE,canonical(config),anchor))
    return {'scope_sha256':config['sha256'],'historical_calls_sha256':anchor,
            'inference_authorized':False,'new_calls':0}


def validate_rows(db, rows):
    exams = [r for r in rows if is_case(r[1])]
    if not exams:
        return
    config, _ = read_scope(db)
    for r in exams:
        if r[0] != PRIMARY or r[2] != 1 or r[3] != config['cases'][r[1]]['body_sha256']:
            raise ValueError('Only one exact first-turn primary-model packet per exam case')


def admit(broker, proof, model, case, now):
    """Fresh trusted operator proof required before reserve AND before key access."""
    with broker.ledger._connection() as db:
        config, anchor = read_scope(db)
        rows = broker.ledger._validate(db)
    gates = ('owner_inference_approved','custody_independently_reviewed','free_plan_confirmed',
        'no_billing_enabled',
        'oracle_inference_approved','synthetic_only','tokenizer_verified','oracle_context_verified',
        'reservation_accounting_approved')
    if (type(proof) is not dict or model != PRIMARY or proof.get('model') != model
            or proof.get('approval_scope') != SCOPE or proof.get('scope_sha256') != config['sha256']
            or proof.get('historical_calls_sha256') != anchor
            or any(proof.get(g) is not True for g in gates)
            or type(proof.get('maximum_exam_calls')) is not int or proof['maximum_exam_calls'] != 3
            or type(proof.get('automatic_retries')) is not int or proof['automatic_retries'] != 0 or proof.get('automatic_fallback') is not False
            or proof.get('accounting_policy_sha256') != broker.counter_policy_sha256
            or type(proof.get('expires_at')) not in (int,float) or not math.isfinite(proof['expires_at'])
            or not now <= proof['expires_at'] <= now+300):
        raise ValueError('Fresh purpose-specific owner, custody, free-account and quota approval required')
    permission_policy = proof.get('permission_admission_policy', 'verified')
    if permission_policy == 'first-case-authority-receipt-v1':
        if (proof.get('first_case_permission_discovery_approved') is not True
                or proof.get('model_permissions_confirmed') is not False
                or proof.get('evaluator_channel_verified') is not True):
            raise ValueError('Distinct permission-discovery approval; no fabricated permission')
        exams = [r for r in rows if is_case(r[1])]
        if case == IDS[0]:
            # Rechecks around the single reserved exchange are admission, not
            # permission for replay. reserve() consumes the slot exactly once.
            if (proof.get('permission_receipt_sha256') is not None
                    or any(r[1] != IDS[0] or r[5] != 'reserved' for r in exams)):
                raise ValueError('Only the first exact pending attempt can discover permission')
        else:
            evidence = permission_evidence(broker.ledger)
            if proof.get('permission_receipt_sha256') != evidence['receipt_sha256']:
                raise ValueError('Authority-retained first receipt required for subsequent admission')
    elif permission_policy != 'verified' or proof.get('model_permissions_confirmed') is not True:
        raise ValueError('Verified permission or explicitly approved first-case discovery required')
    policy=proof.get('quota_admission_policy','verified')
    if policy=='owner-approved-unknown-balance-v1':
        # A separate owner decision accepts possible 429/early termination. It
        # never turns configured ceilings or local usage into provider balance.
        if (proof.get('unknown_balance_owner_approved') is not True
                or proof.get('remaining_quotas_confirmed') is not False
                or any(proof.get(k) is not None for k in
                    ('requests_remaining','tokens_remaining_minute','tokens_remaining_day'))):
            raise ValueError('Explicit unknown-balance consent; no fabricated remaining quota')
        for field,minimum in (('configured_requests_per_minute',1),('configured_requests_per_day',3),
                ('configured_tokens_per_minute',7096),('configured_tokens_per_day',21288)):
            if type(proof.get(field)) is not int or proof[field]<minimum:
                raise ValueError('Known configured limits cannot support the bounded exam')
        return
    if policy!='verified' or proof.get('remaining_quotas_confirmed') is not True:
        raise ValueError('Verified quota or separately approved bounded unknown-balance policy required')
    remaining = 3-sum(is_case(r[1]) for r in rows)
    # After reservation, retain admission for validating its response, never a new send.
    for name, minimum in (('requests_remaining',max(1,remaining)),
            ('tokens_remaining_minute',7096),('tokens_remaining_day',max(1,remaining)*7096)):
        if type(proof.get(name)) is not int or proof[name] < minimum:
            raise ValueError('Insufficient current verified quota for exact admitted exam')


def permission_evidence(ledger):
    """Keyless evidence from the original authority, never a caller/model flag.

    Acknowledged, validated successful candidate only. Existing reserve/verdict
    checks separately require independent acceptance before another exchange.
    """
    with ledger._connection() as db:
        read_scope(db)
        row = db.execute('SELECT state,response_digest FROM calls WHERE model=? AND case_id=? AND turn=1',
                         (PRIMARY, IDS[0])).fetchone()
    if not row or row[0] != 'complete':
        raise ValueError('First attempt not durably acknowledged; permission remains uncertain')
    report = ledger.recover_response(PRIMARY, IDS[0], 1)
    if (report.get('model') != PRIMARY or report.get('case_id') != IDS[0]
            or report.get('turn') != 1 or report.get('response_sha256') != row[1]
            or report.get('status') != 'received-awaiting-client-ack'
            or type(report.get('candidate')) is not dict
            or report['candidate'].get('status') != 'proposed_patch'):
        raise ValueError('First response cannot release permission discovery')
    return {'model': PRIMARY, 'case_id': IDS[0], 'response_sha256': row[1],
            'receipt_sha256': digest(report), 'scope_sha256': CONFIG_SHA256}


def reserve(db, ledger, rows, model, case, turn, body_digest, now):
    config, _ = read_scope(db)
    if model != PRIMARY or turn != 1 or config['cases'][case]['body_sha256'] != body_digest:
        raise ValueError('Exact single-turn primary exam packet required')
    exams = [r for r in rows if is_case(r[1])]
    if len(rows) >= 182 or len(exams) >= 3 or any(r[1]==case for r in exams):
        raise ValueError('Existing total ceiling or single-attempt exam slot consumed')
    if any(r[5] != 'complete' for r in exams):
        raise ValueError('Exam result active, failed or uncertain; no retry or next case')
    # Only independently accepted prior candidates may release the next case.
    for r in exams:
        retained = ledger.recover_response(model,r[1],1)
        candidate = retained.get('candidate') or {}
        if candidate.get('status') != 'proposed_patch' or len(candidate.get('patches',[])) != 1:
            raise ValueError('Non-candidate response stops exam; no extra inference')
        verdict = db.execute('SELECT candidate_sha256,accepted FROM quality009_verdicts WHERE case_id=?',(r[1],)).fetchone() if db.execute("SELECT 1 FROM sqlite_master WHERE name='quality009_verdicts'").fetchone() else None
        expected = sha256(candidate['patches'][0]['replacement'].encode()).hexdigest()
        if verdict != (expected,1):
            raise ValueError('Independent candidate-bound verdict required before next case')
    if rows and now-max(r[4] for r in rows) < 61:
        raise ValueError('Existing global pacing/clock regression hold')
    recent = [r for r in rows if r[4] > now-86400-60]
    if sum(ledger._token_charge(r) for r in recent)+7096 > 160000:
        raise ValueError('Existing rolling token ceiling consumed')
    db.execute('INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?)',(model,case,turn,body_digest,now,'reserved',None,None,None))


def record_verdict(ledger, *, case, candidate_sha256, oracle_sha256, evaluator_sha256,
                   accepted, trusted_evaluator_channel=False):
    """Record an operator-reviewed Dot verdict bound to the exact returned source.

    Caller must authenticate/review Dot's channel; hashes are not signatures.
    Missing/negative verdicts cannot authorize another inference.
    """
    if trusted_evaluator_channel is not True or type(accepted) is not bool or not is_case(case):
        raise ValueError('Reviewed independent evaluator channel required')
    with ledger._connection() as db:
        db.execute('BEGIN IMMEDIATE'); config,_=read_scope(db)
        c=config['cases'][case]
        if (oracle_sha256,evaluator_sha256)!=(c['oracle_sha256'],c['evaluator_sha256']):
            raise ValueError('Independent evaluator commitment mismatch')
        report=ledger.recover_response(PRIMARY,case,1)
        candidate=report.get('candidate') or {}
        patches=candidate.get('patches',[])
        if (candidate.get('status')!='proposed_patch' or len(patches)!=1
                or sha256(patches[0]['replacement'].encode()).hexdigest()!=candidate_sha256):
            raise ValueError('Verdict must bind the exact fresh candidate')
        db.execute('CREATE TABLE IF NOT EXISTS quality009_verdicts(case_id TEXT PRIMARY KEY, candidate_sha256 TEXT NOT NULL, accepted INTEGER NOT NULL)')
        old=db.execute('SELECT candidate_sha256,accepted FROM quality009_verdicts WHERE case_id=?',(case,)).fetchone()
        if old is not None and old!=(candidate_sha256,int(accepted)):
            raise ValueError('Verdicts are immutable; no automatic recovery or replacement')
        db.execute('INSERT OR IGNORE INTO quality009_verdicts VALUES(?,?,?)',(case,candidate_sha256,int(accepted)))
