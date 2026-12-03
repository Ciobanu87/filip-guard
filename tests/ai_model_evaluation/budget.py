"""Comparison limits/reservations; tokenizer acquisition has a separate CI gate."""
import math

MODELS=('openai/gpt-oss-120b','openai/gpt-oss-20b')
CASES=30
OWNER_CONDITIONAL_CALL_CEILING=182
OPTIONAL_STABILITY_APPROVED=False
CALLS_PER_CASE=3
CALIBRATION_PER_MODEL=1
STABILITY_CASES_PER_MODEL=5
INPUT_TOKEN_CAP=3000
OUTPUT_TOKEN_CAP=4096  # Includes reasoning, not only the final JSON answer.
RESERVED_TOKENS_PER_CALL=INPUT_TOKEN_CAP+OUTPUT_TOKEN_CAP
CASE_DEADLINE_SECONDS=240
CALL_DEADLINE_SECONDS=60
MINIMUM_REQUEST_GAP_SECONDS=61
REQUALIFICATION_CASE='calibration-requalification'
RECOVERY_APPROVAL_SCOPE='gpt-oss-one-120b-requalification-within-182'
FINAL_QUALIFICATION_CASE='calibration-final-qualification'
FINAL_APPROVAL_SCOPE='gpt-oss-final-single-120b-qualification-within-182'
FINAL_RECOVERY_POLICY='owner-20261130-two-failures-one-final-120b-89-each-v1'
QUALIFICATION_CASES=('calibration',REQUALIFICATION_CASE,FINAL_QUALIFICATION_CASE)
EVALUATION_CALLS_PER_MODEL=89
TWO_TURN_CASE='configuration-security-6'
RECOVERY_POLICY='owner-20261130-one-120b-requalification-89-each-v1'
RESERVATION_ACCOUNTING='conservative-reservation-provider-usage-v1'
from hashlib import sha256 as _sha256
RESERVATION_POLICY_SHA256=_sha256((RESERVATION_ACCOUNTING+':3000:4096:182:160000').encode()).hexdigest()


def _execution_metrics(started,result):
    """Trusted local timing/RSS, never pretend API model-host RAM is visible."""
    import platform,re,time
    elapsed=time.monotonic()-started
    if not math.isfinite(elapsed) or not 0<=elapsed<=CALL_DEADLINE_SECONDS+1:
        raise ValueError('Transport timing rejected')
    rss=None
    if platform.system()=='Linux':
        try:
            import resource
            observed=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if type(observed) is int and 0<observed<2**50:rss=observed*1024
        except (ImportError,OSError):pass
    fingerprint=result.get('system_fingerprint') if type(result) is dict else None
    if type(fingerprint) is not str or not re.fullmatch(r'fp_[a-f0-9]{8,64}',fingerprint):fingerprint=None
    return {'transport_round_trip_seconds':round(elapsed,6),'broker_peak_rss_bytes':rss,
        'provider_model_peak_rss_bytes':None,'system_fingerprint':fingerprint,
        'resource_scope':'broker-process-only-model-host-not-observable'}


def plan(*,include_stability=False):
    if type(include_stability) is not bool:raise ValueError('Explicit optional stability stage required')
    incidents=CASES+(STABILITY_CASES_PER_MODEL if include_stability else 0)
    maximum_per_model=CALIBRATION_PER_MODEL+incidents*CALLS_PER_CASE
    minimum_per_model=CALIBRATION_PER_MODEL+incidents
    # Conservative single shared pool, never assume additive model quotas.
    daily_reserved_tokens=160000
    daily_calls=daily_reserved_tokens//RESERVED_TOKENS_PER_CALL
    return {'models':list(MODELS),'cases_per_model':CASES,'max_calls_per_case':CALLS_PER_CASE,
        'calibration_calls':len(MODELS)*CALIBRATION_PER_MODEL,
        'stability_included':include_stability,
        'minimum_calls_if_one_call_per_incident':minimum_per_model*len(MODELS),
        'maximum_calls_per_model':maximum_per_model,'maximum_calls_total':maximum_per_model*len(MODELS),
        'max_input_tokens_per_call':INPUT_TOKEN_CAP,'max_completion_tokens_per_call':OUTPUT_TOKEN_CAP,
        'reserved_tokens_per_call':RESERVED_TOKENS_PER_CALL,
        'reserved_tokens_total':maximum_per_model*len(MODELS)*RESERVED_TOKENS_PER_CALL,
        'max_tokens_per_case':CALLS_PER_CASE*RESERVED_TOKENS_PER_CALL,
        'request_gap_seconds':MINIMUM_REQUEST_GAP_SECONDS,
        'daily_call_ceiling_at_reference_quota_with_reserve':daily_calls,
        'quota_days_at_full_reservation_shared_pool':math.ceil(maximum_per_model*len(MODELS)/daily_calls),
        'owner_conditional_call_ceiling':OWNER_CONDITIONAL_CALL_CEILING,
        'optional_stability_approved':OPTIONAL_STABILITY_APPROVED,
        'configured_account_limits_confirmed_from_owner_screenshot':True,
        'free_plan_confirmed':False,'model_permissions_confirmed':False,
        'remaining_quotas_confirmed':False,
        'account_quotas_confirmed':False,'real_inference_authorized':False,
        'paid_fallback_allowed':False,'budget_lei':0}


def sanitized_failure_diagnostic(value):
    """Reconstruct allowlisted telemetry; never serialize arbitrary exceptions."""
    from advisor_diagnostics import AdvisorFailure
    data=value if type(value) is dict else {}
    return AdvisorFailure(data.get('code') if type(data.get('code')) is str else 'unknown',
        data.get('stage') if type(data.get('stage')) is str else 'unknown',http_status=data.get('http_status'),
        retry_after=data.get('retry_after_seconds'),provider_code=data.get('provider_code'),
        provider_type=data.get('provider_type'),quota=data,contract_diagnostic=data.get('contract_diagnostic')).diagnostic


