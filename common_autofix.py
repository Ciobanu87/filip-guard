"""Platform-independent, explicitly approved single-resource AutoFix core.

Trusted adapters own access control and atomic compare-and-swap; trusted
verifiers execute independent isolated acceptance checks. This module runs no
code, inference, network requests or shell commands. A proposal is never approval.
WordPress reuses the same resource-hold admission inside its claim transaction.
"""
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from hmac import compare_digest
import json
import math
import sqlite3
import time
import uuid

from customer_auth import private_database
from wordpress_approval_store import ApprovalStore
from wordpress_execution_gate import VerifiedChange, _origin, verify_prewrite
from wordpress_revision_guard import RevisionMismatchError
from verified_external_backups import VerifiedExternalBackups

RevisionConflict = RevisionMismatchError


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False)


def instant(now=None):
    value = time.time() if now is None else now
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('Finite timestamp required')
    return value


@dataclass(frozen=True)
class Snapshot:
    origin: str
    kind: str
    resource: str
    content: str
    revision: str

    @property
    def target(self):
        return {'origin': self.origin, 'kind': self.kind, 'resource': self.resource}


def validate_snapshot(value):
    if type(value) is not Snapshot:
        raise ValueError('Trusted adapter snapshot required')
    if value.origin != 'https://' + _origin(value.origin):
        raise ValueError('Canonical resource origin required')
    if (type(value.kind) is not str or not 1 <= len(value.kind) <= 64
            or type(value.resource) is not str or not 1 <= len(value.resource) <= 512
            or any(ord(c) < 32 for c in value.kind + value.resource)
            or type(value.content) is not str or len(value.content.encode()) > 1_000_000
            or type(value.revision) is not str or not 1 <= len(value.revision) <= 256
            or not value.revision.strip()):
        raise ValueError('Bounded resource snapshot required')
    return value


def unchanged(expected, observed):
    validate_snapshot(expected); validate_snapshot(observed)
    if expected != observed:
        raise RevisionConflict('Resource changed since review')


def backup_resource_id(target):
    """Opaque stable ID for the existing resource-content backup interface.

    Exact textual identity remains bound separately in the approved payload;
    an integer is never used as authorization authority.
    """
    return int(sha256(canonical(target).encode()).hexdigest()[:15], 16) + 1


def require_resource_available(db,table,plan_id,target):
    if table not in ('common_repair_plans','repair_plans'):raise ValueError('Trusted repair journal required')
    for (raw,) in db.execute("SELECT payload FROM "+table+" WHERE plan_id!=? AND state IN "
                            "('preparing_backup','backup_unverified','applying','outcome_unknown','rollback_unverified','rollback_conflict')",(plan_id,)):
        previous=json.loads(raw)
        if table=='common_repair_plans':
            if type(previous.get('adapter')) is not str or not previous['adapter']:
                raise PermissionError('Unresolved adapter binding invalid')
            bound=previous.get('target')
            if type(bound) is not dict or set(bound)!={'origin','kind','resource'}:
                raise PermissionError('Unresolved resource binding invalid')
        else:
            original=previous.get('original',{})
            if (type(original) is not dict or type(original.get('resource_id')) is not int
                    or original['resource_id']<=0 or original.get('resource_type') not in ('post','page')):
                raise PermissionError('Unresolved WordPress resource binding invalid')
            bound={'origin':original.get('site_url'),'kind':original.get('resource_type'),'resource':str(original.get('resource_id'))}
        if any(type(value) is not str or not value for value in bound.values()):
            raise PermissionError('Unresolved resource binding invalid')
        if bound==target:raise PermissionError('Resource has an active or unresolved repair')


