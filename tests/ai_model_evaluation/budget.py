"""Conditional comparison limits and offline reservations; no network authority."""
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


class ComparisonLedger:
    """Offline reservation primitive, NOT account verification or network authority.

    Trusted host integration must provide authorization and real token counts.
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
                    PRIMARY KEY(model,case_id,turn), UNIQUE(model,digest))''')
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
        rows=db.execute('SELECT model,case_id,turn,digest,started,state,input_tokens,output_tokens FROM calls').fetchall()
        if len(rows)>OWNER_CONDITIONAL_CALL_CEILING:raise ValueError('Budget history invalid')
        import re
        for model,case,turn,digest,started,state,inp,out in rows:
            if (model not in MODELS or not self._slot(case,turn) or not re.fullmatch('[a-f0-9]{64}',digest)
                    or type(started) not in (int,float) or not math.isfinite(started) or started<0
                    or state not in ('reserved','complete','failed')):
                raise ValueError('Reservation history invalid')
            if state=='complete' and (type(inp) is not int or not 0<inp<=INPUT_TOKEN_CAP
                    or type(out) is not int or not 0<out<=OUTPUT_TOKEN_CAP):
                raise ValueError('Usage history invalid')
        return rows

    @staticmethod
    def _slot(case,turn):
        groups=('commerce-booking','web-code','database','wordpress-custom','configuration-security')
        return type(turn) is int and ((case=='calibration' and turn==1) or
            (case in {group+'-'+str(i) for group in groups for i in range(1,7)} and 1<=turn<=CALLS_PER_CASE))

    def reserve(self,model,case,turn,digest,*,now,admitted=False,input_tokens=None):
        import re
        if (admitted is not True or model not in MODELS or not self._slot(case,turn)
                or type(digest) is not str or not re.fullmatch('[a-f0-9]{64}',digest)
                or type(now) not in (int,float) or not math.isfinite(now) or now<0
                or type(input_tokens) is not int or not 0<input_tokens<=INPUT_TOKEN_CAP):
            raise ValueError('Trusted admission, bounded counted input and approved slot required')
        with self._connection() as db:
            db.execute('BEGIN IMMEDIATE')
            rows=self._validate(db)
            if any(r[5]!='complete' for r in rows):raise ValueError('Uncertain or failed attempt requires reconciliation')
            if len(rows)>=OWNER_CONDITIONAL_CALL_CEILING:raise ValueError('Owner ceiling consumed')
            if any(r[:3]==(model,case,turn) or (r[0]==model and r[3]==digest) for r in rows):
                raise ValueError('Attempt or exact request already consumed')
            previous=[r for r in rows if r[0]==model and r[1]==case]
            if turn!=len(previous)+1:raise ValueError('Sequential attempts required')
            if rows and now-max(r[4] for r in rows)<MINIMUM_REQUEST_GAP_SECONDS:
                raise ValueError('Global pacing or clock regression hold')
            recent=[r for r in rows if r[4]>now-86400]
            if (len(recent)+1)*RESERVED_TOKENS_PER_CALL>160000:
                raise ValueError('Conservative rolling daily reservation exhausted')
            db.execute('INSERT INTO calls VALUES (?,?,?,?,?,?,?,?)',
                (model,case,turn,digest,now,'reserved',None,None))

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

    def summary(self):
        with self._connection() as db:rows=self._validate(db)
        return {'reserved_calls':len(rows),'reserved_tokens':len(rows)*RESERVED_TOKENS_PER_CALL,
            'unresolved_or_failed':sum(r[5]!='complete' for r in rows),
            'maximum_calls':OWNER_CONDITIONAL_CALL_CEILING,'network_authority':False}