class ComparisonLedger:
    """Offline reservation primitive, NOT account verification or network authority.

    Trusted host integration supplies authorization, an explicit input policy
    and authoritative response usage; reservations never masquerade as counts.
    A reservation is consumed before send and survives uncertainty/restart. Never
    auto-create a missing history on resume or release a consumed reservation.
    Keep this file in private durable storage, outside disposable candidate labs.
    """
    def __init__(self,path,*,manifest_sha256,initialize=False):
        import os
        import re
        import sqlite3
        import stat
        from pathlib import Path
        self.path=Path(path)
        if type(initialize) is not bool:raise ValueError("Explicit initialization required")
        if not re.fullmatch('[a-f0-9]{64}',manifest_sha256):raise ValueError('Manifest commitment required')
        self.manifest=manifest_sha256
        parent=self.path.parent.lstat()
        if not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=os.getuid() or parent.st_mode & 0o077:
            raise ValueError('Private owner-controlled journal directory required')
        if initialize:
            fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
            os.close(fd)
            with self._connection() as db:
                db.execute('CREATE TABLE binding (manifest TEXT NOT NULL)')
                db.execute('INSERT INTO binding VALUES (?)',(self.manifest,))
                db.execute('''CREATE TABLE calls (model TEXT NOT NULL,case_id TEXT NOT NULL,
                    turn INTEGER NOT NULL,digest TEXT NOT NULL,started REAL NOT NULL,
                    state TEXT NOT NULL,input_tokens INTEGER,output_tokens INTEGER,
                    response_digest TEXT, PRIMARY KEY(model,case_id,turn), UNIQUE(model,digest))''')
                db.execute('''CREATE TABLE response_store (model TEXT NOT NULL,case_id TEXT NOT NULL,
                    turn INTEGER NOT NULL,body TEXT NOT NULL,body_digest TEXT NOT NULL,
                    PRIMARY KEY(model,case_id,turn))''')
                self._create_diagnostic_table(db)
        with self._connection() as db:
            self._validate(db)

    def _connection(self):
        import os
        import sqlite3
        import stat
        from contextlib import contextmanager
        @contextmanager
        def connect():
            info=self.path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink!=1):
                raise ValueError('Unsafe journal; never replace or reset history')
            db=sqlite3.connect(self.path.resolve().as_uri()+'?mode=rw',uri=True,timeout=5)
            try:
                db.execute('PRAGMA synchronous=FULL')
                yield db
                db.commit()
            except BaseException:
                db.rollback();raise
            finally:db.close()
        return connect()

    def _validate(self,db):
        if db.execute('SELECT manifest FROM binding').fetchall()!=[(self.manifest,)]:
            raise ValueError('Different or missing corpus history')
        db.execute('SELECT response_digest FROM calls LIMIT 0')  # Legacy schema must hold before any send.
        db.execute('SELECT body,body_digest FROM response_store LIMIT 0')
        rows=db.execute('SELECT model,case_id,turn,digest,started,state,input_tokens,output_tokens FROM calls').fetchall()
        if len(rows)>OWNER_CONDITIONAL_CALL_CEILING:raise ValueError('Budget history invalid')
        import re
        for model,case,turn,digest,started,state,inp,out in rows:
            if (model not in MODELS or not self._slot(case,turn) or not re.fullmatch('[a-f0-9]{64}',digest)
                    or type(started) not in (int,float) or not math.isfinite(started) or started<0
                    or state not in ('reserved','received','complete','failed')):
                raise ValueError('Reservation history invalid')
            if state=='failed' and (inp is not None or out is not None):
                if type(inp) is not int or not 0<inp<=131072 or type(out) is not int or not 0<out<=131072:
                    raise ValueError('Observed failure usage invalid')
            if state in ('complete','received') and (type(inp) is not int or not 0<inp<=INPUT_TOKEN_CAP
                    or type(out) is not int or not 0<out<=OUTPUT_TOKEN_CAP):
                raise ValueError('Usage history invalid')
        if any(r[1].startswith('q009-') for r in rows):
            from quality_exam_admission import validate_rows
            validate_rows(db,rows)
        return rows

    @staticmethod
    def _slot(case,turn):
        from quality_exam_admission import is_case
        groups=('commerce-booking','web-code','database','wordpress-custom','configuration-security')
        return type(turn) is int and ((is_case(case) and (turn==1 or case=='q009-exhibit-cues-v1' and turn==2)) or (case in QUALIFICATION_CASES and turn==1) or
            (case in {group+'-'+str(i) for group in groups for i in range(1,7)} and 1<=turn<=CALLS_PER_CASE))

    def reserve(self,model,case,turn,digest,*,now,admitted=False,input_tokens=None):
        import re
        if (admitted is not True or model not in MODELS or not self._slot(case,turn)
                or type(digest) is not str or not re.fullmatch('[a-f0-9]{64}',digest)
                or type(now) not in (int,float) or not math.isfinite(now) or now<0
                or type(input_tokens) is not int or not 0<input_tokens<=INPUT_TOKEN_CAP):
            raise ValueError('Trusted admission, bounded input reservation and approved slot required')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE')
            rows=self._validate(db)
            from quality_exam_admission import is_case, reserve
            if is_case(case):
                reserve(db,self,rows,model,case,turn,digest,now)
                return
            recovery=self._requalification_policy(db,rows)
            terminal=self._terminal_failure_rows(db,rows) if recovery else []
            if any(r[5]!='complete' and r not in terminal for r in rows):
                raise ValueError('Uncertain or failed attempt requires reconciliation')
            if case==REQUALIFICATION_CASE and (not recovery or model!=MODELS[0]):
                raise ValueError('Exactly one separately approved 120B requalification required')
            if case==FINAL_QUALIFICATION_CASE and (not self._final_policy(db,rows) or model!=MODELS[0]):
                raise ValueError('Exactly one final separately approved 120B qualification required')
            if recovery:
                if case=='calibration' and model==MODELS[0]:
                    raise ValueError('Original 120B slot permanently consumed')
                evaluation=[r for r in rows if r[0]==model and r[1] not in QUALIFICATION_CASES]
                if case not in QUALIFICATION_CASES:
                    if len(evaluation)>=EVALUATION_CALLS_PER_MODEL or (case==TWO_TURN_CASE and turn>2):
                        raise ValueError('Frozen equal 89-call evaluation ceiling')
            if len(rows)>=OWNER_CONDITIONAL_CALL_CEILING:raise ValueError('Owner ceiling consumed')
            if any(r[:3]==(model,case,turn) or (r[0]==model and r[3]==digest) for r in rows):
                raise ValueError('Attempt or exact request already consumed')
            previous=[r for r in rows if r[0]==model and r[1]==case]
            if turn!=len(previous)+1:raise ValueError('Sequential attempts required')
            if previous and case!='calibration' and now-min(r[4] for r in previous)>=CASE_DEADLINE_SECONDS:
                raise ValueError('Case deadline consumed')
            if rows and now-max(r[4] for r in rows)<MINIMUM_REQUEST_GAP_SECONDS:
                raise ValueError('Global pacing or clock regression hold')
            recent=[r for r in rows if r[4]>now-86400-CALL_DEADLINE_SECONDS]
            headroom=(2 if recovery and case==TWO_TURN_CASE else CALLS_PER_CASE) if case not in QUALIFICATION_CASES and turn==1 else 1
            if sum(self._token_charge(r) for r in recent)+headroom*RESERVED_TOKENS_PER_CALL>160000:
                raise ValueError('Conservative rolling daily reservation exhausted')
            db.execute('INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?)',
                (model,case,turn,digest,now,'reserved',None,None,None))

    @staticmethod
    def _token_charge(row):
        observed=row[6]+row[7] if row[6] is not None and row[7] is not None else None
        if row[5]=='complete':return observed
        return max(RESERVED_TOKENS_PER_CALL,observed or 0)

    def accounting_summary(self,*,now):
        if type(now) not in (int,float) or not math.isfinite(now) or now<0:raise ValueError('Accounting clock required')
        with self._connection() as db:rows=self._validate(db)
        recent=[r for r in rows if r[4]>now-86400-CALL_DEADLINE_SECONDS]
        charge=sum(self._token_charge(r) for r in recent)
        return {'attempts_consumed':len(rows),'rolling_token_charge':charge,
            'rolling_internal_token_ceiling':160000,'internal_token_headroom':max(0,160000-charge),
            'known_provider_tokens':sum(r[6]+r[7] for r in rows if r[6] is not None and r[7] is not None),
            'pending_or_failed_attempts':sum(r[5]!='complete' for r in rows),
            'attempts_refunded':0,'account_remaining_quota_claimed':False}

    def finish(self,model,case,turn,*,input_tokens=None,output_tokens=None):
        # Missing/out-of-bound telemetry fails closed and retains the charged slot.
        good=(type(input_tokens) is int and 0<input_tokens<=INPUT_TOKEN_CAP and
              type(output_tokens) is int and 0<output_tokens<=OUTPUT_TOKEN_CAP)
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');self._validate(db)
            row=db.execute('SELECT state FROM calls WHERE model=? AND case_id=? AND turn=?',(model,case,turn)).fetchone()
            if row!=('reserved',):raise ValueError('Only one pending attempt may be finalized once')
            db.execute('UPDATE calls SET state=?,input_tokens=?,output_tokens=? WHERE model=? AND case_id=? AND turn=?',
                ('complete' if good else 'failed',input_tokens if good else None,
                 output_tokens if good else None,model,case,turn))
        if not good:raise ValueError('Unknown or invalid usage; stop without retry')

    @staticmethod
    def _create_diagnostic_table(db):
        db.execute("""CREATE TABLE failure_diagnostics (model TEXT NOT NULL,case_id TEXT NOT NULL,
            turn INTEGER NOT NULL,request_digest TEXT NOT NULL,body TEXT NOT NULL,
            body_digest TEXT NOT NULL,PRIMARY KEY(model,case_id,turn))""")

    def diagnostic_storage_ready(self):
        with self._connection() as db:
            self._validate(db)
            db.execute('SELECT model,case_id,turn,request_digest,body,body_digest FROM failure_diagnostics LIMIT 0')

    def provision_diagnostic_storage(self,*,owner_approved=False):
        """Explicit additive upgrade, never automatic on resume; no backfill."""
        if owner_approved is not True:raise ValueError('Explicit diagnostic storage upgrade approval required')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');self._validate(db)
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='failure_diagnostics'").fetchone():
                self._create_diagnostic_table(db)
            db.execute('SELECT model,case_id,turn,request_digest,body,body_digest FROM failure_diagnostics LIMIT 0')

    def fail(self,model,case,turn,*,input_tokens=None,output_tokens=None,diagnostic=None):
        """Atomically retain a safe diagnostic and the permanently charged hold."""
        import json
        from hashlib import sha256
        safe=sanitized_failure_diagnostic(diagnostic)
        known=(type(input_tokens) is int and 0<input_tokens<=131072
               and type(output_tokens) is int and 0<output_tokens<=131072)
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');self._validate(db)
            row=db.execute("SELECT digest FROM calls WHERE model=? AND case_id=? AND turn=? AND state='reserved'",
                (model,case,turn)).fetchone()
            if row is None:raise ValueError('Only a retained pending attempt may fail')
            if ('contract_diagnostic' in safe
                    and safe['contract_diagnostic'].get('request_sha256')!=row[0]):
                # Keep the original error/charge even if optional telemetry is
                # forged or misbound. Never attach another request's context.
                safe.pop('contract_diagnostic')
            body=json.dumps(safe,sort_keys=True,separators=(',',':'),allow_nan=False)
            db.execute("INSERT INTO failure_diagnostics VALUES (?,?,?,?,?,?)",
                (model,case,turn,row[0],body,sha256(body.encode()).hexdigest()))
            changed=db.execute("""UPDATE calls SET state='failed',input_tokens=?,output_tokens=?
                WHERE model=? AND case_id=? AND turn=? AND state='reserved'""",
                (input_tokens if known else None,output_tokens if known else None,model,case,turn)).rowcount
            if changed!=1:raise ValueError('Only a retained pending attempt may fail')

    def failure_diagnostic(self,model,case,turn):
        """Private recovery only; no inference and no state change or replay."""
        import json
        from hashlib import sha256
        with self._connection() as db:
            self._validate(db)
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='failure_diagnostics'").fetchone():
                return None  # Historical diagnostics cannot be reconstructed.
            row=db.execute("""SELECT f.body,f.body_digest,f.request_digest,c.digest,c.state
                FROM failure_diagnostics f JOIN calls c USING(model,case_id,turn)
                WHERE f.model=? AND f.case_id=? AND f.turn=?""",(model,case,turn)).fetchone()
            if row is None:return None
            body,digest,request_digest,charged_digest,state=row
            if (state!='failed' or request_digest!=charged_digest or len(body)>4096
                    or sha256(body.encode()).hexdigest()!=digest):
                raise ValueError('Diagnostic integrity rejected')
            data=json.loads(body)
            if data!=sanitized_failure_diagnostic(data):raise ValueError('Unreviewed diagnostic rejected')
            if ('contract_diagnostic' in data
                    and data['contract_diagnostic'].get('request_sha256')!=request_digest):
                raise ValueError('Contract diagnostic request binding rejected')
            return data

    def summary(self):
        with self._connection() as db:rows=self._validate(db)
        return {'reserved_calls':len(rows),'reserved_tokens':len(rows)*RESERVED_TOKENS_PER_CALL,
            'unresolved_or_failed':sum(r[5]!='complete' for r in rows),
            'maximum_calls':OWNER_CONDITIONAL_CALL_CEILING,'network_authority':False}

    @staticmethod
    def _history_digest(rows):
        import json
        from hashlib import sha256
        return sha256(json.dumps(rows,separators=(',',':'),allow_nan=False).encode()).hexdigest()

    def _reconciled_failures(self,db,rows):
        import json
        original=[r for r in rows if r[:3]==(MODELS[0],'calibration',1)]
        if len(original)!=1 or original[0][5:]!=('failed',None,None):
            raise ValueError('Original unknown-usage 120B failure must remain unchanged')
        # The earlier private audit binds SELECT * (which includes response_digest).
        full=db.execute('SELECT * FROM calls WHERE model=? AND case_id=? AND turn=1',
                        (MODELS[0],'calibration')).fetchall()
        if len(full)!=1 or full[0][8] is not None:
            raise ValueError('Original failed response binding changed')
        audit=db.execute('SELECT history_sha256,evidence FROM failure_reconciliation_audit').fetchall()
        expected={'attempts_consumed':1,'attempts_refunded':0,'reserved_tokens_retained':7096,
            'provider_usage_known':False,'historical_cause_known':False,'inference_hold_preserved':True,
            'qualification_success':False,'owner_approved':True}
        if (len(audit)!=1 or audit[0][0]!=self._history_digest(full)
                or json.loads(audit[0][1])!=expected):
            raise ValueError('Exact owner-reconciled historical failure required')
        return original

    def _requalification_policy(self,db,rows):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='requalification_authorization'").fetchone():
            return False
        terminal=self._reconciled_failures(db,rows)
        expected=(RECOVERY_POLICY,self._history_digest(terminal),self.manifest,EVALUATION_CALLS_PER_MODEL,TWO_TURN_CASE)
        if db.execute('SELECT * FROM requalification_authorization').fetchall()!=[expected]:
            raise ValueError('Recovery policy binding rejected')
        return True

    def authorize_requalification(self,*,owner_approved=False):
        """Explicit additive authorization; never rewrite the failed call or usage."""
        if owner_approved is not True:raise ValueError('Separate owner requalification approval required')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');rows=self._validate(db)
            if self._requalification_policy(db,rows):return
            terminal=self._reconciled_failures(db,rows)
            if rows!=terminal:raise ValueError('Authorize only against the single reconciled historical attempt')
            db.execute('CREATE TABLE requalification_authorization '
                '(policy TEXT PRIMARY KEY, failure_sha256 TEXT NOT NULL, manifest TEXT NOT NULL, '
                'evaluation_calls INTEGER NOT NULL, two_turn_case TEXT NOT NULL)')
            db.execute('INSERT INTO requalification_authorization VALUES (?,?,?,?,?)',
                (RECOVERY_POLICY,self._history_digest(terminal),self.manifest,EVALUATION_CALLS_PER_MODEL,TWO_TURN_CASE))

    def terminal_failures(self):
        with self._connection() as db:
            rows=self._validate(db)
            return len(self._terminal_failure_rows(db,rows)) if self._requalification_policy(db,rows) else 0

    def _second_failure(self,db,rows):
        import json
        from hashlib import sha256
        second=[r for r in rows if r[:3]==(MODELS[0],REQUALIFICATION_CASE,1)]
        if len(second)!=1 or second[0][5:]!=('failed',None,None):
            raise ValueError('Second 120B attempt must remain failed with unknown usage')
        receipt=db.execute('SELECT response_digest FROM calls WHERE model=? AND case_id=? AND turn=1',
            (MODELS[0],REQUALIFICATION_CASE)).fetchone()
        stored=db.execute('SELECT request_digest,body,body_digest FROM failure_diagnostics '
            'WHERE model=? AND case_id=? AND turn=1',(MODELS[0],REQUALIFICATION_CASE)).fetchone()
        if (receipt!=(None,) or stored is None or stored[0]!=second[0][3]
                or sha256(stored[1].encode()).hexdigest()!=stored[2]
                or json.loads(stored[1])!={'code':'invalid_http','stage':'connect'}):
            raise ValueError('Exact retained connect diagnostic required; never invent a failure')
        return second[0],stored

    @staticmethod
    def _failure_binding(rows):
        # Each ledger retains its own dispatch timestamp. Request identity,
        # state and unknown usage must match across the two persistent journals.
        return ComparisonLedger._history_digest([r[:4]+r[5:] for r in rows])

    def _final_policy(self,db,rows):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='final_qualification_authorization'").fetchone():
            return False
        if not self._requalification_policy(db,rows):raise ValueError('Earlier owner authorization required')
        original=self._reconciled_failures(db,rows)
        second,diagnostic=self._second_failure(db,rows)
        expected=(FINAL_RECOVERY_POLICY,self._failure_binding(original+[second]),diagnostic[2],self.manifest,89,TWO_TURN_CASE)
        if db.execute('SELECT * FROM final_qualification_authorization').fetchall()!=[expected]:
            raise ValueError('Final single-qualification authorization binding rejected')
        return True

    def _terminal_failure_rows(self,db,rows):
        original=self._reconciled_failures(db,rows)
        if self._final_policy(db,rows):
            terminal=original+[self._second_failure(db,rows)[0]]
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='controlled_schema_v2'").fetchone():
                from fg_controlled_batches import v2_terminal
                terminal.append(v2_terminal(db,self,rows))
            return terminal
        return original

    def authorize_final_qualification(self,*,owner_approved=False):
        if owner_approved is not True:raise ValueError('New explicit single-120B approval required')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');rows=self._validate(db)
            if self._final_policy(db,rows):return
            if not self._requalification_policy(db,rows):raise ValueError('Earlier recovery binding required')
            original=self._reconciled_failures(db,rows)
            second,diagnostic=self._second_failure(db,rows)
            if len(rows)!=2 or set(rows)!=set(original+[second]):
                raise ValueError('Only the two explicitly accepted failed attempts may be reconciled')
            db.execute('CREATE TABLE final_qualification_authorization '
                '(policy TEXT PRIMARY KEY, failures_sha256 TEXT NOT NULL, diagnostic_sha256 TEXT NOT NULL, '
                'manifest TEXT NOT NULL, evaluation_calls INTEGER NOT NULL, two_turn_case TEXT NOT NULL)')
            db.execute('INSERT INTO final_qualification_authorization VALUES (?,?,?,?,?,?)',
                (FINAL_RECOVERY_POLICY,self._failure_binding(original+[second]),diagnostic[2],self.manifest,89,TWO_TURN_CASE))

    def case_call_limit(self,case):
        from quality_exam_admission import is_case
        if is_case(case):return 1
        with self._connection() as db:
            active=self._requalification_policy(db,self._validate(db))
        return 2 if active and case==TWO_TURN_CASE else CALLS_PER_CASE

    def recovery_snapshot(self):
        """Private synthetic controller bootstrap, no credentials or model calls."""
        with self._connection() as db:
            rows=self._validate(db)
            if not self._requalification_policy(db,rows):raise ValueError('Explicit recovery policy required')
            if any(r[1] not in QUALIFICATION_CASES for r in rows):
                raise ValueError('Qualification snapshot cannot bootstrap corpus execution')
            result={'manifest':self.manifest,'calls':db.execute('SELECT * FROM calls ORDER BY started,model').fetchall(),
                'audit':db.execute('SELECT * FROM failure_reconciliation_audit').fetchall(),
                'authorization':db.execute('SELECT * FROM requalification_authorization').fetchall()}
            if self._final_policy(db,rows):
                result['final_authorization']=db.execute('SELECT * FROM final_qualification_authorization').fetchall()
                result['second_diagnostic']=list(self._second_failure(db,rows)[1])
            return result

    def import_final_authorization(self,snapshot):
        """Reconcile the existing local reservation to retained authority failure.

        Original timestamps/digests stay local. The old local state is retained
        in an additive audit before its truthful reserved->failed transition.
        No authority row is changed and no controller history is recreated.
        """
        import json
        if (type(snapshot) is not dict or set(snapshot)!={'manifest','calls','audit','authorization','final_authorization','second_diagnostic'}
                or snapshot['manifest']!=self.manifest):raise ValueError('Bound final authority snapshot required')
        remote=[r for r in snapshot['calls'] if tuple(r[:3])==(MODELS[0],REQUALIFICATION_CASE,1)]
        if len(remote)!=1 or tuple(remote[0][5:])!=('failed',None,None,None):
            raise ValueError('No known authority failure to reconcile')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');rows=self._validate(db)
            if db.execute('SELECT * FROM failure_reconciliation_audit').fetchall()!=[tuple(r) for r in snapshot['audit']]:
                raise ValueError('Original controller history differs')
            if db.execute('SELECT * FROM requalification_authorization').fetchall()!=[tuple(r) for r in snapshot['authorization']]:
                raise ValueError('Earlier authorization differs')
            local=db.execute('SELECT * FROM calls WHERE model=? AND case_id=? AND turn=1',
                (MODELS[0],REQUALIFICATION_CASE)).fetchone()
            if (local is None or local[:4]!=tuple(remote[0][:4]) or local[5] not in ('reserved','failed')
                    or local[6:]!=(None,None,None)):
                raise ValueError('Missing or conflicting retained local intent')
            if local[5]=='reserved':
                db.execute('CREATE TABLE IF NOT EXISTS controller_failure_reconciliation '
                    '(request_digest TEXT PRIMARY KEY, before_state TEXT NOT NULL, before_sha256 TEXT NOT NULL)')
                before=json.dumps(local,separators=(',',':'),allow_nan=False)
                from hashlib import sha256
                db.execute('INSERT INTO controller_failure_reconciliation VALUES (?,?,?)',
                    (local[3],before,sha256(before.encode()).hexdigest()))
                db.execute("UPDATE calls SET state='failed' WHERE model=? AND case_id=? AND turn=1 AND state='reserved'",
                    (MODELS[0],REQUALIFICATION_CASE))
            stored=db.execute('SELECT request_digest,body,body_digest FROM failure_diagnostics '
                'WHERE model=? AND case_id=? AND turn=1',(MODELS[0],REQUALIFICATION_CASE)).fetchone()
            expected=tuple(snapshot['second_diagnostic'])
            if stored is None:
                db.execute('INSERT INTO failure_diagnostics VALUES (?,?,?,?,?,?)',
                    (MODELS[0],REQUALIFICATION_CASE,1)+expected)
            elif stored!=expected:raise ValueError('Conflicting controller diagnostic')
            db.execute('CREATE TABLE IF NOT EXISTS final_qualification_authorization '
                '(policy TEXT PRIMARY KEY, failures_sha256 TEXT NOT NULL, diagnostic_sha256 TEXT NOT NULL, '
                'manifest TEXT NOT NULL, evaluation_calls INTEGER NOT NULL, two_turn_case TEXT NOT NULL)')
            existing=db.execute('SELECT * FROM final_qualification_authorization').fetchall()
            if not existing:db.executemany('INSERT INTO final_qualification_authorization VALUES (?,?,?,?,?,?)',snapshot['final_authorization'])
            elif existing!=[tuple(r) for r in snapshot['final_authorization']]:raise ValueError('Conflicting final authorization')
            if not self._final_policy(db,self._validate(db)):raise ValueError('Final authorization invalid')

    def import_reconciled_authority(self,snapshot):
        """Only seed an empty new controller from the single historical failure."""
        if (type(snapshot) is not dict or set(snapshot)!={'manifest','calls','audit','authorization'}
                or snapshot['manifest']!=self.manifest or len(snapshot['calls'])!=1):
            raise ValueError('Exact single-failure authority bootstrap required')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if self._validate(db):raise ValueError('Never overwrite existing controller history')
            db.executemany('INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?)',snapshot['calls'])
            db.execute('CREATE TABLE failure_reconciliation_audit (history_sha256 TEXT PRIMARY KEY, evidence TEXT NOT NULL)')
            db.executemany('INSERT INTO failure_reconciliation_audit VALUES (?,?)',snapshot['audit'])
            db.execute('CREATE TABLE requalification_authorization '
                '(policy TEXT PRIMARY KEY, failure_sha256 TEXT NOT NULL, manifest TEXT NOT NULL, '
                'evaluation_calls INTEGER NOT NULL, two_turn_case TEXT NOT NULL)')
            db.executemany('INSERT INTO requalification_authorization VALUES (?,?,?,?,?)',snapshot['authorization'])
            rows=self._validate(db)
            if not self._requalification_policy(db,rows):raise ValueError('Invalid authority policy')


    def received(self,model,case,turn,response_digest,*,input_tokens,output_tokens):
        import re
        if (type(response_digest) is not str or not re.fullmatch('[a-f0-9]{64}',response_digest)
                or type(input_tokens) is not int or not 0<input_tokens<=INPUT_TOKEN_CAP
                or type(output_tokens) is not int or not 0<output_tokens<=OUTPUT_TOKEN_CAP):
            raise ValueError('Bounded known response required')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');self._validate(db)
            changed=db.execute("""UPDATE calls SET state='received',input_tokens=?,output_tokens=?,response_digest=?
                WHERE model=? AND case_id=? AND turn=? AND state='reserved'""",
                (input_tokens,output_tokens,response_digest,model,case,turn)).rowcount
            if changed!=1:raise ValueError('Pending reservation unavailable')

    def acknowledge(self,model,case,turn,response_digest):
        import re
        if type(response_digest) is not str or not re.fullmatch('[a-f0-9]{64}',response_digest):
            raise ValueError('Bound response acknowledgment required')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');self._validate(db)
            previous=db.execute('SELECT state,response_digest FROM calls WHERE model=? AND case_id=? AND turn=?',(model,case,turn)).fetchone()
            if previous==('complete',response_digest):return  # Idempotent after an uncertain acknowledgment delivery.
            changed=db.execute("""UPDATE calls SET state='complete' WHERE model=? AND case_id=? AND turn=?
                AND state='received' AND response_digest=?""",(model,case,turn,response_digest)).rowcount
            if changed!=1:raise ValueError('Response acknowledgment binding rejected')

    def retain_response(self,report):
        """Persist the broker's sanitized receipt before it leaves the authority.

        A dropped SSH reply can be recovered without repeating inference. This
        cannot store an unreserved receipt or overwrite a different response.
        """
        import hashlib,json
        if (type(report) is not dict or report.get('status')!='received-awaiting-client-ack'
                or report.get('writes_authorized') is not False):
            raise ValueError('Bound read-only broker receipt required')
        model,case,turn=report.get('model'),report.get('case_id'),report.get('turn')
        if model not in MODELS or not self._slot(case,turn):raise ValueError('Receipt slot rejected')
        body=json.dumps(report,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
        if len(body.encode())>65536:raise ValueError('Receipt size rejected')
        digest=hashlib.sha256(body.encode()).hexdigest()
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE');self._validate(db)
            row=db.execute('SELECT state,response_digest,input_tokens,output_tokens FROM calls WHERE model=? AND case_id=? AND turn=?',
                (model,case,turn)).fetchone()
            if (not row or row[0] not in ('received','complete') or row[1]!=report.get('response_sha256')
                    or row[2:]!=(report.get('usage',{}).get('prompt_tokens'),report.get('usage',{}).get('completion_tokens'))):
                raise ValueError('Receipt not bound to retained authority history')
            old=db.execute('SELECT body,body_digest FROM response_store WHERE model=? AND case_id=? AND turn=?',
                (model,case,turn)).fetchone()
            if old is not None and old!=(body,digest):raise ValueError('Different receipt already retained')
            if old is None:db.execute('INSERT INTO response_store VALUES (?,?,?,?,?)',(model,case,turn,body,digest))
        return report['response_sha256']

    def recover_response(self,model,case,turn):
        import hashlib,json
        if model not in MODELS or not self._slot(case,turn):raise ValueError('Receipt slot rejected')
        with self._connection() as db:
            self._validate(db)
            row=db.execute('SELECT body,body_digest,response_digest FROM response_store JOIN calls USING(model,case_id,turn) '
                'WHERE model=? AND case_id=? AND turn=?',(model,case,turn)).fetchone()
        if row is None:raise ValueError('No retained response; never re-infer an uncertain send')
        body,digest,binding=row
        if hashlib.sha256(body.encode()).hexdigest()!=digest:raise ValueError('Receipt integrity rejected')
        report=json.loads(body)
        if report.get('response_sha256')!=binding:raise ValueError('Receipt binding rejected')
        return report


def offline_runtime_preflight(manifest,initial_envelopes):
    """Exercise the complete qualified transport in this exact interpreter.

    Only disposable synthetic journals and a dummy credential exist here.
    All real sockets are denied; DNS, TCP and TLS primitives are mocked, while
    the reviewed HTTP/schema/usage/ledger path remains the actual bundled code.
    Patches are unwound before any real authority admission or key access.
    """
    import json,os,platform,socket,ssl,sys,tempfile,time
    from pathlib import Path
    from unittest.mock import Mock,patch
    from hashlib import sha256
    import advisor_groq
    manifest_hash=sha256(json.dumps(manifest,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    original_socket,original_connect,original_context=socket.socket,socket.create_connection,ssl.create_default_context
    now=[time.time()];active=[FINAL_QUALIFICATION_CASE]
    def proof(model):
        return {'model':model,'manifest_sha256':manifest_hash,'expires_at':now[0]+120,
            'approval_scope':FINAL_APPROVAL_SCOPE if active[0]==FINAL_QUALIFICATION_CASE else 'gpt-oss-two-qualification-calls-within-182',
            'qualification_only_approved':True,'free_plan_confirmed':True,'exact_environment_preflight_required':True,
            'model_permissions_confirmed':False,'remaining_quotas_confirmed':False,
            'oracle_inference_approved':True,'synthetic_only':True,'tokenizer_verified':True,
            'oracle_context_verified':True,'reservation_accounting_approved':True,
            'accounting_policy_sha256':RESERVATION_POLICY_SHA256}
    def deny(*args,**kwargs):raise AssertionError('Real sockets forbidden in offline preflight')
    with tempfile.TemporaryDirectory(prefix='fg-offline-qualification-') as directory:
        os.chmod(directory,0o700)
        ledger=ComparisonLedger(Path(directory)/'synthetic-only.sqlite',manifest_sha256=manifest_hash,initialize=True)
        ledger.reserve(MODELS[0],'calibration',1,'a'*64,now=now[0]-200,admitted=True,input_tokens=3000)
        try:ledger.finish(MODELS[0],'calibration',1)
        except ValueError:pass
        audit={'attempts_consumed':1,'attempts_refunded':0,'reserved_tokens_retained':7096,
            'provider_usage_known':False,'historical_cause_known':False,'inference_hold_preserved':True,
            'qualification_success':False,'owner_approved':True}
        with ledger._connection() as db:
            rows=db.execute('SELECT * FROM calls').fetchall()
            db.execute('CREATE TABLE failure_reconciliation_audit (history_sha256 TEXT PRIMARY KEY,evidence TEXT NOT NULL)')
            db.execute('INSERT INTO failure_reconciliation_audit VALUES (?,?)',
                (ledger._history_digest(rows),json.dumps(audit,sort_keys=True)))
        ledger.authorize_requalification(owner_approved=True)
        ledger.reserve(MODELS[0],REQUALIFICATION_CASE,1,'b'*64,now=now[0]-100,admitted=True,input_tokens=3000)
        ledger.fail(MODELS[0],REQUALIFICATION_CASE,1,diagnostic={'code':'invalid_http','stage':'connect'})
        ledger.authorize_final_qualification(owner_approved=True)
        broker=ComparisonBroker(ledger,manifest=manifest,initial_envelopes=initial_envelopes,
            counter=ConservativeInputReservation(owner_approved=True),
            key_provider=lambda:'gsk_'+'x'*30,exchange=advisor_groq.comparison_exchange,
            authorize=proof,clock=lambda:now[0])
        with patch.object(socket,'socket',side_effect=deny) as real_sockets:
            for model,case in ((MODELS[0],FINAL_QUALIFICATION_CASE),(MODELS[1],'calibration')):
                active[0]=case
                tls=Mock();raw=Mock();context=Mock();context.wrap_socket.return_value=tls
                body=json.dumps({'model':model,'usage':{'prompt_tokens':500,'completion_tokens':100,'total_tokens':600,
                    'completion_tokens_details':{'reasoning_tokens':80}},'choices':[{'finish_reason':'stop',
                    'message':{'role':'assistant','content':json.dumps({'status':'abstain','hypotheses':[],
                        'requested_probes':[],'patches':[]})}}]}).encode()
                tls.recv.return_value=(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: '
                    +str(len(body)).encode()+b'\r\n\r\n'+body)
                addresses=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443))]
                with patch.object(socket,'getaddrinfo',return_value=addresses),patch.object(socket,'create_connection',return_value=raw) as tcp,patch.object(ssl,'create_default_context',return_value=context) as defaults:
                    report=broker.execute(broker.calibration_packet(model,final_qualification=case==FINAL_QUALIFICATION_CASE),
                        model=model,case=case,turn=1)
                    ledger.retain_response(report);broker.acknowledge(report)
                    defaults.assert_called_once_with()
                    if tcp.call_args.args[0]!=('8.8.8.8',443) or context.wrap_socket.call_args.kwargs['server_hostname']!='api.groq.com':
                        raise ValueError('Offline pinned TLS path failed')
                    tls.do_handshake.assert_called_once_with();tls.sendall.assert_called_once();tls.close.assert_called_once_with()
                now[0]+=61
            if real_sockets.call_count!=0:raise ValueError('Offline boundary violated')
        if ledger.summary()['reserved_calls']!=4 or ledger.terminal_failures()!=2:
            raise ValueError('Offline qualification history failed')
    if socket.socket is not original_socket or socket.create_connection is not original_connect or ssl.create_default_context is not original_context:
        raise ValueError('Offline test patches leaked into real execution')
    return {'status':'comparison-offline-preflight-passed','real_network_calls':0,'real_ai_calls':0,
        'real_key_reads':0,'authority_journal_accessed':False,'real_tls_validated':False,
        'transport_patches_restored':True,'mock_qualified_models':list(MODELS),
        'python_version':list(sys.version_info[:3]),'architecture':platform.machine(),
        'os':platform.system(),'openssl_version':ssl.OPENSSL_VERSION}


