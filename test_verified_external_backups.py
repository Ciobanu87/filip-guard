from pathlib import Path
from hashlib import sha256
import secrets
import tempfile
import unittest
from unittest.mock import patch

from wordpress_autofix_engine import AutoFixEngine
from wordpress_local_fixture import LocalWordPressFixture
from wordpress_encrypted_backup import EncryptedBackupError
from verified_external_backups import VerifiedExternalBackups
from external_backup_store import ScopedObjectStore


class MemoryStore:
    def __init__(self):self.objects={};self.fail=None
    def put(self,key,value):
        if self.fail=='put':raise OSError('isolated upload failure')
        self.objects[key]=value
    def get(self,key):
        if self.fail=='get':raise OSError('isolated download failure')
        value=self.objects[key]
        return value[:-8] if self.fail=='corrupt' else value


class VerifiedExternalBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.key=secrets.token_bytes(32);self.store=MemoryStore()
        self.scoped=ScopedObjectStore(self.store,'a'*32,'b'*32)
        self.backups=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite',
            'https://example.com',self.scoped,lambda key_id:self.key,key_id='test-key')
        self.gateway=LocalWordPressFixture(self.root/'fixture.sqlite')
        self.gateway.seed('https://example.com','post',1,'old',user_id=7)
        self.engine=AutoFixEngine(self.root/'engine.sqlite',self.backups,self.gateway)
        self.session=dict(user_id=7,session_id='s'*43,now=100)

    def approved(self):
        plan=self.engine.propose(site_url='https://example.com',resource_type='post',resource_id=1,
            proposed_content='new',**self.session)['plan_id']
        return plan,self.engine.approve(plan,confirmed=True,**self.session)

    def test_external_backup_is_required_and_verified_before_write(self):
        plan,token=self.approved()
        result=self.engine.apply(plan,token,**self.session)
        self.assertEqual(result['status'],'applied')
        self.assertEqual(self.backups.get_backup(result['backup_id'])['content'],'old')
        self.assertTrue(all(b'SQLite format 3' not in value for value in self.store.objects.values()))

    def test_missing_upload_download_and_corruption_block_write_without_burning_approval(self):
        for failure in ('put','get','corrupt','missing'):
            with self.subTest(failure=failure):
                self.setUp()
                plan,token=self.approved();self.store.fail=failure
                if failure=='missing':self.backups.store=None
                with self.assertRaises(EncryptedBackupError):self.engine.apply(plan,token,**self.session)
                self.assertEqual(self.gateway.read_authorized('https://example.com','post',1,7).content,'old')
                self.store.fail=None;self.backups.store=self.scoped
                self.assertEqual(self.engine.apply(plan,token,**self.session)['status'],'preparing_backup')
                self.assertEqual(self.gateway.read_authorized('https://example.com','post',1,7).content,'old')

    def test_recovery_survives_loss_of_local_content_database(self):
        backup_id=self.backups.create_backup('https://example.com',1,'restore independently')
        (self.root/'backups.sqlite').unlink()
        reopened=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite',
            'https://example.com',self.scoped,lambda key_id:self.key,key_id='test-key')
        self.assertEqual(reopened.get_backup(backup_id)['content'],'restore independently')

    def test_wrong_key_corrupt_object_and_forged_backup_id_are_rejected(self):
        backup_id=self.backups.create_backup('https://example.com',1,'old')
        self.backups.keys=lambda _:secrets.token_bytes(32)
        with self.assertRaises(EncryptedBackupError):self.backups.get_backup(backup_id)
        self.backups.keys=lambda _:self.key;self.store.fail='corrupt'
        with self.assertRaises(EncryptedBackupError):self.backups.get_backup(backup_id)
        with self.assertRaises(PermissionError):self.backups.get_backup('forged')

    def test_wrong_site_cannot_create_backup(self):
        with self.assertRaises(PermissionError):self.backups.create_backup('https://other.example',1,'secret')
        self.assertEqual(self.store.objects,{})

    def test_approval_expiring_during_external_backup_blocks_write(self):
        session={key:value for key,value in self.session.items() if key!='now'}
        with patch('wordpress_autofix_engine.time.time',return_value=100) as clock:
            plan=self.engine.propose(site_url='https://example.com',resource_type='post',resource_id=1,
                proposed_content='new',**session)['plan_id']
            token=self.engine.approve(plan,confirmed=True,**session)
            create=self.backups.create_backup
            def slow_backup(*args,**kwargs):
                backup_id=create(*args,**kwargs)
                clock.return_value=401
                return backup_id
            with patch.object(self.backups,'create_backup',side_effect=slow_backup):
                with self.assertRaises(PermissionError):
                    self.engine.apply(plan,token,**session)
        self.assertEqual(self.gateway.read_authorized('https://example.com','post',1,7).revision,'1')

    def test_exact_intent_survives_lost_put_receipt_and_read_only_reconciliation(self):
        plan,token=self.approved();put=self.store.put
        def lost_receipt(key,value):
            with self.backups.db() as db:
                row=db.execute('SELECT state,object_id,ciphertext_sha256 FROM external_backup_intents WHERE operation_id=?',(plan,)).fetchone()
                self.assertIsNotNone(row);self.assertEqual(row['state'],'pending');self.assertEqual(row['ciphertext_sha256'],sha256(value).hexdigest())
            put(key,value);raise OSError('synthetic lost upload receipt')
        with patch.object(self.store,'put',side_effect=lost_receipt) as upload:
            with self.assertRaises(EncryptedBackupError):self.engine.apply(plan,token,**self.session)
            reopened=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite','https://example.com',self.scoped,lambda _:self.key,key_id='test-key')
            evidence=reopened.reconcile_operation(plan,site_url='https://example.com',resource_id=1,content_hash=sha256(b'old').hexdigest())
            self.assertEqual(evidence['status'],'confirmed_effect');self.assertFalse(evidence['hold_release_authorized']);self.assertFalse(evidence['retry_authorized'])
            with reopened.db() as db:
                self.assertEqual(db.execute('SELECT state FROM external_backup_intents WHERE operation_id=?',(plan,)).fetchone()[0],'pending')
                self.assertEqual(db.execute('SELECT count(*) FROM external_backups').fetchone()[0],0)
            self.assertEqual(AutoFixEngine(self.root/'engine.sqlite',reopened,self.gateway).apply(plan,token,**self.session)['status'],'preparing_backup')
            with self.assertRaises(PermissionError):reopened.create_backup('https://example.com',1,'old',operation_id=plan)
            self.assertEqual(upload.call_count,1)
        self.assertEqual(self.gateway.read_authorized('https://example.com','post',1,7).revision,'1')

    def test_missing_or_unreadable_object_remains_unknown_not_absent(self):
        plan,token=self.approved();self.store.fail='put'
        with self.assertRaises(EncryptedBackupError):self.engine.apply(plan,token,**self.session)
        self.store.fail=None
        evidence=self.backups.reconcile_operation(plan,site_url='https://example.com',resource_id=1,content_hash=sha256(b'old').hexdigest())
        self.assertEqual(evidence['status'],'unknown');self.assertEqual(evidence['reason'],'readback_unverified');self.assertFalse(evidence['retry_authorized'])

    def test_reconciliation_binding_rejected_before_store_read(self):
        plan,token=self.approved();self.store.fail='put'
        with self.assertRaises(EncryptedBackupError):self.engine.apply(plan,token,**self.session)
        with patch.object(self.store,'get') as read:
            for args in ({'site_url':'https://other.example','resource_id':1,'content_hash':sha256(b'old').hexdigest()},
                         {'site_url':'https://example.com','resource_id':2,'content_hash':sha256(b'old').hexdigest()},
                         {'site_url':'https://example.com','resource_id':1,'content_hash':'a'*64}):
                with self.assertRaises(PermissionError):self.backups.reconcile_operation(plan,**args)
            read.assert_not_called()

    def test_intent_failure_prevents_upload(self):
        from wordpress_encrypted_backup import export_encrypted_copy
        backup_id=self.backups.inner.create_backup('https://example.com',1,'old')
        def unavailable(_):raise OSError('synthetic intent store unavailable')
        with patch.object(self.store,'put') as put:
            with self.assertRaises(OSError):export_encrypted_copy(self.backups.inner,self.scoped,self.key,key_id='test-key',backup_id=backup_id,intent_recorder=unavailable)
            put.assert_not_called()

