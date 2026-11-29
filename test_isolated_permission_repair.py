from pathlib import Path
import json
import os
import tempfile
import unittest
from common_autofix import CommonAutoFix,RevisionConflict,canonical
from isolated_data_adapters import IsolatedPermissionAdapter
from verified_external_backups import VerifiedExternalBackups
from maintenance_benchmark import EphemeralCiphertextStore

class PermissionRepairTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        (self.root/'FG-DISPOSABLE-PERMISSIONS-LAB').write_text('synthetic-file-only-v1')
        self.path=self.root/'fixture.env';self.path.write_text('SYNTHETIC_SETTING=fixture\n');self.path.chmod(0o644)
        self.adapter=IsolatedPermissionAdapter(self.root);self.identity={'actor':7,'session':'s'*43}
        self.backups=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite',self.adapter.origin,
            EphemeralCiphertextStore(),lambda key_id:b'k'*32,key_id='disposable-permission-fixture')
    def run_repair(self,*,fail=False,concurrent=False):
        original=self.adapter.read(self.adapter.target)
        def verify(before,written,phase):
            if phase=='rollback':return self.path.stat().st_mode&0o777==0o644
            self.assertEqual(self.path.stat().st_mode&0o777,0o600)
            if concurrent:self.path.write_text('LEGITIMATE_NEW_SETTING=retained\n')
            return not fail
        engine=CommonAutoFix(self.root/'plans.sqlite',self.backups,self.adapter,verify,
            authorize=lambda a,s,t:a==7 and s=='s'*43 and t==self.adapter.target)
        content=canonical(json.loads(original.content)|{'mode':0o600})
        plan=engine.propose(self.adapter.target,content,{'cause':'excess fixture file read permissions','scope':'metadata only'},**self.identity)
        with self.assertRaises(PermissionError):engine.approve(plan['plan_id'],**self.identity)
        token=engine.approve(plan['plan_id'],confirmed=True,**self.identity)
        return engine.apply(plan['plan_id'],token,**self.identity)
    def test_permission_repair_changes_real_mode_without_rewriting_file_data(self):
        before=self.path.read_bytes();result=self.run_repair()
        self.assertEqual(result['status'],'applied');self.assertEqual(self.path.read_bytes(),before)
    def test_failed_verification_recovers_original_mode(self):
        result=self.run_repair(fail=True);self.assertEqual(result['status'],'rolled_back')
        self.assertEqual(self.path.stat().st_mode&0o777,0o644)
    def test_legitimate_new_data_survives_and_blocks_stale_rollback(self):
        result=self.run_repair(fail=True,concurrent=True)
        self.assertEqual(result['status'],'rollback_conflict')
        self.assertEqual(self.path.read_text(),'LEGITIMATE_NEW_SETTING=retained\n')
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
    def test_unapproved_widening_symlink_and_wrong_target_are_rejected(self):
        self.path.chmod(0o600);snapshot=self.adapter.read(self.adapter.target)
        with self.assertRaises(PermissionError):self.adapter.compare_and_swap(snapshot,canonical(json.loads(snapshot.content)|{'mode':0o644}),operation_id='unapproved')
        self.path.unlink();self.path.symlink_to(self.root/'FG-DISPOSABLE-PERMISSIONS-LAB')
        with self.assertRaises(OSError):self.adapter.read(self.adapter.target)

if __name__=='__main__':unittest.main()