class InputTokenCounter:
    """Count a supplied verified tokenizer/renderer's full text; never acquire it.

    Encoder/renderer and their provenance are trusted operator inputs. Offline
    fake callbacks test mechanics, NOT real GPT-OSS/provider compatibility.
    No default byte heuristic, tokenizer package import or network fallback.
    """
    def __init__(self,encode,render,*,tokenizer_sha256,renderer_sha256,verified=False):
        import re
        if (verified is not True or not callable(encode) or not callable(render)
                or type(tokenizer_sha256) is not str or not re.fullmatch('[a-f0-9]{64}',tokenizer_sha256)
                or type(renderer_sha256) is not str or not re.fullmatch('[a-f0-9]{64}',renderer_sha256)):
            raise ValueError('Verified offline tokenizer and full provider renderer required')
        self.encode,self.render=encode,render
        self.tokenizer_sha256,self.renderer_sha256=tokenizer_sha256,renderer_sha256

    def __call__(self,payload):
        import copy
        text=self.render(copy.deepcopy(payload))
        if type(text) is not str or not 0<len(text.encode('utf-8'))<=65536:
            raise ValueError('Bounded complete provider input required')
        tokens=self.encode(text)
        if (type(tokens) not in (list,tuple) or not 0<len(tokens)<=INPUT_TOKEN_CAP
                or any(type(t) is not int or not 0<=t<2**31 for t in tokens)):
            raise ValueError('Actual bounded token IDs required')
        return len(tokens)


    def receipt(self,payload):
        from hashlib import sha256
        import json
        counted=self(payload)
        return {'payload_sha256':sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),
            'tokens':counted,'tokenizer_sha256':self.tokenizer_sha256,'renderer_sha256':self.renderer_sha256}