class CommonAutoFix:
    def __init__(self, database_path, backups, adapter, verifier, *, authorize=None, safety_assessor=None):
        if (not isinstance(backups, VerifiedExternalBackups)
                or not callable(authorize) or not callable(verifier)
                or type(getattr(adapter, 'name', None)) is not str
                or not 1 <= len(adapter.name) <= 128
                or not callable(getattr(adapter, 'read', None))
                or not callable(getattr(adapter, 'compare_and_swap', None))):
            raise ValueError('Trusted scoped adapter, authorizer and verifier required')
        if safety_assessor is not None and not callable(safety_assessor):
            raise ValueError('Trusted safety assessor required')
        self.safety_assessor = safety_assessor
        self.path = private_database(database_path)
        self.backups, self.adapter = backups, adapter
        self.verifier, self.authorize = verifier, authorize
        self.approvals = ApprovalStore(self.path)
        with self.db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS common_repair_plans (
                plan_id TEXT PRIMARY KEY, actor INTEGER NOT NULL,
                session_digest TEXT NOT NULL, payload TEXT NOT NULL,
                expires_at REAL NOT NULL, state TEXT NOT NULL,
                approval_digest TEXT, approval_metadata TEXT, result TEXT)''')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def _authorize(self, actor, session, target):
        if type(actor) is not int or actor <= 0:
            raise PermissionError('Trusted actor required')
        ApprovalStore._session_digest(session)
        if self.authorize(actor, session, dict(target)) is not True:
            raise PermissionError('Resource authorization required')

    def _load(self, plan_id, actor, session, now=None, *, history=False):
        if type(plan_id) is not str:
            raise PermissionError('Repair unavailable')
        with self.db() as db:
            row = db.execute('SELECT * FROM common_repair_plans WHERE plan_id=?',
                             (plan_id,)).fetchone()
        if row is None or row['actor'] != actor:
            raise PermissionError('Repair unavailable')
        payload = json.loads(row['payload'])
        self._authorize(actor, session, payload['target'])
        if payload['adapter'] != self.adapter.name:
            raise PermissionError('Reviewed adapter changed')
        if not history:
            if not compare_digest(row['session_digest'], ApprovalStore._session_digest(session)):
                raise PermissionError('Repair belongs to another session')
            if not instant(now) < row['expires_at']:
                raise PermissionError('Repair review expired')
        return row, payload

    @staticmethod
    def _binding(payload):
        before = canonical({key: payload[key] for key in
                            ('adapter', 'target', 'original', 'evidence')})
        after = canonical({'reviewed': json.loads(before),
                           'proposed_content': payload['proposed_content']})
        return before, after

    def _admit(self, original, candidate, evidence, phase):
        from repair_safety_admission import laboratory_only, enforce
        try:
            laboratory_only(original)
            if self.safety_assessor is not None:
                # The assessor is a trusted application dependency, never model data.
                assessment = self.safety_assessor(original, candidate,
                                                  json.loads(canonical(evidence)), phase)
                enforce(original, candidate, assessment)
        except Exception:
            from operations_events import record
            # No source, model text, evidence, URL or customer identity in events.
            reference = sha256((original.revision + ':' + phase + ':' +
                                sha256(candidate.encode()).hexdigest()).encode()).hexdigest()
            record('autofix', 'failed', reference)
            raise

    def propose(self, target, proposed_content, evidence, *, actor, session, now=None):
        timestamp = instant(now)
        if type(target) is not dict or set(target) != {'origin', 'kind', 'resource'}:
            raise ValueError('Exact target required')
        self._authorize(actor, session, target)
        original = validate_snapshot(self.adapter.read(dict(target)))
        if original.target != target:
            raise PermissionError('Adapter returned another resource')
        validate_snapshot(replace(original, content=proposed_content))
        if proposed_content == original.content:
            raise ValueError('No change')
        if type(evidence) is not dict or not evidence or len(canonical(evidence).encode()) > 32768:
            raise ValueError('Bounded reviewed diagnostic evidence required')
        self._admit(original, proposed_content, evidence, 'propose')
        self._authorize(actor, session, target)
        payload = {'adapter': self.adapter.name, 'target': dict(target),
                   'original': asdict(original), 'proposed_content': proposed_content,
                   'evidence': json.loads(canonical(evidence))}
        plan_id = uuid.uuid4().hex
        with self.db() as db:
            db.execute('INSERT INTO common_repair_plans VALUES (?,?,?,?,?,?,NULL,NULL,NULL)',
                       (plan_id, actor, ApprovalStore._session_digest(session),
                        canonical(payload), timestamp + 900, 'proposed'))
        return {'plan_id': plan_id, 'state': 'proposed', **payload,
                'changes_applied': False, 'approval_required': True}

    def approve(self, plan_id, *, actor, session, confirmed=False, now=None):
        timestamp = instant(now)
        row, payload = self._load(plan_id, actor, session, timestamp)
        if confirmed is not True or row['state'] != 'proposed':
            raise PermissionError('Explicit approval of exact fresh plan required')
        original = Snapshot(**payload['original'])
        self._admit(original, payload['proposed_content'], payload['evidence'], 'approve')
        unchanged(original, self.adapter.read(payload['target']))
        self._authorize(actor, session, payload['target'])
        before, after = self._binding(payload)
        approval = self.approvals.issue(site_url=original.origin,
            resource_id=backup_resource_id(payload['target']), user_id=actor,
            original_content=before, proposed_content=after,
            trusted_authorization=True, session_id=session, now=timestamp,
            ttl=min(300, row['expires_at'] - timestamp))
        metadata = asdict(approval); token = metadata.pop('approval_id')
        with self.db() as db:
            updated = db.execute("UPDATE common_repair_plans SET state='approved', "
                "approval_digest=?,approval_metadata=? WHERE plan_id=? AND state='proposed'",
                (sha256(token.encode()).hexdigest(), canonical(metadata), plan_id))
            if updated.rowcount != 1:
                raise PermissionError('Repair already approved')
        return token

    def _finish(self, plan_id, status, backup_id, *, changes_applied, verified=None):
        result = {'plan_id': plan_id, 'status': status, 'backup_id': backup_id,
                  'changes_applied': changes_applied,
                  'requires_intervention': status not in ('applied', 'rolled_back'),
                  'backup_scope': 'resource_content_only'}
        if verified is not None:
            result['verified_snapshot'] = asdict(verified)
        with self.db() as db:
            db.execute('UPDATE common_repair_plans SET state=?,result=? WHERE plan_id=?',
                       (status, canonical(result), plan_id))
        if status in ('outcome_unknown', 'rollback_conflict', 'rollback_unverified'):
            from operations_events import record
            record('autofix', 'failed', plan_id)
        return result

    def status(self, plan_id, *, actor, session, now=None):
        row, _ = self._load(plan_id, actor, session, now, history=True)
        return json.loads(row['result']) if row['result'] else {
            'plan_id': plan_id, 'status': row['state'], 'changes_applied': False,
            'requires_intervention': row['state'] in ('preparing_backup', 'applying')}

    def apply(self, plan_id, token, *, actor, session, now=None):
        timestamp = instant(now)
        row, payload = self._load(plan_id, actor, session, timestamp)
        if (type(token) is not str or not row['approval_digest']
                or not compare_digest(sha256(token.encode()).hexdigest(), row['approval_digest'])):
            raise PermissionError('Exact repair approval required')
        if row['result']:
            return json.loads(row['result'])
        if row['state'] != 'approved':
            raise PermissionError('Repair is not approved')
        original = Snapshot(**payload['original'])
        self._admit(original, payload['proposed_content'], payload['evidence'], 'apply')
        unchanged(original, self.adapter.read(payload['target']))
        before, after = self._binding(payload)
        identifier = backup_resource_id(payload['target'])
        approval = VerifiedChange(**json.loads(row['approval_metadata']), approval_id=token)
        args = dict(site_url=original.origin, resource_id=identifier, user_id=actor,
                    current_content=before, proposed_content=after)
        verify_prewrite(approval, **args, now=timestamp)
        self.approvals.verify_session_binding(approval, session)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            require_resource_available(db,'common_repair_plans',plan_id,payload['target'])
            claimed = db.execute("UPDATE common_repair_plans SET state='preparing_backup', "
                "result=? WHERE plan_id=? AND state='approved'",
                (canonical({'plan_id': plan_id, 'status': 'preparing_backup',
                            'backup_id': None, 'changes_applied': False,
                            'requires_intervention': True}), plan_id))
            if claimed.rowcount != 1:
                raise PermissionError('Repair already claimed')
        backup_id = None
        try:
            if type(self.backups) is VerifiedExternalBackups:
                backup_id = self.backups.create_backup(original.origin,identifier,original.content,operation_id=plan_id)
            else:
                backup_id = self.backups.create_backup(original.origin, identifier, original.content)
            with self.db() as db:
                db.execute("UPDATE common_repair_plans SET result=? WHERE plan_id=? "
                    "AND state='preparing_backup'",
                    (canonical({'plan_id': plan_id, 'status': 'preparing_backup',
                                'backup_id': backup_id, 'changes_applied': False,
                                'requires_intervention': True}), plan_id))
            backup = self.backups.get_backup(backup_id)
            if (not backup or backup.get('site_url') != original.origin
                    or backup.get('resource_id') != identifier
                    or backup.get('content') != original.content
                    or backup.get('content_hash') != sha256(original.content.encode()).hexdigest()):
                raise ValueError('Verified resource backup required')
        except Exception:
            from operations_events import record
            record('backup', 'failed', plan_id)
            # A failed backup readback or lost upload receipt does not prove that
            # the external effect did not happen. Preserve the resource hold.
            with self.db() as db:
                db.execute("UPDATE common_repair_plans SET result=? WHERE plan_id=? AND state='preparing_backup'",
                    (canonical({'plan_id':plan_id,'status':'preparing_backup','backup_id':backup_id,
                        'changes_applied':False,'requires_intervention':True,
                        'backup_scope':'resource_content_only'}),plan_id))
            return self.status(plan_id,actor=actor,session=session,now=now)
        self._admit(original, payload['proposed_content'], payload['evidence'], 'prewrite')
        self._authorize(actor, session, payload['target'])
        unchanged(original, self.adapter.read(payload['target']))
        self.approvals.consume_for_offline_review(approval, **args, now=instant(now), session_id=session)
        with self.db() as db:
            updated = db.execute("UPDATE common_repair_plans SET state='applying',result=? "
                "WHERE plan_id=? AND state='preparing_backup'",
                (canonical({'plan_id': plan_id, 'status': 'applying', 'backup_id': backup_id,
                            'changes_applied': None, 'requires_intervention': True}), plan_id))
            if updated.rowcount != 1:
                raise PermissionError('Repair execution already claimed')
        try:
            written = self.adapter.compare_and_swap(original, payload['proposed_content'],
                                                    operation_id=plan_id)
        except RevisionConflict:
            return self._finish(plan_id, 'conflict', backup_id, changes_applied=False)
        except Exception:
            return self._finish(plan_id, 'outcome_unknown', backup_id, changes_applied=None)
        try:
            validate_snapshot(written)
            if (written.target != original.target or written.content != payload['proposed_content']
                    or written.revision == original.revision):
                raise ValueError('Invalid write receipt')
        except Exception:
            return self._finish(plan_id, 'outcome_unknown', backup_id, changes_applied=None)
        try:
            self._authorize(actor, session, payload['target'])
            unchanged(written, self.adapter.read(payload['target']))
            if self.verifier(original, written, 'apply') is not True:
                raise ValueError('Independent acceptance check failed')
            self._authorize(actor, session, payload['target'])
            unchanged(written, self.adapter.read(payload['target']))
        except Exception:
            try:
                self._authorize(actor, session, payload['target'])
                restored = self.adapter.compare_and_swap(written, backup['content'],
                                                         operation_id=plan_id + ':rollback')
                validate_snapshot(restored)
                if (restored.target != original.target or restored.content != original.content
                        or restored.revision == written.revision):
                    raise ValueError('Invalid rollback receipt')
                unchanged(restored, self.adapter.read(payload['target']))
                if self.verifier(written, restored, 'rollback') is not True:
                    raise ValueError('Independent rollback check failed')
                self._authorize(actor, session, payload['target'])
                unchanged(restored, self.adapter.read(payload['target']))
            except RevisionConflict:
                return self._finish(plan_id, 'rollback_conflict', backup_id, changes_applied=None)
            except Exception:
                return self._finish(plan_id, 'rollback_unverified', backup_id, changes_applied=None)
            return self._finish(plan_id, 'rolled_back', backup_id, changes_applied=False)
        return self._finish(plan_id, 'applied', backup_id, changes_applied=True, verified=written)

    def recovery_review(self, plan_id, *, actor, session):
        row, payload = self._load(plan_id, actor, session, history=True)
        if row['state'] not in ('preparing_backup', 'applying', 'outcome_unknown',
                                'rollback_unverified', 'rollback_conflict', 'backup_unverified'):
            raise PermissionError('Only held operations require recovery review')
        current = validate_snapshot(self.adapter.read(payload['target']))
        if current.target != payload['target']:
            raise PermissionError('Recovery target mismatch')
        self._authorize(actor, session, payload['target'])
        result = json.loads(row['result']) if row['result'] else {}
        return {'plan_id': plan_id, 'recorded_status': row['state'],
                'current_revision': current.revision,
                'observed_content': 'original' if current.content == payload['original']['content']
                    else 'proposed' if current.content == payload['proposed_content'] else 'different',
                'backup_id': result.get('backup_id'), 'backup_revalidation_required': True,
                'operation_outcome_proven': False, 'automatic_retry_allowed': False,
                'mutations_authorized': False, 'requires_intervention': True}


    def reconcile_prewrite(self,plan_id,*,actor,session,confirmed=False):
        """Close only a provable pre-apply hold; never re-upload, apply or replay.

        ``preparing_backup`` cannot precede a remote mutation without an atomic
        transition to ``applying``. Require the exact retained verified backup,
        independent original readback and fresh owner authorization. The guarded
        update also prevents a concurrent old worker from entering applying.
        """
        if confirmed is not True:raise PermissionError('Explicit recovery review required')
        row,payload=self._load(plan_id,actor,session,history=True)
        result=json.loads(row['result']) if row['result'] else {}
        if row['state']!='preparing_backup' or not result.get('backup_id'):
            raise PermissionError('Known completed prewrite backup required; uncertainty remains held')
        original=validate_snapshot(Snapshot(**payload['original']))
        backup=self.backups.get_backup(result['backup_id'])
        if (not backup or backup.get('site_url')!=original.origin
                or backup.get('resource_id')!=backup_resource_id(original.target)
                or backup.get('content')!=original.content
                or backup.get('content_hash')!=sha256(original.content.encode()).hexdigest()):
            raise PermissionError('Retained backup could not be independently verified')
        unchanged(original,self.adapter.read(payload['target']))
        self._authorize(actor,session,payload['target'])
        closed={**result,'status':'aborted_before_apply','changes_applied':False,
                'requires_intervention':False,'automatic_retry_allowed':False}
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("UPDATE common_repair_plans SET state='aborted_before_apply',result=? "
                          "WHERE plan_id=? AND state='preparing_backup' AND result=?",
                          (canonical(closed),plan_id,row['result'])).rowcount!=1:
                raise PermissionError('Preparation advanced; outcome must remain held')
        return closed

