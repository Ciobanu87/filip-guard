"""Actual SQLite index repairs and row-preserving rollback in private fixtures."""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from common_autofix import CommonAutoFix,canonical,RevisionConflict
from isolated_data_adapters import IsolatedSQLiteIndexAdapter
from maintenance_benchmark import EphemeralCiphertextStore
from verified_external_backups import VerifiedExternalBackups


class SQLiteIndexRepairTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)
        self.adapter=IsolatedSQLiteIndexAdapter.create_fixture(self.root)
        self.identity={'actor':7,'session':'s'*43}
        with sqlite3.connect(self.adapter.path) as db:
            db.execute("INSERT INTO integration_receipts VALUES(1,'synthetic-provider','event-1','original receipt')")
            db.executemany('INSERT INTO protected_transactions VALUES(?,?,?)',
                [(i,'order' if i%2 else 'reservation','synthetic-'+str(i)) for i in range(1,1001)])
        self.backups=VerifiedExternalBackups(self.root/'backup.sqlite',self.root/'receipt.sqlite',self.adapter.origin,
            EphemeralCiphertextStore(),lambda _:b'k'*32,key_id='synthetic-index-lab')
    def rows(self):
        with sqlite3.connect(self.adapter.path) as db:
            return {name:db.execute('SELECT * FROM '+name+' ORDER BY id').fetchall()
                for name in ('integration_receipts','protected_transactions')}
    def lookup_uses_index(self):
        with sqlite3.connect(self.adapter.path) as db:
            plan=db.execute('EXPLAIN QUERY PLAN SELECT id,payload FROM protected_transactions WHERE kind=?',('order',)).fetchall()
        return any('SEARCH' in row[3] and 'fg_transactions_kind' in row[3] for row in plan)
    def duplicates_blocked(self):
        with sqlite3.connect(self.adapter.path) as db:
            try:db.execute("INSERT INTO integration_receipts VALUES(200,'synthetic-provider','event-1','duplicate')")
            except sqlite3.IntegrityError:return True
            finally:db.rollback()
        return False
    def exercise(self,capability,*,force_rollback=False):
        baseline=self.rows();original=self.adapter.read(self.adapter.target)
        probe=self.duplicates_blocked if capability=='unique_receipts' else self.lookup_uses_index
        self.assertFalse(probe(),'Independent baseline must demonstrate missing constraint/index')
        intended=json.loads(original.content);intended[capability]=True
        expected=dict(baseline)
        expected['protected_transactions']=baseline['protected_transactions']+[(1001,'payment','new after backup')]
        expected['integration_receipts']=baseline['integration_receipts']+[(2,'other-provider','event-1','new receipt')]
        def verify(before,written,phase):
            # Observe data and the SQLite constraint/planner using separate real
            # connections, not the candidate flags or a self-reported metric.
            if self.rows()!=expected:return False
            if phase=='rollback':return not probe() and self.adapter.read(self.adapter.target).content==original.content
            return not force_rollback and probe()
        engine=CommonAutoFix(self.root/'plans.sqlite',self.backups,self.adapter,verify,
            authorize=lambda a,s,t:a==7 and s=='s'*43 and t==self.adapter.target)
        plan=engine.propose(self.adapter.target,canonical(intended),
            {'cause':'missing reviewed SQLite index','capability':capability,
             'scope':'fixed synthetic index only; never restore transaction rows'},**self.identity)
        with self.assertRaises(PermissionError):engine.approve(plan['plan_id'],**self.identity)
        token=engine.approve(plan['plan_id'],confirmed=True,**self.identity)
        save=self.backups.create_backup
        def after_backup(*args,**kwargs):
            identifier=save(*args,**kwargs)
            with sqlite3.connect(self.adapter.path) as db:
                db.execute("INSERT INTO protected_transactions VALUES(1001,'payment','new after backup')")
                db.execute("INSERT INTO integration_receipts VALUES(2,'other-provider','event-1','new receipt')")
            return identifier
        with patch.object(self.backups,'create_backup',side_effect=after_backup):
            result=engine.apply(plan['plan_id'],token,**self.identity)
        self.assertEqual(result['status'],'rolled_back' if force_rollback else 'applied')
        self.assertEqual(self.backups.get_backup(result['backup_id'])['content'],original.content)
        self.assertEqual(self.rows(),expected)
        with patch.object(self.adapter,'compare_and_swap') as write:
            self.assertEqual(engine.apply(plan['plan_id'],token,**self.identity),result)
            write.assert_not_called()
        return result
    def test_db001_unique_receipt_constraint_repair_preserves_new_receipts_and_payments(self):
        self.exercise('unique_receipts')
    def test_db001_failed_verification_restores_original_schema_without_deleting_rows(self):
        self.exercise('unique_receipts',force_rollback=True)
    def test_db005_missing_index_repair_changes_actual_sqlite_query_plan(self):
        self.exercise('transaction_lookup')
    def test_db005_failed_verification_drops_only_reviewed_index_and_preserves_new_rows(self):
        self.exercise('transaction_lookup',force_rollback=True)
    def test_existing_duplicate_receipts_are_never_deleted_to_force_a_unique_index(self):
        with sqlite3.connect(self.adapter.path) as db:
            db.execute("INSERT INTO integration_receipts VALUES(3,'synthetic-provider','event-1','existing duplicate')")
        before=self.rows();snapshot=self.adapter.read(self.adapter.target)
        candidate=canonical({'unique_receipts':True,'transaction_lookup':True})
        with self.assertRaises(sqlite3.IntegrityError):
            self.adapter.compare_and_swap(snapshot,candidate,operation_id='synthetic')
        self.assertEqual(self.rows(),before)
        self.assertEqual(self.adapter.read(self.adapter.target),snapshot)
    def test_stale_schema_snapshot_cannot_undo_a_later_index_change(self):
        old=self.adapter.read(self.adapter.target)
        new=self.adapter.compare_and_swap(old,canonical({'unique_receipts':True,'transaction_lookup':False}),operation_id='first')
        with self.assertRaises(RevisionConflict):self.adapter.compare_and_swap(old,old.content,operation_id='stale')
        self.assertEqual(self.adapter.read(self.adapter.target),new)
    def test_schema_or_executable_objects_outside_exact_lab_profile_are_blocked(self):
        with sqlite3.connect(self.adapter.path) as db:db.execute('CREATE INDEX unexpected ON integration_receipts(payload)')
        with self.assertRaises(PermissionError):self.adapter.read(self.adapter.target)
        with sqlite3.connect(self.adapter.path) as db:
            db.execute('DROP INDEX unexpected')
            db.execute('CREATE TRIGGER unsafe AFTER INSERT ON integration_receipts BEGIN DELETE FROM protected_transactions; END')
        with self.assertRaises(PermissionError):self.adapter.read(self.adapter.target)
    def test_model_sql_and_unreviewed_capabilities_are_never_executed(self):
        snapshot=self.adapter.read(self.adapter.target);before=self.rows()
        for candidate in ('DROP TABLE protected_transactions;',canonical({'unique_receipts':True,'other':True}),canonical({'unique_receipts':1,'transaction_lookup':False})):
            with self.assertRaises((ValueError,PermissionError)):
                self.adapter.compare_and_swap(snapshot,candidate,operation_id='unsafe')
        self.assertEqual(self.rows(),before);self.assertEqual(self.adapter.read(self.adapter.target),snapshot)
    def test_failure_after_first_index_creation_rolls_back_the_whole_transaction(self):
        snapshot=self.adapter.read(self.adapter.target);original_db=self.adapter.db
        @contextmanager
        def denied(*,write=False):
            with original_db(write=write) as db:
                db.set_authorizer(lambda action,name,*_:sqlite3.SQLITE_DENY
                    if action==sqlite3.SQLITE_CREATE_INDEX and name=='fg_transactions_kind' else sqlite3.SQLITE_OK)
                yield db
        with patch.object(self.adapter,'db',side_effect=denied):
            with self.assertRaises(sqlite3.DatabaseError):
                self.adapter.compare_and_swap(snapshot,canonical({'unique_receipts':True,'transaction_lookup':True}),operation_id='interrupted')
        self.assertEqual(self.adapter.read(self.adapter.target),snapshot)
        self.assertFalse(self.duplicates_blocked());self.assertFalse(self.lookup_uses_index())

    def test_process_crash_mid_schema_repair_recovers_original_indexes_and_preserves_rows(self):
        snapshot=self.adapter.read(self.adapter.target);before=self.rows()
        bootstrap='''import os,sqlite3,sys
sys.path.insert(0,sys.argv[1])
from isolated_data_adapters import IsolatedSQLiteIndexAdapter
from common_autofix import canonical
from contextlib import contextmanager
adapter=IsolatedSQLiteIndexAdapter(sys.argv[2]);original=adapter.db
@contextmanager
def crash(*,write=False):
 with original(write=write) as db:
  def authorize(action,name,*rest):
   if action==sqlite3.SQLITE_CREATE_INDEX and name=='fg_transactions_kind':os._exit(73)
   return sqlite3.SQLITE_OK
  db.set_authorizer(authorize)
  yield db
snapshot=adapter.read(adapter.target);adapter.db=crash
adapter.compare_and_swap(snapshot,canonical({'unique_receipts':True,'transaction_lookup':True}),operation_id='synthetic-crash')
'''
        result=subprocess.run([sys.executable,'-I','-c',bootstrap,str(Path(__file__).resolve().parent),str(self.root)],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
        self.assertEqual(result.returncode,73)
        # A fresh adapter/connection must recover SQLite's hot journal without
        # a whole-database restore or replaying the interrupted repair.
        restarted=IsolatedSQLiteIndexAdapter(self.root)
        self.assertEqual(restarted.read(restarted.target),snapshot)
        self.assertEqual(self.rows(),before)


if __name__=='__main__':unittest.main()

