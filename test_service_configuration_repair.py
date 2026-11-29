"""Actual synthetic worker continuity and protected SQLite rows, no network."""
import json
from pathlib import Path
import selectors
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from common_autofix import CommonAutoFix,canonical
from isolated_data_adapters import IsolatedJSONConfigurationAdapter
from verified_external_backups import VerifiedExternalBackups
from maintenance_benchmark import EphemeralCiphertextStore

SCRIPT=Path(__file__).parent/'tests/host_operations/service_fixture.py'
class ServiceConfigRepairTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.processes=[];self.addCleanup(self.stop_all)
        (self.root/'FG-DISPOSABLE-SERVICE-LAB').write_text('synthetic-worker-only-v1')
        self.path=self.root/'site_config.json';self.path.write_text(canonical({'worker_count':1,'interval_ms':20}));self.path.chmod(0o600)
        with sqlite3.connect(self.root/'workload.sqlite') as db:
            db.execute('CREATE TABLE heartbeats(service TEXT PRIMARY KEY,ticks INTEGER)')
            db.execute('CREATE TABLE protected_transactions(id INTEGER PRIMARY KEY,kind TEXT)')
            db.execute("INSERT INTO protected_transactions VALUES(1,'order')")
        self.active=self.start('active');self.assert_ready(self.active)
        self.path.write_text(canonical({'worker_count':64,'interval_ms':20}))
        self.original=self.path.read_text()
        self.adapter=IsolatedJSONConfigurationAdapter(self.root)
        self.identity={'actor':7,'session':'s'*43};self.old_alive_until_ready=False
    def start(self,name,root=None):
        process=subprocess.Popen([sys.executable,'-I','-S',str(SCRIPT),str(root or self.root),name],
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.processes.append(process);return process
    def assert_ready(self,process):
        with selectors.DefaultSelector() as ready:
            ready.register(process.stdout,selectors.EVENT_READ)
            if not ready.select(timeout=5):self.fail('Synthetic service readiness timeout')
            line=process.stdout.readline()
        self.assertTrue(line);self.assertTrue(json.loads(line)['ready']);self.assertIsNone(process.poll())
    def stop_all(self):
        for p in self.processes:
            if p.poll() is None:p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
            if p.stdout:p.stdout.close()
            if p.stderr:p.stderr.close()
    def independent_preflight(self,content):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);(root/'FG-DISPOSABLE-SERVICE-LAB').write_text('synthetic-worker-only-v1')
            (root/'site_config.json').write_text(content)
            with sqlite3.connect(root/'workload.sqlite') as db:db.execute('CREATE TABLE heartbeats(service TEXT PRIMARY KEY,ticks INTEGER)')
            process=self.start('preflight',root)
            self.assert_ready(process);process.terminate();process.wait(timeout=5)
    def execute(self,*,fail=False):
        # On-disk configuration reproduces failed startup while the active worker
        # keeps serving from its already-loaded valid configuration.
        baseline=self.start('preflight');self.assertEqual(baseline.wait(timeout=5),2)
        self.assertIsNone(self.active.poll())
        candidate=canonical({'worker_count':2,'interval_ms':20})
        self.independent_preflight(candidate)
        backups=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite',self.adapter.origin,
            EphemeralCiphertextStore(),lambda key_id:b'k'*32,key_id='synthetic-service-fixture')
        def verify(before,written,phase):
            if phase=='rollback':return self.path.read_text()==self.original and self.active.poll() is None
            if fail:return False
            new=self.start('candidate');self.assert_ready(new)
            self.old_alive_until_ready=self.active.poll() is None
            if not self.old_alive_until_ready:return False
            self.active.terminate();self.active.wait(timeout=5)
            return new.poll() is None
        engine=CommonAutoFix(self.root/'plans.sqlite',backups,self.adapter,verify,
            authorize=lambda a,s,t:a==7 and s=='s'*43 and t==self.adapter.target)
        plan=engine.propose(self.adapter.target,candidate,{'cause':'worker allocation exceeds fixed lab profile','separate_preflight':True,'protected_data':'synthetic'},**self.identity)
        with self.assertRaises(PermissionError):engine.approve(plan['plan_id'],**self.identity)
        token=engine.approve(plan['plan_id'],confirmed=True,**self.identity)
        with sqlite3.connect(self.root/'workload.sqlite') as db:
            db.execute("INSERT INTO protected_transactions VALUES(2,'reservation'),(3,'payment')")
        result=engine.apply(plan['plan_id'],token,**self.identity)
        with sqlite3.connect(self.root/'workload.sqlite') as db:
            self.assertEqual(db.execute('SELECT kind FROM protected_transactions ORDER BY id').fetchall(),[('order',),('reservation',),('payment',)])
        self.assertEqual(backups.get_backup(result['backup_id'])['content'],self.original)
        return result
    def test_ops005_actual_configuration_repair_keeps_old_worker_until_new_readiness(self):
        result=self.execute();self.assertEqual(result['status'],'applied');self.assertTrue(self.old_alive_until_ready)
    def test_failed_replacement_restores_configuration_and_keeps_old_worker_alive(self):
        result=self.execute(fail=True);self.assertEqual(result['status'],'rolled_back')
        self.assertEqual(self.path.read_text(),self.original);self.assertIsNone(self.active.poll())

if __name__=='__main__':unittest.main()
