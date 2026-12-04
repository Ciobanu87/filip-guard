"""BackupManager-compatible fail-closed external content-backup prerequisite.

An archive must be uploaded, downloaded, decrypted and matched to the exact
resource before the repair engine can consume approval or attempt a write.
No real provider or keys are provisioned here. Scope: saved resource content.
"""
from contextlib import contextmanager, closing
from dataclasses import asdict
from pathlib import Path
import sqlite3
import tempfile
import re

from backup import BackupManager
from customer_auth import private_database
from wordpress_encrypted_backup import export_encrypted_copy, restore_encrypted_copy, EncryptedBackupError
from wordpress_execution_gate import _origin


class VerifiedExternalBackups:
    def __init__(self, database_path, receipt_path, site_url, store, key_provider, *, key_id):
        self.inner=BackupManager(private_database(database_path))
        self.receipt_path=private_database(receipt_path)
        self.site_url='https://'+_origin(site_url)
        self.store,self.keys,self.key_id=store,key_provider,key_id
        with self.db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS external_backups (
                backup_id TEXT PRIMARY KEY, site TEXT NOT NULL, resource_id INTEGER NOT NULL,
                content_hash TEXT NOT NULL, object_id TEXT NOT NULL,
                ciphertext_sha256 TEXT NOT NULL, key_id TEXT NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS external_backup_intents (
                operation_id TEXT PRIMARY KEY, backup_id TEXT NOT NULL UNIQUE,
                site TEXT NOT NULL, resource_id INTEGER NOT NULL, content_hash TEXT NOT NULL,
                object_id TEXT NOT NULL UNIQUE, ciphertext_sha256 TEXT NOT NULL,
                key_id TEXT NOT NULL, state TEXT NOT NULL)''')

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.receipt_path,timeout=10);db.row_factory=sqlite3.Row
        try:
            with db: yield db
        finally: db.close()

    def create_backup(self,site_url,resource_id,content,*,operation_id=None):
        if self.store is None or not callable(self.keys):
            raise EncryptedBackupError('Verified external backup storage is not configured')
        if 'https://'+_origin(site_url)!=self.site_url:
            raise PermissionError('Backup belongs to a different site')
        if operation_id is not None:
            self._operation_id(operation_id)
            with self.db() as db:
                if db.execute('SELECT 1 FROM external_backup_intents WHERE operation_id=?',(operation_id,)).fetchone():
                    raise PermissionError('Existing backup intent requires reconciliation; no replay')
        key=self.keys(self.key_id)
        backup_id=self.inner.create_backup(self.site_url,resource_id,content)
        snapshot=self.inner.get_backup(backup_id)
        def reserve(receipt):
            if receipt.readback_verified is not False:raise EncryptedBackupError('Pre-upload intent required')
            with self.db() as db:
                db.execute('INSERT INTO external_backup_intents VALUES (?,?,?,?,?,?,?,?,?)',
                    (operation_id,backup_id,self.site_url,resource_id,snapshot['content_hash'],receipt.object_id,
                     receipt.ciphertext_sha256,receipt.key_id,'pending'))
        receipt=export_encrypted_copy(self.inner,self.store,key,key_id=self.key_id,backup_id=backup_id,
            intent_recorder=reserve if operation_id is not None else None)
        with self.db() as db:
            db.execute('INSERT INTO external_backups VALUES (?, ?, ?, ?, ?, ?, ?)',
                (backup_id,self.site_url,resource_id,snapshot['content_hash'],receipt.object_id,
                 receipt.ciphertext_sha256,receipt.key_id))
            if operation_id is not None and db.execute("UPDATE external_backup_intents SET state='verified' WHERE operation_id=? AND backup_id=? AND object_id=? AND ciphertext_sha256=? AND state='pending'",
                (operation_id,backup_id,receipt.object_id,receipt.ciphertext_sha256)).rowcount!=1:
                raise EncryptedBackupError('Exact retained intent required')
        return backup_id

    @staticmethod
    def _operation_id(operation_id):
        if type(operation_id) is not str or not re.fullmatch('[a-f0-9]{32}',operation_id):
            raise PermissionError('Exact repair operation identity required')

    def reconcile_operation(self,operation_id,*,site_url,resource_id,content_hash):
        """Read-only evidence for an existing intent; never releases a repair hold.

        A failed/missing read is not proof of absence under the current object-store
        contract. No PUT, retry, receipt promotion or journal mutation is performed.
        """
        self._operation_id(operation_id)
        if ('https://'+_origin(site_url)!=self.site_url or type(resource_id) is not int or resource_id<=0
                or type(content_hash) is not str or not re.fullmatch('[a-f0-9]{64}',content_hash)):
            raise PermissionError('Exact scoped backup evidence required')
        with closing(sqlite3.connect(Path(self.receipt_path).resolve().as_uri()+'?mode=ro',uri=True,timeout=10)) as db:
            db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON')
            row=db.execute('SELECT * FROM external_backup_intents WHERE operation_id=?',(operation_id,)).fetchone()
        unknown={'status':'unknown','writes_authorized':False,'retry_authorized':False,'hold_release_authorized':False}
        if row is None:return {**unknown,'reason':'intent_missing'}
        if (row['site']!=self.site_url or row['resource_id']!=resource_id or row['content_hash']!=content_hash
                or row['state'] not in ('pending','verified')):
            raise PermissionError('Backup intent binding mismatch')
        try:restored=self._read_verified(row)
        except Exception:return {**unknown,'reason':'readback_unverified'}
        if restored['content_hash']!=content_hash:return {**unknown,'reason':'readback_unverified'}
        return {**unknown,'status':'confirmed_effect','backup_id':row['backup_id'],'readback_verified':True}

    def get_backup(self,backup_id):
        with self.db() as db:
            row=db.execute('SELECT * FROM external_backups WHERE backup_id=?',(backup_id,)).fetchone()
        if row is None or row['site']!=self.site_url:
            raise PermissionError('Verified external content backup unavailable')
        return self._read_verified(row)

    def _read_verified(self,row):
        if self.store is None or not callable(self.keys):
            raise EncryptedBackupError('Verified external backup storage is not configured')
        key=self.keys(row['key_id'])
        try:
            ciphertext=self.store.get(row['object_id'])
        except Exception:
            raise EncryptedBackupError('External content backup readback failed') from None
        with tempfile.TemporaryDirectory(prefix='fg-external-restore-') as directory:
            path=Path(directory)/'recovered.sqlite'
            restore_encrypted_copy(ciphertext,key,path,expected_sha256=row['ciphertext_sha256'])
            restored=BackupManager(path).get_backup(row['backup_id'])
        if (restored is None or restored['site_url']!=self.site_url
                or restored['resource_id']!=row['resource_id']
                or restored['content_hash']!=row['content_hash']):
            raise EncryptedBackupError('External backup does not match the required resource')
        return restored

