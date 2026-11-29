"""Real disposable SQLite and JSON writes with independent recovery checks."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from common_autofix import CommonAutoFix, RevisionConflict, canonical
from isolated_data_adapters import IsolatedJSONConfigurationAdapter, IsolatedSQLiteSettingsAdapter
from maintenance_benchmark import EphemeralCiphertextStore
from verified_external_backups import VerifiedExternalBackups

class DataRepairTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)
        self.identity={'actor':7,'session':'s'*43}
    def engine(self,adapter,verifier):
        backups=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite',adapter.origin,
            EphemeralCiphertextStore(),lambda key_id:b'k'*32,key_id='disposable-only')
        return CommonAutoFix(self.root/'plans.sqlite',backups,adapter,verifier,
            authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
    def test_json_configuration_repair_and_independent_behavior(self):
        path=self.root/'site_config.json';path.write_text(canonical({'cache_seconds':0,'checkout_enabled':True}));path.chmod(0o600)
        adapter=IsolatedJSONConfigurationAdapter(self.root)
        def verify(original,written,phase):
            actual=json.loads(path.read_text())
            return actual['checkout_enabled'] is True and actual['cache_seconds']==(0 if phase=='rollback' else 300)
        engine=self.engine(adapter,verify)
        plan=engine.propose(adapter.target,canonical({'cache_seconds':300,'checkout_enabled':True}),{'cause':'duration unit misconfiguration','independent_check':'cache TTL and checkout switch'},**self.identity)
        with self.assertRaises(PermissionError):engine.approve(plan['plan_id'],**self.identity)
        token=engine.approve(plan['plan_id'],confirmed=True,**self.identity)
        self.assertEqual(engine.apply(plan['plan_id'],token,**self.identity)['status'],'applied')
    def database(self):
        return IsolatedSQLiteSettingsAdapter.create_fixture(self.root,{'booking_enabled':False,'currency':'EUR'})
    def insert(self,adapter,identifier,kind):
        with sqlite3.connect(adapter.path) as db:db.execute('INSERT INTO protected_transactions VALUES(?,?,?)',(identifier,kind,'synthetic'))
    def records(self,adapter):
        with sqlite3.connect(adapter.path) as db:return db.execute('SELECT id,kind,payload FROM protected_transactions ORDER BY id').fetchall()
    def exercise_database(self,fail):
        adapter=self.database();self.insert(adapter,1,'order');original=adapter.read(adapter.target)
        def verify(before,written,phase):
            if phase=='rollback':return adapter.read(adapter.target).content==original.content
            self.insert(adapter,3,'payment')
            if fail:return False
            with sqlite3.connect(adapter.path) as db:
                return db.execute("SELECT value FROM site_settings WHERE name='booking_enabled'").fetchone()[0]=='true'
        engine=self.engine(adapter,verify)
        proposal=engine.propose(adapter.target,canonical({'booking_enabled':True,'currency':'EUR'}),{'cause':'disabled booking setting','scope':'synthetic settings rows only'},**self.identity)
        token=engine.approve(proposal['plan_id'],confirmed=True,**self.identity)
        self.insert(adapter,2,'reservation')
        result=engine.apply(proposal['plan_id'],token,**self.identity)
        self.assertEqual(result['status'],'rolled_back' if fail else 'applied')
        self.assertEqual([r[1] for r in self.records(adapter)],['order','reservation','payment'])
        self.assertEqual(engine.backups.get_backup(result['backup_id'])['content'],original.content)
    def test_database_setting_repair_preserves_new_transactions(self):self.exercise_database(False)
    def test_database_rollback_preserves_new_transactions(self):self.exercise_database(True)
    def test_database_changed_settings_and_schema_are_rejected(self):
        adapter=self.database();snapshot=adapter.read(adapter.target)
        adapter.compare_and_swap(snapshot,canonical({'booking_enabled':True,'currency':'EUR'}),operation_id='first')
        with self.assertRaises(RevisionConflict):adapter.compare_and_swap(snapshot,snapshot.content,operation_id='stale')
        current=adapter.read(adapter.target)
        with self.assertRaises(PermissionError):adapter.compare_and_swap(current,canonical({'currency':'EUR'}),operation_id='delete')
        with sqlite3.connect(adapter.path) as db:db.execute('CREATE TRIGGER unsafe AFTER UPDATE ON site_settings BEGIN DELETE FROM protected_transactions; END')
        with self.assertRaises(PermissionError):adapter.read(adapter.target)
    def test_generated_sql_is_not_a_candidate(self):
        adapter=self.database();snapshot=adapter.read(adapter.target)
        with self.assertRaises(ValueError):adapter.compare_and_swap(snapshot,'DROP TABLE protected_transactions;',operation_id='unsafe')

if __name__=='__main__':unittest.main()
