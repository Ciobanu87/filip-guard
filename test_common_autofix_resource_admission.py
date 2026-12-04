"""Offline regression: a new plan cannot bypass another plan's held resource."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import threading
import unittest
from unittest.mock import patch
import test_common_autofix as fixtures
from common_autofix import Snapshot, unchanged

class ResourceAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.CommonAutoFixTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def test_new_plan_cannot_bypass_active_or_uncertain_same_resource(self):
        f = self.f
        for state in ('preparing_backup','applying','outcome_unknown','rollback_unverified','rollback_conflict'):
            with self.subTest(state=state):
                f = fixtures.CommonAutoFixTests()
                f.setUp()
                self.addCleanup(f.doCleanups)
                first, _ = f.approved()
                second, token = f.approved()
                with f.engine.db() as db:
                    db.execute('UPDATE common_repair_plans SET state=? WHERE plan_id=?',(state,first))
                with patch.object(f.backups,'create_backup') as backup:
                    with self.assertRaises(PermissionError):
                        f.apply(second,token,f.new_engine())
                    backup.assert_not_called()
                with f.engine.db() as db:
                    self.assertEqual(db.execute('SELECT state FROM common_repair_plans WHERE plan_id=?',(first,)).fetchone()[0],state)
                    self.assertEqual(db.execute('SELECT state FROM common_repair_plans WHERE plan_id=?',(second,)).fetchone()[0],'approved')

        self.assertFalse(f.adapter.writes)

    def test_two_workers_different_plans_cannot_both_enter_backup(self):
        f = self.f
        first, token1 = f.approved()
        second, token2 = f.approved()
        entered = threading.Event()
        release = threading.Event()
        original = f.backups.create_backup
        def delayed(*args,**kwargs):
            entered.set()
            if not release.wait(5):raise RuntimeError('Test rendezvous timed out')
            return original(*args,**kwargs)
        with patch.object(f.backups,'create_backup',side_effect=delayed) as backup:
            with ThreadPoolExecutor(max_workers=2) as workers:
                pending = workers.submit(f.apply,first,token1)
                try:
                    self.assertTrue(entered.wait(5))
                    with self.assertRaises(PermissionError):
                        f.apply(second,token2,f.new_engine())
                    self.assertEqual(backup.call_count,1)
                finally:
                    release.set()
                self.assertEqual(pending.result(timeout=10)['status'],'applied')
        self.assertEqual(len(f.adapter.writes),1)

    def test_held_resource_does_not_globally_block_other_resources(self):
        f = self.f
        class ManyResources:
            name = 'isolated-code-fixture-v1'
            def __init__(self):
                self.values = {str(i):Snapshot('https://code.test','code',str(i),'old source','1') for i in range(100)}
                self.writes = []
            def read(self,target):
                value = self.values[target['resource']]
                if value.target != target:raise PermissionError('Wrong target')
                return value
            def compare_and_swap(self,expected,content,*,operation_id):
                unchanged(expected,self.values[expected.resource])
                result = replace(expected,content=content,revision=str(int(expected.revision)+1))
                self.values[expected.resource] = result
                self.writes.append(expected.resource)
                return result
        f.adapter = ManyResources()
        f.engine = f.new_engine()
        def approved(resource):
            target = f.adapter.values[str(resource)].target
            plan = f.engine.propose(target,'new source',{'diagnosis':'synthetic'},**f.identity)['plan_id']
            return plan,f.engine.approve(plan,confirmed=True,**f.identity)
        held,_ = approved(0)
        with f.engine.db() as db:
            db.execute("UPDATE common_repair_plans SET state='outcome_unknown' WHERE plan_id=?",(held,))
        for i in range(1,100):
            plan,token = approved(i)
            self.assertEqual(f.apply(plan,token)['status'],'applied')
        self.assertEqual(len(f.adapter.writes),99)
        self.assertEqual(f.adapter.values['0'].content,'old source')
        with f.engine.db() as db:
            self.assertEqual(db.execute('SELECT state FROM common_repair_plans WHERE plan_id=?',(held,)).fetchone()[0],'outcome_unknown')

    def test_legacy_unverified_backup_blocks_repeat_until_reconciled(self):
        f = self.f
        first,_ = f.approved()
        second,token = f.approved()
        with f.engine.db() as db:
            db.execute("UPDATE common_repair_plans SET state='backup_unverified' WHERE plan_id=?",(first,))
        with patch.object(f.backups,'create_backup') as backup:
            with self.assertRaises(PermissionError):f.apply(second,token)
            backup.assert_not_called()
        self.assertFalse(f.adapter.writes)

    def test_adapter_upgrade_cannot_hide_held_physical_resource(self):
        f = self.f
        first,_ = f.approved()
        with f.engine.db() as db:
            db.execute("UPDATE common_repair_plans SET state='outcome_unknown' WHERE plan_id=?",(first,))
        f.adapter.name = 'isolated-code-fixture-v2'
        f.engine = f.new_engine()
        second,token = f.approved()
        with patch.object(f.backups,'create_backup') as backup:
            with self.assertRaises(PermissionError):
                f.apply(second,token)
            backup.assert_not_called()
        self.assertFalse(f.adapter.writes)