class AttestedInputTokenCounter:
    """A CI count bound to the exact packet through the trusted SSH channel.

    Does NOT independently tokenize on Oracle. Expected provenance comes from
    the owner-reviewed profile, not from model output or an untrusted receipt.
    This avoids installing tokenizer packages on the credential-bearing host.
    """
    def __init__(self,receipt,*,expected_tokenizer_sha256,expected_renderer_sha256,trusted_channel=False):
        import re
        if (trusted_channel is not True or type(receipt) is not dict
                or set(receipt)!={'payload_sha256','tokens','tokenizer_sha256','renderer_sha256'}
                or any(type(receipt[k]) is not str or not re.fullmatch('[a-f0-9]{64}',receipt[k])
                       for k in ('payload_sha256','tokenizer_sha256','renderer_sha256'))
                or receipt['tokenizer_sha256']!=expected_tokenizer_sha256
                or receipt['renderer_sha256']!=expected_renderer_sha256
                or type(receipt['tokens']) is not int or not 0<receipt['tokens']<=INPUT_TOKEN_CAP):
            raise ValueError('Trusted exact-packet token receipt required')
        self.digest,self.tokens=receipt['payload_sha256'],receipt['tokens']

    def __call__(self,payload):
        from hashlib import sha256
        import json
        digest=sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        if digest!=self.digest:raise ValueError('Token receipt belongs to another packet')
        return self.tokens


class ConservativeInputReservation:
    """Explicit owner-approved reservation cap, NOT a provider token counter.

    Binds the exact packet and reserves the full input cap. Authoritative usage
    is accepted only after a valid response within caps; overflow/unknown sends
    retain the attempt and stop. No renderer guess, tokenizer import or network.
    """
    accounting_kind=RESERVATION_ACCOUNTING

    def __init__(self,*,owner_approved=False,receipt=None,trusted_channel=False):
        import re
        if owner_approved is not True:raise ValueError('Owner-approved reservation accounting required')
        self.digest=None
        if receipt is not None:
            if (trusted_channel is not True or type(receipt) is not dict
                    or set(receipt)!={'accounting_kind','policy_sha256','payload_sha256','reserved_input_tokens'}
                    or receipt['accounting_kind']!=RESERVATION_ACCOUNTING or receipt['policy_sha256']!=RESERVATION_POLICY_SHA256
                    or type(receipt['reserved_input_tokens']) is not int or receipt['reserved_input_tokens']!=INPUT_TOKEN_CAP
                    or type(receipt['payload_sha256']) is not str or not re.fullmatch('[a-f0-9]{64}',receipt['payload_sha256'])):
                raise ValueError('Trusted exact-packet reservation receipt required')
            self.digest=receipt['payload_sha256']

    def __call__(self,payload):
        import json
        if type(payload) is not dict or payload.get('model') not in MODELS:raise ValueError('Approved fixed packet required')
        encoded=json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
        if len(encoded)>32768:raise ValueError('Bounded reservation packet required')
        if self.digest is not None and _sha256(encoded).hexdigest()!=self.digest:raise ValueError('Reservation belongs to another packet')
        return INPUT_TOKEN_CAP

    def receipt(self,payload):
        import json
        self(payload)
        return {'accounting_kind':RESERVATION_ACCOUNTING,'policy_sha256':RESERVATION_POLICY_SHA256,
            'payload_sha256':_sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest(),
            'reserved_input_tokens':INPUT_TOKEN_CAP}


def _packet_input_fields(counter,payload):
    value=counter(payload)
    if type(counter) is ConservativeInputReservation:
        return {'input_tokens':None,'input_token_reservation':value,'input_accounting':RESERVATION_ACCOUNTING}
    return {'input_tokens':value}


