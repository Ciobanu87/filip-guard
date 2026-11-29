"""Reviewed, tenant-scoped abstractions of verified repair experience.

No raw source, patches, logs, site URLs or credentials are retained. Explicit
privacy review is mandatory; lexical rejection is not a general DLP guarantee.
Admissions inspect the existing common-engine journal and backup readback, not a
caller-supplied success boolean. Recalled experience never authorizes a repair.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import re
import sqlite3
import time
import uuid

from common_autofix import CommonAutoFix,Snapshot,unchanged
from customer_auth import private_database


def _scope(actor):
    if type(actor) is not int or actor<=0:raise PermissionError('Trusted memory actor required')
    return sha256(('FILIP-memory-actor-v1:'+str(actor)).encode()).hexdigest()


def _safe(text,limit):
    if type(text) is not str or not 1<=len(text)<=limit or '\x00' in text:
        raise ValueError('Bounded reviewed abstract required')
    if re.search(r'https?://|www\.|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?:gsk_|ghp_|github_pat_)|PRIVATE KEY|Bearer\s|password\s*[:=]|secret\s*[:=]|token\s*[:=]|[0-9a-fA-F]{24,}|\b\d{8,}\b|(?:^|\s)/(?:home|srv|etc|opt|workspace)/|```|\b(?:def|class|function)\s+\w+\s*[(:]',text,re.I):
        raise ValueError('Raw code, customer identifiers or credential-like data rejected')
    return text


def _conditions(values):
    if not isinstance(values,(tuple,list)) or not 1<=len(values)<=12:
        raise ValueError('Explicit compatibility conditions required')
    if any(type(v) is not str or not re.fullmatch('[a-z0-9][a-z0-9_.-]{1,47}',v) for v in values):
        raise ValueError('Abstract compatibility tags required')
    for value in values:
        _safe(value,48)
        if re.fullmatch('[a-z][a-z0-9-]*\.[a-z]{2,}',value):
            raise ValueError('Domain-like compatibility tags are not abstractions')
    return tuple(sorted(set(values)))


def _stamp(value):
    stamp=time.time() if value is None else value
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or not 0<=stamp<1e12:
        raise ValueError('Finite server memory time required')
    return stamp


class RepairMemory:
    def __init__(self,path):
        self.path=private_database(path)
        with self.db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS reviewed_repair_memory (
                memory_id TEXT PRIMARY KEY, scope_digest TEXT NOT NULL,
                outcome_digest TEXT NOT NULL, technology TEXT NOT NULL,
                category TEXT NOT NULL,cause TEXT NOT NULL,conditions TEXT NOT NULL,
                lesson TEXT NOT NULL,reviewer TEXT NOT NULL,created REAL NOT NULL,
                expires REAL NOT NULL,revoked INTEGER NOT NULL DEFAULT 0,
                UNIQUE(scope_digest,outcome_digest))''')
            db.execute('CREATE TABLE IF NOT EXISTS reviewed_failure_outcomes(memory_id TEXT PRIMARY KEY,kind TEXT NOT NULL)')

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=5);db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()

    def record_validated(self,engine,plan_id,**fields):
        return self._record_reviewed(engine,plan_id,outcome='applied',**fields)

    def record_failure(self,engine,plan_id,**fields):
        """Retain only a reviewed failed candidate with verified rollback.

        Unknown/unverified operations are incidents, never validated experience.
        """
        return self._record_reviewed(engine,plan_id,outcome='rolled_back',**fields)

    def _record_reviewed(self,engine,plan_id,*,outcome,actor,session,technology,category,cause,
                         conditions,lesson,reviewer,reviewed=False,now=None,ttl_days=30):
        if type(engine) is not CommonAutoFix or reviewed is not True:
            raise PermissionError('Common-engine outcome and explicit privacy review required')
        scope=_scope(actor);stamp=_stamp(now)
        if type(ttl_days) is not int or not 1<=ttl_days<=90:
            raise ValueError('Bounded memory retention required')
        technology=_safe(technology,40);category=_safe(category,80)
        cause=_safe(cause,500);lesson=_safe(lesson,700);reviewer=_safe(reviewer,64)
        conditions=_conditions(conditions)
        row,payload=engine._load(plan_id,actor,session,history=True)
        result=json.loads(row['result']) if row['result'] else {}
        if row['state']!=outcome or result.get('status')!=outcome:
            raise PermissionError('Independently verified operation outcome required')
        if outcome=='applied':
            if not result.get('verified_snapshot'):
                raise PermissionError('Verified applied snapshot required')
            verified=Snapshot(**result['verified_snapshot'])
            if verified.target!=payload['target'] or verified.content!=payload['proposed_content']:
                raise PermissionError('Validated outcome binding rejected')
            unchanged(verified,engine.adapter.read(payload['target']))
        else:
            current=engine.adapter.read(payload['target'])
            if current.target!=payload['target'] or current.content!=payload['original']['content']:
                raise PermissionError('Failed candidate recovery is no longer current')
            unchanged(current,engine.adapter.read(payload['target']))
        # Readback must still recover the exact original, before learning from it.
        backup=engine.backups.get_backup(result['backup_id'])
        if not backup or backup.get('content')!=payload['original']['content']:
            raise PermissionError('Retained backup no longer verified')
        engine._authorize(actor,session,payload['target'])
        # No original/proposed content, resource identity or raw plan ID persisted.
        outcome_digest=sha256((plan_id+json.dumps(result,sort_keys=True)).encode()).hexdigest()
        identifier=uuid.uuid4().hex
        with self.db() as db:
            try:db.execute('INSERT INTO reviewed_repair_memory VALUES (?,?,?,?,?,?,?,?,?,?,?,0)',
                (identifier,scope,outcome_digest,technology,category,cause,json.dumps(conditions),
                 lesson,reviewer,stamp,stamp+ttl_days*86400))
            except sqlite3.IntegrityError:raise PermissionError('Outcome already retained') from None
            if outcome=='rolled_back':db.execute('INSERT INTO reviewed_failure_outcomes VALUES(?,?)',(identifier,'validated-failure'))
        return {'memory_id':identifier,'reviewed':True,'writes_authorized':False,
                'raw_source_or_patch_stored':False,'privacy_reviewed':True,
                'privacy_guaranteed_by_pattern_filter':False,'root_cause_verified':False}

    def retrieve(self,*,actor,technology,query,conditions=(),limit=3,now=None):
        scope=_scope(actor);technology=_safe(technology,40);query=_safe(query,500)
        if type(limit) is not int or not 1<=limit<=5:raise ValueError('Bounded memory lookup required')
        compatibility=set(_conditions(conditions));stamp=_stamp(now)
        tokens=set(re.findall('[a-z0-9_-]{2,}',query.lower()));matches=[]
        with self.db() as db:
            rows=db.execute('SELECT m.*,f.kind AS failure_kind FROM reviewed_repair_memory m LEFT JOIN reviewed_failure_outcomes f ON f.memory_id=m.memory_id WHERE scope_digest=? AND technology=? AND revoked=0 AND created<=? AND expires>? LIMIT 1001',
                (scope,technology,stamp,stamp)).fetchall()
        if len(rows)>1000:raise ValueError('Reviewed memory inventory exceeds retrieval budget')
        for row in rows:
            needed=set(json.loads(row['conditions']))
            if not needed<=compatibility:continue
            score=len(tokens&set(re.findall('[a-z0-9_-]{2,}',(row['category']+' '+row['cause']+' '+row['lesson']).lower())))
            if score:matches.append((score,row['memory_id'],row))
        matches.sort(key=lambda value:(-value[0],value[1]))
        return [{'memory_id':row['memory_id'],'technology':row['technology'],'category':row['category'],
                 'cause':row['cause'],'conditions':json.loads(row['conditions']),'lesson':row['lesson'],
                 'reviewed':True,'untrusted_reference':True,'writes_authorized':False,
                 'requires_fresh_diagnosis':True,'root_cause_verified':False,
                 **({'outcome':'validated-failure','reuse_as_success_allowed':False} if row['failure_kind'] else {})} for _,__,row in matches[:limit]]

    def scoped_context(self,*,principal,technology,conditions,limit=3,clock=time.time):
        """Bind retrieval to a trusted session-resolving callback, never a UI actor.

        Low-level retrieve/revoke are trusted operator APIs. Runtime callers use
        this facade: it accepts only a query and re-resolves the principal around
        database access, preventing result delivery after revocation/scope change.
        """
        return ScopedRepairMemory(self,principal=principal,technology=technology,
            conditions=conditions,limit=limit,clock=clock)

    def revoke(self,actor,memory_id):
        with self.db() as db:
            updated=db.execute('UPDATE reviewed_repair_memory SET revoked=1 WHERE scope_digest=? AND memory_id=? AND revoked=0',(_scope(actor),memory_id))
            if updated.rowcount!=1:raise PermissionError('Memory unavailable for this actor')


class ScopedRepairMemory:
    def __init__(self,memory,*,principal,technology,conditions,limit=3,clock=time.time):
        if type(memory) is not RepairMemory or not callable(principal) or not callable(clock):
            raise ValueError('Trusted memory, principal resolver and server clock required')
        if type(limit) is not int or not 1<=limit<=5:raise ValueError('Bounded scoped memory required')
        self.memory,self.principal,self.clock=memory,principal,clock
        self.technology=_safe(technology,40);self.conditions=_conditions(conditions);self.limit=limit

    def retrieve(self,query):
        actor=self.principal();_scope(actor)
        records=self.memory.retrieve(actor=actor,technology=self.technology,query=query,
            conditions=self.conditions,limit=self.limit,now=_stamp(self.clock()))
        if self.principal()!=actor:raise PermissionError('Memory session changed or was revoked')
        return records
