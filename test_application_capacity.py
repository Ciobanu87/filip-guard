"""Bounded full controller workflows for 100 synthetic tenants, no providers.

This measures real auth/vault/SQLite/scan/approval/backup/repair/restore code with
simulated WordPress and object storage. Driver concurrency is explicit; it does
NOT prove a production-wide repair dispatcher or remote-site latency/SLA.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import unittest

from customer_auth import CustomerAuth
from customer_sites import CustomerSites,RepairCapacityBusy
from guard_application import GuardApplication
from monitoring_service import MonitoringService
from wordpress_local_fixture import LocalWordPressFixture
from test_verified_external_backups import MemoryStore
import test_guard_application as existing_fixture


def capacity_profile(root,*,customers=100):
    if customers!=100:raise ValueError('Fixed approved 100-customer profile required')
    root=Path(root)
    if not root.is_dir() or root.stat().st_mode&0o077:raise ValueError('Private synthetic capacity directory required')
    began=time.monotonic();f=existing_fixture.UnifiedFlowTests()
    f.root=root;f.auth=CustomerAuth(root/'accounts.sqlite');f.master=secrets.token_bytes(32)
    f.store=MemoryStore();f.backends={};f.origins=['https://capacity-'+str(i)+'.test' for i in range(customers)]
    sessions=[];passwords={};sites=[]
    for i,origin in enumerate(f.origins):
        password='Synthetic-capacity-password-'+str(i)
        f.auth.register('capacity-'+str(i),password);sessions.append(f.auth.login('capacity-'+str(i),password))
        backend=LocalWordPressFixture(root/('wp-fixture-'+str(i)+'.sqlite'))
        backend.seed(origin,'post',1,'<h1>Source</h1><a href="'+origin+'/missing-destination/">Broken</a>',user_id=7)
        backend.seed(origin,'page',2,'<h1>Destination</h1>',user_id=7);f.backends[origin]=backend
        passwords[origin]=('admin','synthetic-capacity-wordpress-'+str(i))
    def factory(origin,credentials):
        backend=f.backends[origin]
        class Gateway:
            def check(self):
                if credentials()!=passwords[origin]:raise PermissionError('Synthetic site credential mismatch')
            def verify_site_owner(self):self.check();return 7
            def list_repair_resources(self,user_id):
                self.check()
                return [dict(resource_id=1,resource_type='post',link=origin+'/source/',slug='source',title='Source',status='publish'),
                        dict(resource_id=2,resource_type='page',link=origin+'/destination/',slug='destination',title='Destination',status='publish')]
            def read_authorized(self,*args):self.check();return backend.read_authorized(*args)
            def compare_and_swap(self,*args,**kwargs):self.check();return backend.compare_and_swap(*args,**kwargs)
        return Gateway()
    f.sites=CustomerSites(f.auth,root/'sites',lambda _:f.master,active_key_id='synthetic-capacity',object_store=f.store,gateway_factory=factory)
    f.monitor=MonitoringService(f.sites,root/'monitor.sqlite',scanner=f.public_scan)
    f.application=GuardApplication(f.sites,f.monitor,authorized_test_origins=f.origins,
        scanner=f.public_scan,probe=lambda url,origin:url==origin+'/destination/',simulated_storage=True)
    for i,origin in enumerate(f.origins):
        sites.append(f.application.connect(sessions[i],origin,*passwords[origin])['site_id'])
    setup_seconds=time.monotonic()-began
    lock=threading.Lock();active=0;peak=0;isolated=0;admitted=0;peak_admitted=0
    original_apply=f.application._approve_and_apply_admitted
    def measured_apply(*args,**kwargs):
        nonlocal admitted,peak_admitted
        with lock:admitted+=1;peak_admitted=max(peak_admitted,admitted)
        try:return original_apply(*args,**kwargs)
        finally:
            with lock:admitted-=1
    f.application._approve_and_apply_admitted=measured_apply
    def apply_when_admitted(session,site,plan):
        deadline=time.monotonic()+120
        while True:
            try:return f.application.approve_and_apply(session,site,plan,confirmed=True)
            except RepairCapacityBusy:
                # This known pre-approval refusal grants no approval or write;
                # never retry uncertain outcomes, conflicts or expired plans.
                if time.monotonic()>=deadline:raise
                time.sleep(.005)
    def flow(index):
        nonlocal active,peak,isolated
        with lock:active+=1;peak=max(peak,active)
        try:
            session=sessions[index];site=sites[index];origin=f.origins[index]
            original=f.backends[origin].read_authorized(origin,'post',1,7)
            scan=f.application.scan(session,site,start_url=origin+'/source/',page_limit=1)
            option=f.application.proposals(session,site,scan['scan_id'])[0]
            review=f.application.prepare_repair(session,site,scan['scan_id'],option['issue_key'],1,origin+'/destination/')
            try:f.application.review(sessions[(index+1)%customers],site,review['plan_id'])
            except PermissionError:
                with lock:isolated+=1
            else:raise AssertionError('Cross-tenant repair review was allowed')
            try:f.application.approve_and_apply(session,site,review['plan_id'])
            except PermissionError:pass
            else:raise AssertionError('Missing explicit approval was accepted')
            applied=apply_when_admitted(session,site,review['plan_id'])
            if applied['status']!='applied':raise AssertionError('Synthetic repair not verified')
            backup=f.sites.get_backup(session,site,applied['backup_id'])
            if backup['content']!=original.content:raise AssertionError('Independent backup readback mismatch')
            observed=f.application.scan(session,site,start_url=origin+'/source/',page_limit=1)
            if observed['report']['broken']:raise AssertionError('Public follow-up still broken')
            restore=f.application.prepare_restore(session,site,review['plan_id'])
            result=apply_when_admitted(session,site,restore['plan_id'])
            if result['status']!='applied' or f.backends[origin].read_authorized(origin,'post',1,7).content!=original.content:
                raise AssertionError('Reviewed restore did not recover exact source')
            return 1
        finally:
            with lock:active-=1
    profiles=[]
    for count in (10,25,50,100):
        started=time.monotonic()
        with ThreadPoolExecutor(max_workers=4) as pool:
            repaired=sum(pool.map(flow,range(count)))
        profiles.append({'submitted_sites':count,'repaired_and_restored':repaired,'seconds':round(time.monotonic()-started,4),
                         'driver_max_workers':4})
    # Exercise durable background scheduling without sleeping for synthetic HTTP
    # spacing. A declared virtual clock advances before each reserved request;
    # limits/fencing are unchanged and this duration excludes real network time.
    clock=time.time()
    for session,site in zip(sessions,sites):
        f.monitor.configure(session,site,enabled=True,page_limit=1,max_requests=4,now=clock)
    with f.monitor.db() as db:db.execute('UPDATE monitor_schedules SET last_error=1 WHERE site_id=?',(sites[-1],))
    priority=f.monitor.claim(now=clock)
    if priority is None or priority['site_id']!=sites[-1] or f.monitor.claim(now=clock) is not None:
        raise AssertionError('Shared scarcity admission/incident priority failed')
    completed=0;job=priority
    while job is not None:
        def checkpoint():f.monitor.checkpoint(job,now=clock)
        def reserve():
            nonlocal clock
            clock+=1
            if f.monitor.reserve_request(job,now=clock)!=0:raise AssertionError('Virtual request budget mismatch')
        report=f.public_scan(job['origin'],page_limit=1,max_requests=4,before_request=reserve,checkpoint=checkpoint)
        result=f.monitor.publish(job,report,now=clock)
        if result['status']!='complete' or result['repairs_authorized'] is not False:
            raise AssertionError('Monitoring completed outside its read-only contract')
        completed+=1;job=f.monitor.claim(now=clock)
    if completed!=customers:raise AssertionError('100 scheduled customers did not progress')
    with f.monitor.db() as db:
        runs=db.execute('SELECT count(*),count(DISTINCT site_id) FROM monitor_runs').fetchone()
    if tuple(runs)!=(100,100):raise AssertionError('Duplicated or missing monitoring work')
    if isolated!=185 or peak_admitted!=1:raise AssertionError('Tenant isolation or shared repair cap failed')
    total_bytes=sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
    status=Path('/proc/self/status').read_text()
    peak_kib=int(next(l.split()[1] for l in status.splitlines() if l.startswith('VmHWM:')))
    return {'scope':'synthetic-100-customer-application-controller-profile-not-production-sla',
        'customers':customers,'authenticated_sessions':len(sessions),'sites':len(sites),
        'profiles':profiles,'verified_repairs_and_reviewed_restores':185,'cross_tenant_reviews_blocked':isolated,
        'monitoring_runs':completed,'monitoring_live_lease_cap':1,'incident_priority_verified':True,
        'driver_peak_active_flows':peak,'driver_max_active_flows':4,'application_global_repair_cap_demonstrated':True,
        'application_peak_admitted_repairs':peak_admitted,'repair_cap_scope':'shared-local-registry-not-cross-host',
        'setup_seconds':round(setup_seconds,4),'total_seconds':round(time.monotonic()-began,4),
        'peak_rss_kib':peak_kib,'state_disk_bytes':total_bytes,'encrypted_archives':len(f.store.objects),
        'real_wordpress_requests':0,'storage_api':'simulated','monitor_clock':'virtual-request-spacing',
        'real_ai_calls':0,'external_smtp_messages':0,'b2_calls':0,'production_active':False}


class ApplicationCapacityTests(unittest.TestCase):
    def test_100_customers_application_pipeline_and_incident_scarcity(self):
        with tempfile.TemporaryDirectory() as name:report=capacity_profile(name)
        self.assertEqual(report['verified_repairs_and_reviewed_restores'],185)
        self.assertEqual(report['monitoring_runs'],100)
        self.assertLessEqual(report['driver_peak_active_flows'],4)
        self.assertEqual([x['submitted_sites'] for x in report['profiles']],[10,25,50,100])


if __name__=='__main__':
    if '--profile' in sys.argv:
        with tempfile.TemporaryDirectory(prefix='fg-application-capacity-') as name:
            print(json.dumps(capacity_profile(name),sort_keys=True))
    else:unittest.main()