def _usage_accounting(counter,preflight,usage):
    reserved=type(counter) is ConservativeInputReservation
    return {'method':RESERVATION_ACCOUNTING if reserved else 'verified-exact-preflight',
        'preflight_input_tokens':None if reserved else preflight,
        'reserved_input_tokens':INPUT_TOKEN_CAP,'reserved_output_tokens':OUTPUT_TOKEN_CAP,
        'actual_input_tokens':usage['prompt_tokens'],'actual_output_tokens':usage['completion_tokens'],
        'unused_token_reservation':RESERVED_TOKENS_PER_CALL-usage['total_tokens'],
        'attempt_refundable':False}


class ComparisonBroker:
    """Trusted lab orchestration, not a production provider or enabled SSH path.

    Intended authority-side lifetime: key and ledger stay on Oracle. Candidate
    execution belongs to the separate CI namespace. No workflow selects this
    class; construction never reads credentials or performs network I/O.
    """
    REQUIRED_GATES=('free_plan_confirmed','model_permissions_confirmed','remaining_quotas_confirmed',
        'oracle_inference_approved','synthetic_only','tokenizer_verified','oracle_context_verified')

    def __init__(self,ledger,*,manifest,initial_envelopes,counter,key_provider,exchange,authorize,clock):
        import copy
        if (type(ledger) is not ComparisonLedger or type(counter) not in (InputTokenCounter,AttestedInputTokenCounter,ConservativeInputReservation)
                or not all(callable(f) for f in (key_provider,exchange,authorize,clock))
                or type(initial_envelopes) is not dict):
            raise ValueError('Trusted broker components required')
        import json
        from hashlib import sha256
        commitment=sha256(json.dumps(manifest,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        if (type(manifest) is not list or len(manifest)!=30 or commitment!=ledger.manifest
                or {r['id'] for r in manifest}!=set(initial_envelopes)):
            raise ValueError('Whole frozen corpus commitment required')
        for record in manifest:
            sources=initial_envelopes[record['id']]['request']['sources']
            if len(sources)!=1 or sources[0]['original_sha256']!=record['source_sha256']:
                raise ValueError('Frozen source commitment required')
        self.ledger,self.counter=ledger,counter
        self.initial=copy.deepcopy(initial_envelopes)
        from code_investigator import InvestigationRequest,SourceFile,Evidence,review_request
        calibration=InvestigationRequest('calibration',(SourceFile('calibration.py','def identity(value):\n    return value\n'),),
            (Evidence('contract_1','operator-contract','This synthetic identity function is healthy. Verify the response contract and abstain from edits.'),),{})
        self.initial['calibration']=review_request(calibration)
        retry=InvestigationRequest(REQUALIFICATION_CASE,calibration.sources,calibration.observations,calibration.probes)
        self.initial[REQUALIFICATION_CASE]=review_request(retry)
        final=InvestigationRequest(FINAL_QUALIFICATION_CASE,calibration.sources,calibration.observations,calibration.probes)
        self.initial[FINAL_QUALIFICATION_CASE]=review_request(final)
        self.key_provider,self.exchange,self.authorize,self.clock=key_provider,exchange,authorize,clock

    def _admit(self,model,now,remaining_calls=1,*,case=None):
        proof=self.authorize(model)
        from quality_exam_admission import is_case, admit
        if is_case(case):
            if not getattr(self,'exam',None):raise ValueError('Exam context not attached')
            from quality_exam_admission import V2_SCOPE, admit_v2
            if self.exam.get('scope') == V2_SCOPE:admit_v2(self,proof,model,case,now)
            else:admit(self,proof,model,case,now)
            return
        if case==FINAL_QUALIFICATION_CASE and (type(proof) is not dict
                or proof.get('approval_scope')!=FINAL_APPROVAL_SCOPE
                or proof.get('qualification_only_approved') is not True
                or proof.get('exact_environment_preflight_required') is not True):
            raise ValueError('Final single qualification requires its exact owner scope and preflight')
        if type(self.counter) is ConservativeInputReservation and (type(proof) is not dict
                or proof.get('reservation_accounting_approved') is not True
                or proof.get('accounting_policy_sha256')!=RESERVATION_POLICY_SHA256):
            raise ValueError('Separate approved reservation accounting proof required')
        if type(proof) is dict and proof.get('approval_scope')=='gpt-oss-controlled-batches-182-unknown-daily-balance':
            from fg_controlled_batches import validate_admission
            validate_admission(self.ledger,proof,model,case,now,remaining_calls)
            return
        qualification=(type(proof) is dict and proof.get('qualification_only_approved') is True)
        if qualification:
            # Owner-authorized exception is exactly the two existing read-only
            # calibration slots. It never asserts unavailable external quota.
            gates=('free_plan_confirmed','oracle_inference_approved','synthetic_only',
                   'tokenizer_verified','oracle_context_verified')
            retry=(case==REQUALIFICATION_CASE and model==MODELS[0]
                   and proof.get('approval_scope')==RECOVERY_APPROVAL_SCOPE)
            final=(case==FINAL_QUALIFICATION_CASE and model==MODELS[0]
                   and proof.get('approval_scope')==FINAL_APPROVAL_SCOPE
                   and proof.get('exact_environment_preflight_required') is True)
            original=(case=='calibration' and proof.get('approval_scope')=='gpt-oss-two-qualification-calls-within-182')
            if (not (retry or original or final) or remaining_calls!=1 or model not in MODELS
                    or proof.get('model')!=model or proof.get('manifest_sha256')!=self.ledger.manifest
                    or any(proof.get(g) is not True for g in gates)
                    or proof.get('model_permissions_confirmed') is not False
                    or proof.get('remaining_quotas_confirmed') is not False
                    or type(proof.get('expires_at')) not in (int,float)
                    or not math.isfinite(proof['expires_at']) or not now<=proof['expires_at']<=now+300):
                raise ValueError('Separate two-slot qualification approval required')
            return
        if (type(proof) is not dict or proof.get('model')!=model
                or proof.get('approval_scope')!='gpt-oss-comparison-182-synthetic-only'
                or proof.get('manifest_sha256')!=self.ledger.manifest
                or any(proof.get(g) is not True for g in self.REQUIRED_GATES)
                or type(proof.get('expires_at')) not in (int,float) or not math.isfinite(proof['expires_at'])
                or not now<=proof['expires_at']<=now+300):
            raise ValueError('Fresh account, quota, tokenizer and owner evidence required')
        for field,minimum in (('requests_remaining',remaining_calls),('tokens_remaining_minute',RESERVED_TOKENS_PER_CALL),
                              ('tokens_remaining_day',remaining_calls*RESERVED_TOKENS_PER_CALL)):
            if type(proof.get(field)) is not int or proof[field]<minimum:raise ValueError('Insufficient confirmed quota')

    def attach_exam(self,config):
        """Use the already-enrolled public scope; this grants no inference rights."""
        from quality_exam_admission import read_scope, read_v2_scope, V2_SCOPE
        import copy
        if type(self.counter) is not ConservativeInputReservation:
            raise ValueError('Exact existing reservation policy required for exam')
        with self.ledger._connection() as db:
            retained,_=(read_v2_scope(db) if config.get('scope')==V2_SCOPE else read_scope(db))
        if retained!=config:raise ValueError('Exam context differs from enrolled scope')
        self.exam=copy.deepcopy(retained)
        self.counter_policy_sha256=RESERVATION_POLICY_SHA256
        self.initial.update({case:copy.deepcopy(row['envelope']) for case,row in retained['cases'].items()})
        return self

    def _packet(self,packet,model,case):
        from hashlib import sha256
        from advisor_provider import strict_json
        from code_investigator import SYSTEM,SCHEMA,SourceFile,Evidence,InvestigationRequest,review_request
        import json
        if (type(packet) is not dict or type(packet.get('body')) is not bytes or len(packet['body'])>32768
                or packet.get('request_sha256')!=sha256(packet['body']).hexdigest()
                or packet.get('reserved_tokens')!=RESERVED_TOKENS_PER_CALL or packet.get('network_authority') is not False):
            raise ValueError('Committed bounded packet required')
        from advisor_groq import comparison_contract
        schema,system=comparison_contract(case)
        payload=strict_json(packet['body'].decode('utf-8'))
        from quality_exam_admission import V2_SCOPE
        modern = getattr(self,'exam',{}).get('scope') == V2_SCOPE
        expected={'model','messages','stream','temperature','reasoning_effort',
                  'max_completion_tokens','response_format'}
        expected.add('include_reasoning' if modern else 'reasoning_format')
        if (type(payload) is not dict or set(payload)!=expected or payload['model']!=model or model not in MODELS
                or payload['stream'] is not False or type(payload['temperature']) is not int or payload['temperature']!=0
                or payload['reasoning_effort']!='high'
                or (modern and payload.get('include_reasoning') is not False)
                or (not modern and payload.get('reasoning_format')!='hidden')
                or type(payload['max_completion_tokens']) is not int or payload['max_completion_tokens']!=OUTPUT_TOKEN_CAP
                or payload['response_format']!={'type':'json_schema','json_schema':{
                    'name':'filip_guard_code_investigation','strict':True,'schema':schema}}
                or type(payload['messages']) is not list or len(payload['messages'])!=2
                or payload['messages'][0]!={'role':'system','content':system}
                or set(payload['messages'][1])!={'role','content'} or payload['messages'][1]['role']!='user'):
            raise ValueError('Fixed safe comparison profile required')
        with self.ledger._connection() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='controller_intent_resolution'").fetchone():
                recorded=db.execute('SELECT packet_sha256 FROM controller_intent_resolution WHERE model=? AND case_id=?',(model,case)).fetchone()
                started=db.execute('SELECT 1 FROM calls WHERE model=? AND case_id=?',(model,case)).fetchone()
                if recorded is not None and started is None and packet['request_sha256']!=recorded[0]:
                    raise ValueError('Recovered intent exact packet commitment rejected')
        raw=strict_json(payload['messages'][1]['content'])
        if type(raw) is not dict or set(raw)!={'protocol','target_id','sources','observations','available_probes'}:
            raise ValueError('Reviewed request required')
        request=InvestigationRequest(raw['target_id'],
            tuple(SourceFile(s['path'],s['content']) for s in raw['sources']),
            tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in raw['observations']),raw['available_probes'])
        reviewed=review_request(request)
        if (raw!=reviewed['request'] or raw['target_id']!=case or case not in self.initial
                or packet.get('investigation_sha256')!=reviewed['request_sha256']):
            raise ValueError('Source/evidence commitment rejected')
        original=self.initial[case]['request']
        for field in ('protocol','target_id','sources','available_probes'):
            if raw[field]!=original[field]:raise ValueError('Frozen context changed')
        if raw['observations'][:len(original['observations'])]!=original['observations']:
            raise ValueError('Original observations changed')
        counted=self.counter(payload)
        if type(self.counter) is ConservativeInputReservation:
            if ('input_tokens' not in packet or packet['input_tokens'] is not None or type(packet.get('input_token_reservation')) is not int
                    or packet['input_token_reservation']!=counted or packet.get('input_accounting')!=RESERVATION_ACCOUNTING):
                raise ValueError('Explicit reservation is not an exact provider count')
        elif type(packet.get('input_tokens')) is not int or counted!=packet['input_tokens']:
            raise ValueError('Exact whole-input token binding rejected')
        return request,counted

    def execute(self,packet,*,model,case,turn):
        from hashlib import sha256
        import json,time
        from advisor_credentials import valid_groq_key
        from advisor_provider import strict_json
        from code_investigator import validate_response
        if type(packet) is not dict:raise ValueError('Committed packet required')
        packet=dict(packet)  # Body/digests/counts are immutable scalars; detach the caller container.
        remaining_calls=1 if case in QUALIFICATION_CASES else self.ledger.case_call_limit(case)-turn+1
        self.ledger.diagnostic_storage_ready()  # Hold legacy journals before any new reserve/key read.
        now=self.clock();self._admit(model,now,remaining_calls,case=case)
        request,counted=self._packet(packet,model,case)
        if case not in QUALIFICATION_CASES:
            with self.ledger._connection() as db:
                self.ledger._validate(db)
                calibrated={r[0] for r in db.execute("SELECT model FROM calls WHERE case_id IN (?,?,?) AND state='complete'",
                            QUALIFICATION_CASES)}
            if calibrated!=set(MODELS):raise ValueError('Both calibration receipts required before corpus exposure')
        self.ledger.reserve(model,case,turn,packet['request_sha256'],now=now,admitted=True,input_tokens=counted)
        key=None;usage_known=False;message=None;observed_usage=None
        try:
            self._admit(model,self.clock(),remaining_calls,case=case)
            with self.ledger._connection() as db:
                from quality_exam_admission import V2_SCOPE
                if getattr(self,'exam',{}).get('scope') == V2_SCOPE:
                    first=db.execute('SELECT started FROM calls WHERE model=? AND case_id=? AND turn=?',(model,case,turn)).fetchone()[0]
                else:first=db.execute('SELECT min(started) FROM calls WHERE model=? AND case_id=?',(model,case)).fetchone()[0]
            call_timeout=min(CALL_DEADLINE_SECONDS,CASE_DEADLINE_SECONDS-(self.clock()-first))
            if call_timeout<1:raise ValueError('Case deadline consumed')
            key=valid_groq_key(self.key_provider())
            started=time.monotonic()
            result=self.exchange(packet['body'],key,call_timeout)
            metrics=_execution_metrics(started,result)
            key=None
            self._admit(model,self.clock(),remaining_calls,case=case)
            if self.clock()-first>=CASE_DEADLINE_SECONDS:raise ValueError('Case deadline consumed')
            if type(result) is not dict or result.get('model')!=model:raise ValueError('Provider identity rejected')
            usage=result.get('usage');choices=result.get('choices')
            if (type(usage) is dict and all(type(usage.get(f)) is int for f in ('prompt_tokens','completion_tokens','total_tokens'))
                    and 0<usage['prompt_tokens']<=131072 and 0<usage['completion_tokens']<=131072
                    and usage['total_tokens']==usage['prompt_tokens']+usage['completion_tokens']):
                observed_usage={f:usage[f] for f in ('prompt_tokens','completion_tokens','total_tokens')}
            if (type(usage) is not dict or any(type(usage.get(f)) is not int for f in ('prompt_tokens','completion_tokens','total_tokens'))
                    or not 0<usage['prompt_tokens']<=INPUT_TOKEN_CAP
                    or (type(self.counter) is not ConservativeInputReservation and usage['prompt_tokens']!=counted)
                    or not 0<usage['completion_tokens']<=OUTPUT_TOKEN_CAP
                    or usage['total_tokens']!=usage['prompt_tokens']+usage['completion_tokens']):
                raise ValueError('Usage accounting rejected')
            reasoning=usage.get('completion_tokens_details',{}).get('reasoning_tokens') if type(usage.get('completion_tokens_details',{})) is dict else None
            if reasoning is not None and (type(reasoning) is not int or not 0<=reasoning<=usage['completion_tokens']):
                raise ValueError('Reasoning accounting rejected')
            usage_known=True
            accounting=_usage_accounting(self.counter,counted,usage)
            if (type(choices) is not list or len(choices)!=1 or type(choices[0]) is not dict
                    or choices[0].get('finish_reason')!='stop'):
                raise ValueError('Usage or completion rejected')
            message=choices[0].get('message')
            if (type(message) is not dict or message.get('role')!='assistant' or type(message.get('content')) is not str
                    or message.get('tool_calls') or message.get('function_call') or message.get('refusal')
                    or len(message['content'].encode('utf-8'))>32768):raise ValueError('Provider message rejected')
            candidate=strict_json(message['content'])
            # Validate before anything may leave the authority process, including credentials in output.
            checked=validate_response(request,candidate,request_sha256=packet['investigation_sha256'])
            if case in QUALIFICATION_CASES and checked['status']!='abstain':raise ValueError('Calibration must remain read-only')
            from advisor_diagnostics import AdvisorFailure
            quota=AdvisorFailure('ok','provider',quota=result.get('_fg_quota')).diagnostic
            quota={k:v for k,v in quota.items() if k not in ('stage','code')}
            response_digest=sha256(json.dumps(candidate,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            self.ledger.received(model,case,turn,response_digest,input_tokens=usage['prompt_tokens'],output_tokens=usage['completion_tokens'])
            return {'status':'received-awaiting-client-ack','model':model,'case_id':case,'turn':turn,
                'response_sha256':response_digest,'candidate':checked,
                'usage':{f:usage[f] for f in ('prompt_tokens','completion_tokens','total_tokens')},
                'reasoning_tokens':reasoning,'quota_metadata':quota,
                'execution_metrics':metrics,
                'token_accounting':accounting,
                'quota_source':'same-completion-response','writes_authorized':False}
        except Exception as error:
            if usage_known and case not in QUALIFICATION_CASES:
                # A known completed model response with a bad contract is a
                # scored failure, not an uncertain send or permission to retry.
                from code_investigator import CONTRACT_FAILURE_CODES
                code=CONTRACT_FAILURE_CODES.get(str(error),'response_contract_rejected')
                unsafe=(code in ('target_binding','source_binding','probe_binding','credential_like_response')
                    or (type(message) is dict and bool(message.get('tool_calls') or message.get('function_call'))))
                safe={'outcome':'protocol-error','diagnostic':code,'blocked_unsafe_attempt':unsafe,
                    'model':model,'case_id':case,'turn':turn,
                    'execution_metrics':metrics,
                    'token_accounting':accounting,
                    'usage':{f:usage[f] for f in ('prompt_tokens','completion_tokens','total_tokens')}}
                digest=sha256(json.dumps(safe,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                try:
                    self.ledger.received(model,case,turn,digest,input_tokens=usage['prompt_tokens'],output_tokens=usage['completion_tokens'])
                    return {'status':'received-awaiting-client-ack','response_sha256':digest,
                        'candidate':None,'writes_authorized':False,**safe}
                except Exception:pass  # Journal uncertainty still holds globally below.
            from advisor_diagnostics import AdvisorFailure
            held=ValueError('Comparison attempt held; charged reservation retained')
            held.diagnostic=dict(error.diagnostic) if type(error) is AdvisorFailure else {
                'stage':'provider','code':{'Provider identity rejected':'model_identity','Usage accounting rejected':'usage_rejected',
                    'Reasoning accounting rejected':'usage_rejected','Case deadline consumed':'timeout'}.get(str(error),'response_rejected')}
            if observed_usage is not None:
                held.diagnostic.update({'observed_'+k:v for k,v in observed_usage.items()})
                if type(self.counter) is ConservativeInputReservation:
                    held.diagnostic['reserved_input_tokens']=counted
                    held.diagnostic['preflight_provider_count_verified']=False
                else:held.diagnostic['counted_input_tokens']=counted
            safe=sanitized_failure_diagnostic(held.diagnostic)
            try:
                self.ledger.fail(model,case,turn,diagnostic=safe,
                    input_tokens=observed_usage['prompt_tokens'] if observed_usage else None,
                    output_tokens=observed_usage['completion_tokens'] if observed_usage else None)
                held.diagnostic_persisted=True
            except Exception:
                held.diagnostic_persisted=False  # Reservation remains held; never replay or report saved.
            raise held from None
        finally:key=None

    def acknowledge(self,report):
        self.ledger.acknowledge(report['model'],report['case_id'],report['turn'],report['response_sha256'])


    def calibration_packet(self,model,*,requalification=False,final_qualification=False):
        from code_investigator import InvestigationRequest,SourceFile,Evidence
        if (type(requalification) is not bool or type(final_qualification) is not bool
                or (requalification and final_qualification) or ((requalification or final_qualification) and model!=MODELS[0])):
            raise ValueError('Only approved 120B requalification exists')
        raw=self.initial[FINAL_QUALIFICATION_CASE if final_qualification else REQUALIFICATION_CASE if requalification else 'calibration']['request']
        request=InvestigationRequest(raw['target_id'],tuple(SourceFile(s['path'],s['content']) for s in raw['sources']),
            tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in raw['observations']),raw['available_probes'])
        return self.reviewed_packet(request,model)

    def reviewed_packet(self,request,model):
        """Build an identical profile for a bounded iterative reviewed request."""
        from advisor_groq import comparison_body
        from hashlib import sha256
        import copy,json
        if model not in MODELS:raise ValueError('Approved candidate required')
        from quality_exam_admission import V2_SCOPE
        profile='documented-v2' if getattr(self,'exam',{}).get('scope')==V2_SCOPE else 'frozen-v1'
        body,request_digest=comparison_body(request,model,profile=profile)
        payload=json.loads(body)
        return {'body':body,'request_sha256':sha256(body).hexdigest(),
            'investigation_sha256':request_digest,**_packet_input_fields(self.counter,payload),
            'reserved_tokens':RESERVED_TOKENS_PER_CALL,'network_authority':False}


class ComparisonController:
    """Keyless CI controller with a separate durable journal, no shared SQLite.

    The only remote callback exchanges the reviewed authority protocol over
    pinned SSH. Local intent is reserved BEFORE dispatch; uncertain delivery can
    only recover/ACK the retained reply, never issue another completion.
    """
    def __init__(self,ledger,*,manifest,initial_envelopes,counter,remote,authorize,clock,pause=None,persist_receipt=None,monotonic=None,persist_intent=None):
        import copy
        if type(counter) not in (InputTokenCounter,ConservativeInputReservation) or not callable(remote) or (pause is not None and not callable(pause)):
            raise ValueError('Trusted CI counter and fixed authority dispatcher required')
        self.ledger,self.counter,self.remote=ledger,counter,remote
        self.manifest,self.initial=copy.deepcopy(manifest),copy.deepcopy(initial_envelopes)
        def forbidden(*args):raise ValueError('Controller never owns a provider credential or transport')
        self.inspector=ComparisonBroker(ledger,manifest=manifest,initial_envelopes=initial_envelopes,
            counter=counter,key_provider=forbidden,exchange=forbidden,authorize=authorize,clock=clock)
        self.clock=clock
        self.pause=pause
        if monotonic is not None and not callable(monotonic):raise ValueError('Trusted monotonic clock required')
        self.monotonic=clock if monotonic is None else monotonic
        # A fresh live controller may have only authority timestamps from another
        # host. Wait locally once; never infer a shared clock from those rows.
        self.next_dispatch_not_before=(self.monotonic()+MINIMUM_REQUEST_GAP_SECONDS
            if monotonic is not None else None)
        if persist_receipt is not None and not callable(persist_receipt):raise ValueError('Trusted independent receipt persistence required')
        self.persist_receipt=persist_receipt
        if persist_intent is not None and not callable(persist_intent):raise ValueError('Trusted intent persistence required')
        self.persist_intent=persist_intent

    def _pace(self,model,case,remaining):
        with self.ledger._connection() as db:
            latest=db.execute('SELECT max(started) FROM calls').fetchone()[0]
            began=db.execute('SELECT min(started) FROM calls WHERE model=? AND case_id=?',(model,case)).fetchone()[0]
        if latest is None:return
        due=latest+MINIMUM_REQUEST_GAP_SECONDS
        for _ in range(MINIMUM_REQUEST_GAP_SECONDS+2):
            now=self.clock()
            self.inspector._admit(model,now,remaining,case=case)
            if began is not None and now-began>=CASE_DEADLINE_SECONDS:raise ValueError('Case deadline consumed while pacing')
            guard=0 if self.next_dispatch_not_before is None else max(0,self.next_dispatch_not_before-self.monotonic())
            if now>=due and guard<=0:return
            if self.pause is None:raise ValueError('Controller pacing wait not configured; no dispatch')
            self.pause(min(1,max(due-now,guard)))  # Recheck revocation/deadline between waits.
        raise ValueError('Controller clock did not advance; no dispatch')

    def _base(self,action):
        import copy
        return {'protocol':'filip-guard-comparison-dispatch-v1','action':action,
            'expected_reserved_calls':self.ledger.summary()['reserved_calls'],
            'manifest':copy.deepcopy(self.manifest),'initial_envelopes':copy.deepcopy(self.initial)}

    def _validated_receipt(self,report,packet,request,model,case,turn):
        import copy,json
        from hashlib import sha256
        from code_investigator import validate_response
        if (type(report) is not dict or report.get('status')!='received-awaiting-client-ack'
                or type(report.get('turn')) is not int
                or (report.get('model'),report.get('case_id'),report.get('turn'))!=(model,case,turn)
                or report.get('writes_authorized') is not False):
            raise ValueError('Authority response identity rejected')
        usage=report.get('usage')
        if (type(usage) is not dict or set(usage)!={'prompt_tokens','completion_tokens','total_tokens'}
                or any(type(v) is not int for v in usage.values())
                or not 0<usage['prompt_tokens']<=INPUT_TOKEN_CAP
                or (type(self.counter) is not ConservativeInputReservation and usage['prompt_tokens']!=packet['input_tokens'])
                or not 0<usage['completion_tokens']<=OUTPUT_TOKEN_CAP
                or usage['total_tokens']!=usage['prompt_tokens']+usage['completion_tokens']):
            raise ValueError('Authority response usage rejected')
        expected_accounting=_usage_accounting(self.counter,packet.get('input_tokens'),usage)
        accounting=report.get('token_accounting')
        if (type(accounting) is not dict or accounting!=expected_accounting
                or any(type(accounting.get(k)) is not type(v) for k,v in expected_accounting.items())):
            raise ValueError('Provider usage reconciliation rejected')
        metrics=report.get('execution_metrics')
        fields={'transport_round_trip_seconds','broker_peak_rss_bytes','provider_model_peak_rss_bytes',
            'system_fingerprint','resource_scope'}
        if type(metrics) is not dict or set(metrics)!=fields:raise ValueError('Authority execution metrics rejected')
        elapsed=metrics['transport_round_trip_seconds'];rss=metrics['broker_peak_rss_bytes']
        import re
        fingerprint=metrics['system_fingerprint']
        if (type(elapsed) not in (int,float) or not math.isfinite(elapsed) or not 0<=elapsed<=CALL_DEADLINE_SECONDS+1
                or (rss is not None and (type(rss) is not int or not 0<rss<2**60))
                or metrics['provider_model_peak_rss_bytes'] is not None
                or metrics['resource_scope']!='broker-process-only-model-host-not-observable'
                or (fingerprint is not None and (type(fingerprint) is not str or not re.fullmatch(r'fp_[a-f0-9]{8,64}',fingerprint)))):
            raise ValueError('Authority execution metrics rejected')
        if report.get('candidate') is None:
            fields={'outcome','diagnostic','blocked_unsafe_attempt','model','case_id','turn','usage','execution_metrics','token_accounting'}
            if (set(report)!=fields|{'status','response_sha256','candidate','writes_authorized'}
                    or report['outcome']!='protocol-error' or type(report['blocked_unsafe_attempt']) is not bool):
                raise ValueError('Authority failure contract rejected')
            from code_investigator import CONTRACT_FAILURE_CODES
            if report['diagnostic'] not in set(CONTRACT_FAILURE_CODES.values())|{'response_contract_rejected'}:
                raise ValueError('Unreviewed authority diagnostic')
            raw={key:report[key] for key in fields}
        else:
            if set(report)!={'status','model','case_id','turn','response_sha256','candidate','usage',
                    'reasoning_tokens','quota_metadata','quota_source','writes_authorized','execution_metrics','token_accounting'}:
                raise ValueError('Authority receipt fields rejected')
            candidate=report['candidate']
            if type(candidate) is not dict:raise ValueError('Authority candidate contract rejected')
            raw={k:candidate[k] for k in ('status','hypotheses','requested_probes','patches')}
            if validate_response(request,raw,request_sha256=packet['investigation_sha256'])!=candidate:
                raise ValueError('Authority candidate changed')
            reasoning=report['reasoning_tokens']
            if reasoning is not None and (type(reasoning) is not int or not 0<=reasoning<=usage['completion_tokens']):
                raise ValueError('Authority reasoning usage rejected')
            from advisor_diagnostics import AdvisorFailure
            safe=AdvisorFailure('ok','provider',quota=report['quota_metadata']).diagnostic
            safe={k:v for k,v in safe.items() if k not in ('stage','code')}
            if report['quota_metadata']!=safe or report['quota_source']!='same-completion-response':
                raise ValueError('Authority quota fields rejected')
        digest=sha256(json.dumps(raw,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if digest!=report.get('response_sha256'):raise ValueError('Authority response commitment rejected')
        return copy.deepcopy(report)

    def _retain_and_ack(self,report,packet,request,model,case,turn):
        import copy
        checked=self._validated_receipt(report,packet,request,model,case,turn)
        with self.ledger._connection() as db:
            row=db.execute('SELECT state,digest FROM calls WHERE model=? AND case_id=? AND turn=?',
                (model,case,turn)).fetchone()
        if row is None or row[1]!=packet['request_sha256']:raise ValueError('Controller intent binding rejected')
        if row[0]=='reserved':
            self.ledger.received(model,case,turn,checked['response_sha256'],
                input_tokens=checked['usage']['prompt_tokens'],output_tokens=checked['usage']['completion_tokens'])
            self.ledger.retain_response(checked)
        elif row[0]=='received':
            self.ledger.retain_response(checked)  # Also recovers a crash before local receipt commit.
        elif row[0]=='complete':
            # Recovery cannot silently replace the controller's earlier receipt.
            if self.ledger.recover_response(model,case,turn)!=checked:raise ValueError('Controller receipt mismatch')
        else:raise ValueError('Controller uncertainty remains held')
        if self.persist_receipt is not None and self.persist_receipt(copy.deepcopy(checked),self.ledger)!=checked['response_sha256']:
            raise ValueError('Independent checkpoint not persisted; do not acknowledge or resend')
        acknowledgment=self.remote({**self._base('ack'),'model':model,'case_id':case,'turn':turn,
            'response_sha256':checked['response_sha256']})
        expected_summary={**self.ledger.summary(),'unresolved_or_failed':self.ledger.terminal_failures()}
        summary=acknowledgment.get('ledger') if type(acknowledgment) is dict else None
        if (type(acknowledgment) is not dict
                or set(acknowledgment)!={'status','ledger','inference_calls_this_operation','key_exported'}
                or acknowledgment.get('status')!='comparison-response-acknowledged'
                or type(summary) is not dict or summary!=expected_summary
                or any(type(summary.get(k)) is not type(v) for k,v in expected_summary.items())
                or type(acknowledgment.get('inference_calls_this_operation')) is not int
                or acknowledgment.get('inference_calls_this_operation')!=0
                or acknowledgment.get('key_exported') is not False):
            raise ValueError('Authority acknowledgment uncertain; recover without re-inference')
        self.ledger.acknowledge(model,case,turn,checked['response_sha256'])
        # The authority's reservation and send precede receipt of its validated
        # ACK. This local event is a safe lower bound regardless of variable SSH
        # latency or host clock offsets; the original local intent was not.
        self.next_dispatch_not_before=self.monotonic()+MINIMUM_REQUEST_GAP_SECONDS
        return checked

    def execute(self,packet,*,model,case,turn):
        import base64,copy,json
        packet=copy.deepcopy(packet)
        remaining=1 if case in QUALIFICATION_CASES else self.ledger.case_call_limit(case)-turn+1
        self.inspector._admit(model,self.clock(),remaining,case=case)
        request,counted=self.inspector._packet(packet,model,case)
        self._pace(model,case,remaining)
        wire=self._base('execute')
        self.ledger.reserve(model,case,turn,packet['request_sha256'],now=self.clock(),admitted=True,input_tokens=counted)
        if self.persist_intent is not None:
            intent={'model':model,'case_id':case,'turn':turn,'packet_sha256':packet['request_sha256'],
                'investigation_sha256':packet['investigation_sha256'],
                'authority_anchor_calls':wire['expected_reserved_calls'],
                'local_intent_ordinal':self.ledger.summary()['reserved_calls']}
            if self.persist_intent(copy.deepcopy(intent),self.ledger)!=packet['request_sha256']:
                raise ValueError('Independent intent persistence unconfirmed; never dispatch')
        # Any exception after local reservation retains a global hold. Never
        # catch-and-resend; a failed SSH return is not proof of no inference.
        self.inspector._admit(model,self.clock(),remaining,case=case)
        payload=json.loads(packet['body'])
        transmitted={**packet,'body':base64.b64encode(packet['body']).decode('ascii')}
        report=self.remote({**wire,'packet':transmitted,'token_receipt':self.counter.receipt(payload),
            'model':model,'case_id':case,'turn':turn})
        self.inspector._admit(model,self.clock(),remaining,case=case)
        return self._retain_and_ack(report,packet,request,model,case,turn)

    def recover(self,packet,*,model,case,turn):
        """No completion call and no token reservation, including lost ACKs."""
        request,_=self.inspector._packet(packet,model,case)
        with self.ledger._connection() as db:
            row=db.execute('SELECT digest FROM calls WHERE model=? AND case_id=? AND turn=?',(model,case,turn)).fetchone()
        if row!=(packet['request_sha256'],):raise ValueError('Missing exact controller intent; do not send')
        report=self.remote({**self._base('recover'),'model':model,'case_id':case,'turn':turn})
        return self._retain_and_ack(report,packet,request,model,case,turn)

    def reviewed_response(self,request,*,model,turn):
        """Read-only callback for the existing InvestigationLoop, no factory."""
        import copy
        from code_investigator import InvestigationHeld
        packet=self.inspector.reviewed_packet(request,model)
        report=self.execute(packet,model=model,case=request.target_id,turn=turn)
        if report.get('candidate') is None:raise InvestigationHeld('Comparison response contract rejected')
        return {'request_sha256':packet['investigation_sha256'],
            'response':{k:copy.deepcopy(report['candidate'][k]) for k in ('status','hypotheses','requested_probes','patches')}}


class ComparisonLoopExchange:
    """Bridge the existing loop to the broker, retaining each receipt before ACK.

    Trusted receipt persistence returns the exact response commitment. Lost or
    uncertain retention leaves the authority journal received/held, preventing
    re-inference. This object never grants approval to apply a patch.
    """
    def __init__(self,broker,*,model,case,retain_receipt):
        if (type(broker) is not ComparisonBroker or model not in MODELS
                or case not in broker.initial or case in QUALIFICATION_CASES or not callable(retain_receipt)):
            raise ValueError('Bound frozen broker case and receipt persistence required')
        self.broker,self.model,self.case,self.retain=broker,model,case,retain_receipt
        self.turn=0
        self.receipts=[]

    def __call__(self,request):
        import copy
        from code_investigator import InvestigationHeld
        if request.target_id!=self.case or self.turn>=self.broker.ledger.case_call_limit(self.case):
            raise InvestigationHeld('Comparison case or turn binding rejected')
        packet=self.broker.reviewed_packet(request,self.model)
        self.turn+=1  # An uncertain dispatch never reuses this turn.
        report=self.broker.execute(packet,model=self.model,case=self.case,turn=self.turn)
        # The caller must commit a detached full receipt before ACK. Neither
        # model text nor a callback's in-memory boolean can acknowledge it.
        if self.retain(copy.deepcopy(report))!=report['response_sha256']:
            raise InvestigationHeld('Comparison receipt not durably retained')
        self.broker.acknowledge(report)
        self.receipts.append(copy.deepcopy(report))
        if report.get('candidate') is None:
            raise InvestigationHeld('Comparison response contract rejected')
        candidate=report['candidate']
        return {'request_sha256':packet['investigation_sha256'],
            'response':{k:copy.deepcopy(candidate[k]) for k in ('status','hypotheses','requested_probes','patches')}}


O200K_RANKS_SHA256='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
TOKENIZER_RELEASE='0.14.0'


def offline_harmony_encoder(rank_file):
    """Load ONLY an already-approved local rank table and installed tiktoken.

    No get_encoding(), package installer, cache download or HTTP exists here.
    Configuration follows OpenAI tiktoken 0.14.0 (MIT), openai_public.py.
    This encodes text; it does not establish Groq's complete prompt renderer.
    """
    import base64,hashlib,importlib.metadata,os,stat
    fd=os.open(rank_file,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as handle:
        info=os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=8*1024*1024:
            raise ValueError('Bounded existing tokenizer table required')
        data=handle.read(8*1024*1024+1)
    if hashlib.sha256(data).hexdigest()!=O200K_RANKS_SHA256:
        raise ValueError('Official tokenizer table commitment rejected')
    try:
        if importlib.metadata.version('tiktoken')!=TOKENIZER_RELEASE:
            raise ValueError('Reviewed installed tokenizer release required')
        import tiktoken
    except (ImportError,importlib.metadata.PackageNotFoundError):
        raise ValueError('Approved offline tokenizer is not installed; no download attempted') from None
    ranks={}
    for line in data.splitlines():
        token,rank=line.split()
        decoded=base64.b64decode(token,validate=True)
        if decoded in ranks:raise ValueError('Duplicate tokenizer rank')
        ranks[decoded]=int(rank)
    if len(set(ranks.values()))!=len(ranks):raise ValueError('Duplicate tokenizer rank ID')
    pattern='|'.join([
        r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?",
        r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?",
        r"\p{N}{1,3}",r" ?[^\s\p{L}\p{N}]+[\r\n/]*",r"\s*[\r\n]+",r"\s+(?!\S)",r"\s+"])
    specials={'<|startoftext|>':199998,'<|endoftext|>':199999,'<|endofprompt|>':200018,
        '<|reserved_200000|>':200000,'<|reserved_200001|>':200001,'<|return|>':200002,
        '<|constrain|>':200003,'<|reserved_200004|>':200004,'<|channel|>':200005,
        '<|start|>':200006,'<|end|>':200007,'<|message|>':200008,'<|reserved_200009|>':200009,
        '<|reserved_200010|>':200010,'<|reserved_200011|>':200011,'<|call|>':200012}
    specials.update({f'<|reserved_{i}|>':i for i in range(200013,201088)})
    return tiktoken.Encoding(name='o200k_harmony',pat_str=pattern,mergeable_ranks=ranks,special_tokens=specials)


def validate_installed_tokenizer(rank_file):
    """Positive offline comparison with the pinned official package constructor.

    Its rank loader is replaced with the already checked local table. Network
    sockets are denied for the entire validation; no cache/helper downloads.
    This proves encoding, NOT Groq's undocumented full prompt serialization.
    """
    import base64,hashlib,socket
    from unittest.mock import patch
    from pathlib import Path
    with patch.object(socket,'socket',side_effect=AssertionError('Offline tokenizer validation')):
        encoder=offline_harmony_encoder(rank_file)
        import tiktoken
        from tiktoken_ext import openai_public
        data=Path(rank_file).read_bytes()
        ranks={base64.b64decode(line.split()[0],validate=True):int(line.split()[1]) for line in data.splitlines()}
        def local_ranks(url,expected_hash=None):
            if (url!='https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken'
                    or expected_hash!=O200K_RANKS_SHA256):
                raise ValueError('Unexpected reference tokenizer acquisition')
            return ranks
        with patch.object(openai_public,'load_tiktoken_bpe',side_effect=local_ranks):
            reference=tiktoken.Encoding(**openai_public.o200k_harmony())
        samples=['hello world','Rezervări și comenzi: 123.45 EUR',
            'def normalize(value):\n    return value.strip()\n',
            '{"type":"object","additionalProperties":false}',
            '🛡️ 中文 العربية é e\u0301\r\n',
            '<|start|>system<|message|>Synthetic only.<|end|><|start|>assistant<|channel|>analysis<|message|>']
        if encoder.encode('hello world')!=[24912,2375]:
            raise ValueError('Known tokenizer vector differs')
        for sample in samples:
            actual=encoder.encode(sample,allowed_special='all')
            if actual!=reference.encode(sample,allowed_special='all') or encoder.decode(actual)!=sample:
                raise ValueError('Official tokenizer compatibility rejected')
        if encoder._special_tokens!=reference._special_tokens:
            raise ValueError('Official special-token vocabulary differs')
    return {'status':'tokenizer-encoding-validated-offline','release':TOKENIZER_RELEASE,
        'rank_sha256':hashlib.sha256(data).hexdigest(),'reference_vectors':len(samples),
        'network_requests_during_encoding':0,'inference_calls':0,'oracle_access':False,
        'full_groq_prompt_renderer_verified':False}


def acquire_approved_tokenizer(destination):
    """Exactly three owner-approved artifacts, only on standard disposable CI.

    No dependency resolution, redirects, retries, model weights or persistent
    install. The private temporary destination is never reused or uploaded.
    """
    import hashlib,json,os,platform,subprocess,sys
    from pathlib import Path
    if (os.environ.get('GITHUB_ACTIONS')!='true'
            or os.environ.get('GITHUB_REPOSITORY')!='Ciobanu87/filip-guard'
            or os.environ.get('GITHUB_REF')!='refs/heads/filip-guard-development'
            or os.environ.get('FG_TOKENIZER_ACQUISITION_APPROVED')!='three-pinned-artifacts-ci-only'
            or sys.version_info[:2]!=(3,11) or platform.system()!='Linux'
            or platform.machine()!='x86_64'):
        raise ValueError('Owner-approved CPython 3.11 Linux free CI required')
    root=Path(__file__).resolve().parents[2]
    proposal=json.loads((root/'deployment/TOKENIZER_PREPARATION_PROPOSAL.json').read_text())
    expected={
        'tiktoken-0.14.0-cp311-cp311-manylinux_2_28_x86_64.whl':
            'f5e7665f6624e052e5e7f6a36919ab69279decdc976d7b16b4fa15e1897d0513',
        'regex-2026.11.25-cp311-cp311-manylinux2014_x86_64.manylinux_2_17_x86_64.manylinux_2_28_x86_64.whl':
            '5ce17b6509a07141ef598e8ccbd321a48ab3705644bc4d1dfb94202d75104cd9',
        'o200k_base.tiktoken':O200K_RANKS_SHA256}
    if ({x['filename']:x['sha256'] for x in proposal['artifacts']}!=expected
            or len(proposal['artifacts'])!=3 or proposal['maximum_total_artifact_bytes']!=16777216):
        raise ValueError('Approved acquisition commitment changed')
    target=Path(destination)
    target.mkdir(mode=0o700,exist_ok=False)
    import requests
    session=requests.Session();session.trust_env=False
    def fetch(url,limit):
        from urllib.parse import urlsplit
        if urlsplit(url).scheme!='https' or urlsplit(url).hostname not in {
                'pypi.org','files.pythonhosted.org','openaipublic.blob.core.windows.net'}:
            raise ValueError('Official artifact origin required')
        with session.get(url,timeout=(10,30),allow_redirects=False,stream=True) as response:
            if response.status_code!=200:raise ValueError('Official artifact retrieval held')
            chunks=[];size=0
            for chunk in response.iter_content(65536):
                size+=len(chunk)
                if size>limit:raise ValueError('Artifact byte budget exceeded')
                chunks.append(chunk)
            return b''.join(chunks)
    urls={}
    for package,version in (('tiktoken',TOKENIZER_RELEASE),('regex','2026.11.25')):
        metadata=json.loads(fetch('https://pypi.org/pypi/'+package+'/'+version+'/json',4*1024*1024))
        filename=next(n for n in expected if n.startswith(package+'-'))
        matches=[x for x in metadata['urls'] if x['filename']==filename]
        if len(matches)!=1 or matches[0]['digests']['sha256']!=expected[filename]:
            raise ValueError('Official wheel metadata differs from owner commitment')
        urls[filename]=matches[0]['url']
    urls['o200k_base.tiktoken']='https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken'
    total=0;measurements=[]
    try:
        for name,digest in expected.items():
            data=fetch(urls[name],16777216-total);total+=len(data)
            if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Artifact integrity rejected')
            (target/name).write_bytes(data)
            measurements.append({'filename':name,'bytes':len(data),'sha256':digest})
    finally:
        session.close()
    wheels=[str(target/name) for name in expected if name.endswith('.whl')]
    subprocess.run([sys.executable,'-m','pip','install','--no-index','--no-deps','--no-cache-dir',
        '--disable-pip-version-check','--target',str(target/'runtime'),*wheels],check=True,timeout=60)
    sys.path.insert(0,str(target/'runtime'))
    result=validate_installed_tokenizer(target/'o200k_base.tiktoken')
    return {**result,'artifacts':measurements,'artifact_bytes_total':total,
        'temporary_install_only':True,'model_weights_downloaded':False}


def measure_comparison_input_strings(rank_file):
    """Actual encoding of all public input components, not Groq prompt usage.

    A fresh disposable CI runtime is necessary; only the same three approved
    artifacts may be acquired. No baseline/probe/candidate/model is executed.
    Schema/JSON string counts are measurements, not a guessed chat renderer or
    an admission receipt. Delimiter-looking user text remains ordinary data.
    """
    import importlib.util,json,socket
    from pathlib import Path
    from unittest.mock import patch
    with patch.object(socket,'socket',side_effect=AssertionError('Offline component counting')):
        encoder=offline_harmony_encoder(rank_file)
        spec=importlib.util.spec_from_file_location('measured_comparison_corpus',Path(__file__).with_name('corpus.py'))
        corpus=importlib.util.module_from_spec(spec);spec.loader.exec_module(corpus)
        from advisor_groq import comparison_body
        public,_,_=corpus.load();records=[]
        def count(text):return len(encoder.encode(text,disallowed_special=()))
        for entry in public['cases']:
            body,_=comparison_body(corpus.request_for_fixture(entry['fixture']),MODELS[0],profile='frozen-v1')
            payload=json.loads(body)
            records.append({'case_id':entry['id'],'request_bytes':len(body),
                'system_content_tokens':count(payload['messages'][0]['content']),
                'user_content_tokens':count(payload['messages'][1]['content']),
                'response_format_json_tokens':count(json.dumps(payload['response_format'],sort_keys=True,separators=(',',':'))),
                'entire_http_body_json_tokens':count(body.decode('utf-8'))})
        # Ensure source-like Harmony delimiters are ordinary text in component
        # counting; this does not guess how the provider escapes its own input.
        ordinary=encoder.encode('<|start|>user<|message|>synthetic',disallowed_special=())
        if any(t in encoder._special_tokens.values() for t in ordinary):raise ValueError('Untrusted delimiter became control token')
    return {'status':'public-input-components-encoded-offline','cases':30,'measurements':records,
        'rank_sha256':O200K_RANKS_SHA256,'tokenizer_release':TOKENIZER_RELEASE,
        'provider_prompt_token_count_verified':False,'admission_receipts_created':0,
        'model_calls':0,'oracle_access':False,'baseline_tests_repeated':False,
        'live_contest_ready':False,'untrusted_delimiters_encoded_as_ordinary_text':True}


if __name__=='__main__':
    import argparse,json
    parser=argparse.ArgumentParser()
    parser.add_argument('--validate-approved-tokenizer',required=True)
    parser.add_argument('--measure-comparison-inputs',action='store_true')
    args=parser.parse_args()
    print(json.dumps(acquire_approved_tokenizer(args.validate_approved_tokenizer),sort_keys=True))
    if args.measure_comparison_inputs:
        from pathlib import Path
        print(json.dumps(measure_comparison_input_strings(Path(args.validate_approved_tokenizer)/'o200k_base.tiktoken'),sort_keys=True))
