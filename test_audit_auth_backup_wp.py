"""Audit concurrency and recovery regressions; synthetic data, no providers."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import io
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock,patch
import customer_auth
from customer_auth import CustomerAuth,AuthenticationError
from external_backup_store import S3ObjectStore,ObjectStoreError
from verified_external_backups import VerifiedExternalBackups
from wordpress_encrypted_backup import export_encrypted_copy,restore_encrypted_copy
import test_wordpress_autofix_engine as wp
import test_common_autofix as common
from test_verified_external_backups import MemoryStore

class AuditAuthBackupTests(unittest.TestCase):
    def fixture(self,kind):
        f=kind();f.setUp();self.addCleanup(f.doCleanups);return f
    def auth(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        auth=CustomerAuth(Path(tmp.name)/'accounts.sqlite')
        auth.register('alpha','fixture-password-one');auth.register('bravo','fixture-password-two')
        return auth
    def test_scrypt_does_not_lock_other_customer_session_writes(self):
        auth=self.auth();token=auth.login('bravo','fixture-password-two',now=100)
        entered=threading.Event();release=threading.Event();derive=customer_auth._derive_password
        def held(*args):entered.set();release.wait(3);return derive(*args)
        with patch.object(customer_auth,'_derive_password',side_effect=held),ThreadPoolExecutor(1) as pool:
            pending=pool.submit(auth.login,'alpha','fixture-password-one',now=100)
            try:
                self.assertTrue(entered.wait(2));began=time.monotonic()
                auth.resolve(token,now=101);auth.logout(token)
                self.assertLess(time.monotonic()-began,.3)
            finally:release.set()
            self.assertTrue(pending.result(timeout=3))
    def test_password_revision_changed_during_hash_never_grants_session(self):
        auth=self.auth();entered=threading.Event();release=threading.Event();derive=customer_auth._derive_password
        def held(*args):entered.set();release.wait(3);return derive(*args)
        with patch.object(customer_auth,'_derive_password',side_effect=held),ThreadPoolExecutor(1) as pool:
            pending=pool.submit(auth.login,'alpha','fixture-password-one',now=100)
            try:
                self.assertTrue(entered.wait(2))
                with auth.db() as db:db.execute("UPDATE customers SET password_hash=? WHERE username='alpha'",(b'x'*64,))
            finally:release.set()
            with self.assertRaises(AuthenticationError):pending.result(timeout=3)
        with auth.db() as db:self.assertEqual(db.execute('SELECT count(*) FROM customer_sessions').fetchone()[0],0)
    def test_password_change_rechecks_revoked_session_after_derivation(self):
        auth=self.auth();token=auth.login('alpha','fixture-password-one',now=100)
        entered=threading.Event();release=threading.Event();derive=customer_auth._derive_password
        def held(*args):entered.set();release.wait(3);return derive(*args)
        with patch.object(customer_auth,'_derive_password',side_effect=held),ThreadPoolExecutor(1) as pool:
            pending=pool.submit(auth.change_password,token,'fixture-password-one','fixture-password-new',now=101)
            try:self.assertTrue(entered.wait(2));auth.logout(token)
            finally:release.set()
            with self.assertRaises(AuthenticationError):pending.result(timeout=3)
        self.assertTrue(auth.login('alpha','fixture-password-one',now=102))
    def test_100_resource_archives_do_not_reexport_old_snapshots_and_old_full_export_survives(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        store=MemoryStore();key=b'k'*32
        backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite','https://fixture.test',store,lambda _:key,key_id='fixture')
        ids=[]
        for n in range(100):ids.append(backups.create_backup('https://fixture.test',n+1,'synthetic '+str(n)+'x'*16000))
        self.assertEqual(len(store.objects),100);self.assertLess(max(map(len,store.objects.values())),65536)
        self.assertEqual(backups.get_backup(ids[0])['resource_id'],1)
        self.assertEqual(backups.get_backup(ids[-1])['resource_id'],100)
        receipt=export_encrypted_copy(backups.inner,store,key,key_id='fixture')
        self.assertEqual(receipt.backup_count,100)
        self.assertEqual(restore_encrypted_copy(store.get(receipt.object_id),key,root/'old-full.sqlite')['backup_count'],100)
        self.assertEqual(len(store.objects),101)
    def test_slow_download_total_deadline_closes_body_and_does_not_retry(self):
        class Drip(io.BytesIO):
            def read(self,n=-1):time.sleep(.01);return super().read(1)
        body=Drip(b'x'*100);client=Mock();client.get_object.return_value={'Body':body,'ContentLength':100}
        started=time.monotonic()
        with self.assertRaisesRegex(ObjectStoreError,'deadline'):S3ObjectStore(client,'fixture',transfer_timeout=.03).get('object')
        self.assertLess(time.monotonic()-started,.2);self.assertTrue(body.closed);client.get_object.assert_called_once()
    def test_upload_total_deadline_retains_uncertain_outcome_without_retry(self):
        client=Mock();client.put_object.side_effect=lambda **_:time.sleep(1)
        with self.assertRaisesRegex(ObjectStoreError,'reconciliation'):S3ObjectStore(client,'fixture',transfer_timeout=.02).put('object',b'ciphertext')
        client.put_object.assert_called_once()
    def test_unsupported_background_transfer_fails_before_sdk_instead_of_leaving_late_upload(self):
        client=Mock();store=S3ObjectStore(client,'fixture')
        with ThreadPoolExecutor(1) as pool:
            pending=pool.submit(store.put,'object',b'ciphertext')
            with self.assertRaises(ObjectStoreError):pending.result()
        client.put_object.assert_not_called()
    def test_distinct_wordpress_plans_cannot_bypass_uncertain_same_resource(self):
        for state in ('preparing_backup','applying','outcome_unknown','rollback_unverified','rollback_conflict'):
            with self.subTest(state=state):
                f=self.fixture(wp.AutoFixEngineTests);first,_=f.approved();second,token=f.approved()
                with f.engine._db() as db:db.execute('UPDATE repair_plans SET state=? WHERE plan_id=?',(state,first))
                with patch.object(f.backups,'create_backup') as backup,patch.object(f.gateway,'compare_and_swap') as write:
                    with self.assertRaises(PermissionError):f.engine.apply(second,token,**f.session)
                    backup.assert_not_called();write.assert_not_called()
    def test_two_wordpress_plan_workers_share_resource_claim(self):
        f=self.fixture(wp.AutoFixEngineTests);first,t1=f.approved();second,t2=f.approved()
        entered=threading.Event();release=threading.Event();original=f.backups.create_backup
        def blocked(*args,**kwargs):entered.set();release.wait(3);return original(*args,**kwargs)
        with patch.object(f.backups,'create_backup',side_effect=blocked),ThreadPoolExecutor(1) as pool:
            pending=pool.submit(f.engine.apply,first,t1,**f.session)
            try:
                self.assertTrue(entered.wait(2))
                from wordpress_autofix_engine import AutoFixEngine
                restarted=AutoFixEngine(f.path,f.backups,f.gateway)
                with self.assertRaises(PermissionError):restarted.apply(second,t2,**f.session)
            finally:release.set()
            self.assertEqual(pending.result(timeout=3)['status'],'applied')
    def test_common_crash_after_approval_consumed_keeps_backup_and_forbids_replay(self):
        f=self.fixture(common.CommonAutoFixTests);plan,token=f.approved();consume=f.engine.approvals.consume_for_offline_review
        def crashed(*args,**kwargs):consume(*args,**kwargs);raise SystemExit()
        with patch.object(f.engine.approvals,'consume_for_offline_review',side_effect=crashed):
            with self.assertRaises(SystemExit):f.apply(plan,token)
        with patch.object(f.backups,'create_backup') as backup,patch.object(f.adapter,'compare_and_swap') as write:
            result=f.apply(plan,token,f.new_engine());backup.assert_not_called();write.assert_not_called()
        self.assertEqual(result['status'],'preparing_backup');self.assertIsNotNone(result['backup_id'])
        review=f.engine.recovery_review(plan,actor=f.identity['actor'],session=f.identity['session'])
        self.assertFalse(review['automatic_retry_allowed']);self.assertFalse(review['operation_outcome_proven'])

    def test_only_proven_prewrite_can_be_aborted_with_backup_preserved(self):
        f=self.fixture(common.CommonAutoFixTests);plan,token=f.approved()
        with patch.object(f.engine.approvals,'consume_for_offline_review',side_effect=SystemExit()):
            with self.assertRaises(SystemExit):f.apply(plan,token)
        result=f.engine.reconcile_prewrite(plan,actor=f.identity['actor'],session=f.identity['session'],confirmed=True)
        self.assertEqual(result['status'],'aborted_before_apply');self.assertFalse(result['automatic_retry_allowed'])
        self.assertIsNotNone(f.backups.get_backup(result['backup_id']))
        with patch.object(f.adapter,'compare_and_swap') as write:
            self.assertEqual(f.apply(plan,token)['status'],'aborted_before_apply');write.assert_not_called()
    def test_uncertain_backup_or_applying_cannot_be_aborted_as_prewrite(self):
        f=self.fixture(common.CommonAutoFixTests);plan,token=f.approved()
        with patch.object(f.backups,'create_backup',side_effect=SystemExit()):
            with self.assertRaises(SystemExit):f.apply(plan,token)
        for state in ('preparing_backup','applying','outcome_unknown'):
            with f.engine.db() as db:db.execute('UPDATE common_repair_plans SET state=? WHERE plan_id=?',(state,plan))
            with self.assertRaises(PermissionError):f.engine.reconcile_prewrite(plan,actor=f.identity['actor'],session=f.identity['session'],confirmed=True)

