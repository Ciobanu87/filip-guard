"""Shared repair admission without spending approvals or adding state files."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch
from customer_sites import CustomerSites,RepairCapacityBusy
import test_guard_application as fixture


class RepairCapacityAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.UnifiedFlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def test_busy_application_leaves_other_proposal_unapproved_and_does_not_probe(self):
        f=self.f;first=f.proposal();second=f.proposal(f.b,f.site_b,f.origins[1])
        entered=threading.Event();release=threading.Event();put=f.store.put
        def held(*args):
            entered.set()
            if not release.wait(3):raise AssertionError('Test synchronization failed')
            return put(*args)
        with patch.object(f.store,'put',side_effect=held),ThreadPoolExecutor(1) as pool:
            request=pool.submit(f.application.approve_and_apply,f.a,f.site_a,first['plan_id'],confirmed=True)
            try:
                self.assertTrue(entered.wait(2))
                with patch.object(f.application,'probe') as probe,patch.object(f.sites,'approve') as approve:
                    with self.assertRaises(RepairCapacityBusy):
                        f.application.approve_and_apply(f.b,f.site_b,second['plan_id'],confirmed=True)
                    probe.assert_not_called();approve.assert_not_called()
                self.assertEqual(f.application.review(f.b,f.site_b,second['plan_id'])['state'],'proposed')
            finally:release.set()
            self.assertEqual(request.result(timeout=3)['status'],'applied')
        self.assertEqual(f.application.approve_and_apply(f.b,f.site_b,second['plan_id'],confirmed=True)['status'],'applied')
    def test_independent_site_instances_share_one_registry_slot_without_changing_bytes(self):
        f=self.f;other=CustomerSites(f.auth,f.sites.root,lambda _:f.master,active_key_id='test-key',object_store=f.store,gateway_factory=f.factory)
        before=sha256(Path(f.sites.registry).read_bytes()).hexdigest()
        with f.sites.repair_capacity():
            with f.sites.repair_capacity():pass  # Application -> site nesting.
            with self.assertRaises(RepairCapacityBusy):
                with other.repair_capacity():pass
        with other.repair_capacity():pass
        self.assertEqual(sha256(Path(f.sites.registry).read_bytes()).hexdigest(),before)
    def test_direct_site_apply_cannot_bypass_shared_admission_or_consume_approval(self):
        f=self.f;review=f.proposal();token=f.sites.approve(f.a,f.site_a,review['plan_id'],confirmed=True)
        other=CustomerSites(f.auth,f.sites.root,lambda _:f.master,active_key_id='test-key',object_store=f.store,gateway_factory=f.factory)
        with other.repair_capacity():
            with self.assertRaises(RepairCapacityBusy):f.sites.apply(f.a,f.site_a,review['plan_id'],token)
        self.assertEqual(f.sites.review(f.a,f.site_a,review['plan_id'])['state'],'approved')
        self.assertFalse(f.store.objects)
        self.assertEqual(f.sites.apply(f.a,f.site_a,review['plan_id'],token)['status'],'applied')
    def test_process_death_releases_capacity_without_resetting_any_repair_plan(self):
        f=self.f
        bootstrap='''import os,sys
+sys.path.insert(0,sys.argv[1])
+from customer_sites import CustomerSites
+sites=CustomerSites(None,sys.argv[2],None)
+with sites.repair_capacity():
+ print('admitted',flush=True)
+ sys.stdin.readline()
+ os._exit(71)
+'''.replace('\n+','\n')
        process=subprocess.Popen([sys.executable,'-I','-c',bootstrap,str(Path(__file__).resolve().parent),str(f.sites.root)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
        def stop():
            if process.poll() is None:process.kill()
            process.wait(timeout=3)
            process.stdin.close();process.stdout.close()
        self.addCleanup(stop)
        import selectors
        with selectors.DefaultSelector() as ready:
            ready.register(process.stdout,selectors.EVENT_READ)
            self.assertTrue(ready.select(3));self.assertEqual(process.stdout.readline().strip(),'admitted')
        with self.assertRaises(RepairCapacityBusy):
            with f.sites.repair_capacity():pass
        process.stdin.write('\n');process.stdin.flush();self.assertEqual(process.wait(timeout=3),71)
        with f.sites.repair_capacity():pass
    def test_forked_process_cannot_reuse_inherited_thread_admission(self):
        import os,selectors
        f=self.f;read,write=os.pipe()
        try:
            with f.sites.repair_capacity():
                pid=os.fork()
                if pid==0:
                    os.close(read)
                    try:
                        with f.sites.repair_capacity():os.write(write,b'bypass')
                    except RepairCapacityBusy:os.write(write,b'blocked')
                    finally:os._exit(0)
                os.close(write);write=None
                with selectors.DefaultSelector() as ready:
                    ready.register(read,selectors.EVENT_READ)
                    self.assertTrue(ready.select(3));self.assertEqual(os.read(read,16),b'blocked')
                self.assertEqual(os.waitpid(pid,0)[1],0)
        finally:
            os.close(read)
            if write is not None:os.close(write)

    def test_exception_releases_capacity_and_non_owner_cannot_obtain_it_through_api(self):
        f=self.f;review=f.proposal()
        with self.assertRaises(PermissionError):f.application.approve_and_apply(f.b,f.site_a,review['plan_id'],confirmed=True)
        with self.assertRaisesRegex(RuntimeError,'synthetic'):
            with f.sites.repair_capacity():raise RuntimeError('synthetic')
        with f.sites.repair_capacity():pass


if __name__=='__main__':unittest.main()
