"""Independent passive observation of real common-engine SQLite journals."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from common_autofix import CommonAutoFix
from operations_alerting import Incidents
from operations_common_observer import collect_common,repair_inventory
from operations_observer import collect
from test_common_autofix import Adapter,ObjectStore
from verified_external_backups import VerifiedExternalBackups


class CommonObserverTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.root.chmod(0o700)
        self.state=self.root/'state';self.state.mkdir(mode=0o700)
        self.ops=self.root/'ops';self.ops.mkdir(mode=0o700)
        self.journal=Incidents(self.ops)
        self.identity={'actor':7,'session':'s'*43,'now':100}

    def engine(self,path):
        path.parent.mkdir(parents=True,mode=0o700,exist_ok=True);path.parent.chmod(0o700)
        store=ObjectStore();backups=VerifiedExternalBackups(path.parent/'backups.sqlite',
            path.parent/'receipts.sqlite','https://code.test',store,lambda _:b'k'*32,key_id='fixture')
        engine=CommonAutoFix(path,backups,Adapter(),lambda *args:True,
            authorize=lambda actor,session,target:actor==7 and session=='s'*43)
        plan=engine.propose(engine.adapter.current.target,'new source',
            {'diagnostic':'private-customer-example'},**self.identity)['plan_id']
        return engine,plan

    @staticmethod
    def state_of(engine,plan,state):
        with engine.db() as db:db.execute('UPDATE common_repair_plans SET state=? WHERE plan_id=?',(state,plan))

    def test_actual_prebackup_crash_is_detected_without_events_or_replay(self):
        path=self.state/'common-autofix'/'fixture'/'repairs.sqlite';engine,plan=self.engine(path)
        token=engine.approve(plan,confirmed=True,**self.identity)
        with patch.object(engine.backups,'create_backup',side_effect=SystemExit):
            with self.assertRaises(SystemExit):engine.apply(plan,token,**self.identity)
        before=path.read_bytes()
        with patch('socket.socket',side_effect=AssertionError('No network')):
            result=collect(self.state,self.journal,now=1601)
        self.assertEqual(result['common_sources_read'],1)
        self.assertEqual([r[1] for r in self.journal.active()],['autofix'])
        self.assertEqual(path.read_bytes(),before)
        with patch.object(engine.adapter,'compare_and_swap') as write:
            self.assertEqual(engine.apply(plan,token,**self.identity)['status'],'preparing_backup')
            write.assert_not_called()

    def test_fresh_pending_does_not_false_alarm_and_stale_pending_does(self):
        path=self.state/'common-autofix'/'fixture'/'repairs.sqlite';engine,plan=self.engine(path)
        self.state_of(engine,plan,'applying')
        collect(self.state,self.journal,now=1599);self.assertFalse(self.journal.active())
        collect(self.state,self.journal,now=1601);self.assertEqual(len(self.journal.active()),1)

    def test_unknown_backup_and_rollback_latch_without_automatic_clear(self):
        path=self.state/'common-autofix'/'fixture'/'repairs.sqlite';engine,plan=self.engine(path)
        for state,kind in [('outcome_unknown','autofix'),('backup_unverified','backup'),
                           ('rollback_unverified','rollback'),('rollback_conflict','rollback')]:
            self.state_of(engine,plan,state);collect(self.state,self.journal,now=2000)
            self.assertIn(kind,{r[1] for r in self.journal.active()})
        # Same plan/kind stays one incident across rollback state changes.
        self.assertEqual(len(self.journal.active()),3)
        self.state_of(engine,plan,'applied');collect(self.state,self.journal,now=2001)
        self.assertEqual(len(self.journal.active()),3)

    def test_current_customer_workspace_layout_is_discovered(self):
        path=self.state/'sites'/'customers'/'customer'/'sites'/'site'/'repairs.sqlite'
        engine,plan=self.engine(path);self.state_of(engine,plan,'outcome_unknown')
        result=collect(self.state,self.journal,now=2000)
        self.assertEqual(result['common_sources_read'],1);self.assertEqual(len(self.journal.active()),1)

    def test_explicit_standalone_journal_reads_no_other_files(self):
        path=self.root/'standalone'/'engine.sqlite';engine,plan=self.engine(path)
        self.state_of(engine,plan,'outcome_unknown')
        result=collect(self.state,self.journal,now=2000,common_journals=(path,))
        self.assertEqual(result['common_sources_read'],1)
        self.assertEqual(set(result),{'sources_read','common_sources_read','active_incidents'})
        self.assertNotIn('private-customer-example',repr(self.journal.active()))
        for row in self.journal.active():self.assertRegex(row[0],'^[0-9a-f]{64}$')

    def test_missing_explicit_journal_is_not_initialized(self):
        path=self.root/'missing.sqlite'
        with self.assertRaises(ValueError):collect(self.state,self.journal,now=2000,common_journals=(path,))
        self.assertFalse(path.exists());self.assertEqual([r[1] for r in self.journal.active()],['observer'])

    def test_corrupt_common_journal_latches_observer_and_preserves_bytes(self):
        path=self.root/'corrupt.sqlite';path.write_bytes(b'private-non-database');path.chmod(0o600)
        before=path.read_bytes()
        with self.assertRaisesRegex(ValueError,'Independent AutoFix observation held'):
            collect_common(path,self.journal,now=2000)
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual([r[1] for r in self.journal.active()],['observer'])

    def test_public_common_journal_and_symlinks_are_refused(self):
        path=self.state/'common-autofix'/'fixture'/'repairs.sqlite';engine,plan=self.engine(path)
        path.chmod(0o644)
        with self.assertRaises(ValueError):collect(self.state,self.journal,now=2000)
        path.chmod(0o600);link=self.root/'link.sqlite';link.symlink_to(path)
        with self.assertRaises(ValueError):collect_common(link,self.journal,now=2001)

    def test_unknown_common_state_does_not_report_success(self):
        path=self.state/'common-autofix'/'fixture'/'repairs.sqlite';engine,plan=self.engine(path)
        self.state_of(engine,plan,'invented-success')
        with self.assertRaises(ValueError):collect(self.state,self.journal,now=2000)
        self.assertIn('observer',{r[1] for r in self.journal.active()})

    def test_inventory_of_empty_directories_is_bounded(self):
        sites=self.state/'sites';sites.mkdir(mode=0o700)
        for number in range(1001):(sites/str(number)).mkdir(mode=0o700)
        with self.assertRaisesRegex(ValueError,'Bounded source inventory exceeded'):
            repair_inventory(self.state)

    def test_private_journal_schema_mismatch_is_not_initialized(self):
        path=self.root/'unrelated.sqlite'
        with sqlite3.connect(path) as db:db.execute('CREATE TABLE unrelated(value TEXT)')
        path.chmod(0o600);before=path.read_bytes()
        with self.assertRaises(ValueError):collect_common(path,self.journal,now=2000)
        self.assertEqual(path.read_bytes(),before)

    def test_applied_repair_never_creates_a_false_incident(self):
        path=self.state/'common-autofix'/'fixture'/'repairs.sqlite';engine,plan=self.engine(path)
        token=engine.approve(plan,confirmed=True,**self.identity)
        result=engine.apply(plan,token,**self.identity);self.assertEqual(result['status'],'applied')
        collect(self.state,self.journal,now=2000);self.assertFalse(self.journal.active())


if __name__=='__main__':unittest.main()
