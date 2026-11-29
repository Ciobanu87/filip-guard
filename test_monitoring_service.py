from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from customer_auth import CustomerAuth,AuthenticationError
from customer_sites import CustomerSites
from monitoring_service import MonitoringService,LeaseLost
from monitoring_scan import make_report


def report(origin,missing=True,error=False):
    row=dict(page=origin,http_status='ERROR' if error else 200,title='Home',
        meta_description='' if missing else 'A useful description',h1_count=1,images_missing_alt=0,issues='')
    return make_report([row],[],[],1,not error)


class FixtureScanner:
    def __init__(self):self.missing=True;self.error=False;self.calls=[];self.callback=None
    def __call__(self,origin,*,before_request,checkpoint,**kwargs):
        self.calls.append(origin);checkpoint();before_request()
        if self.callback:self.callback()
        checkpoint()
        return report(origin,self.missing,self.error)


class MonitoringServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);root=Path(self.temp.name)
        self.auth=CustomerAuth(root/'auth.sqlite')
        self.alice=self.auth.register('alice','Alice-monitor-password')
        self.bob=self.auth.register('bob','Bob-monitor-password')
        self.a=self.auth.login('alice','Alice-monitor-password',now=100)
        self.b=self.auth.login('bob','Bob-monitor-password',now=100)
        self.directory=CustomerSites(self.auth,root/'sites',None)
        self.site_a='a'*32;self.site_b='b'*32
        self.origin_a='https://alice.example';self.origin_b='https://bob.example'
        with self.directory.db() as db:
            for site,customer,origin in [(self.site_a,self.alice.customer_id,self.origin_a),(self.site_b,self.bob.customer_id,self.origin_b)]:
                db.execute('INSERT INTO customer_sites VALUES (?, ?, ?, 7, ?, ?, 100)',(site,customer,origin,'unavailable-key',b'not-decrypted'))
        self.scanner=FixtureScanner();self.path=root/'monitor.sqlite'
        self.monitor=MonitoringService(self.directory,self.path,scanner=self.scanner)

    def enable(self,token=None,site=None,**kwargs):
        return self.monitor.configure(token or self.a,site or self.site_a,enabled=True,
            interval_seconds=900,page_limit=1,max_requests=3,now=100,**kwargs)

    def refresh_session(self,token,now):
        # Tests advance scheduling hours; customer browser sessions remain independent.
        with self.auth.db() as db:
            db.execute('UPDATE customer_sessions SET last_seen=?,expires_at=? WHERE token_digest=?',
                       (now,now+3600,self.auth.token_digest(token)))

    def test_schedule_runs_only_when_due_and_persists_history(self):
        self.enable();self.assertEqual(self.monitor.run_once(now=99)['status'],'idle')
        first=self.monitor.run_once(now=100);self.assertEqual(first['status'],'complete')
        self.assertFalse(first['repairs_authorized']);self.assertEqual(first['new'],1)
        self.assertEqual(self.monitor.run_once(now=101)['status'],'idle')
        self.monitor.run_once(now=1000);self.refresh_session(self.a,1001)
        self.assertEqual(len(self.monitor.history(self.a,self.site_a,now=1001)),2)
        self.assertEqual(len(self.scanner.calls),2)

    def test_two_customers_have_separate_settings_history_findings_and_alerts(self):
        self.enable();self.enable(self.b,self.site_b)
        self.monitor.run_once(now=100);self.monitor.run_once(now=100)
        self.assertEqual(self.monitor.snapshot(self.a,self.site_a,now=101)['findings'][0]['page'],self.origin_a)
        self.assertEqual(self.monitor.snapshot(self.b,self.site_b,now=101)['findings'][0]['page'],self.origin_b)
        for operation in (lambda:self.monitor.snapshot(self.b,self.site_a,now=101),
                          lambda:self.monitor.history(self.b,self.site_a,now=101),
                          lambda:self.monitor.configure(self.b,self.site_a,enabled=False,now=101)):
            with self.assertRaises(PermissionError):operation()
        notification=self.monitor.notifications(self.a,now=101)[0]
        with self.assertRaises(PermissionError):self.monitor.mark_read(self.b,notification['notification_id'],now=101)
        self.assertTrue(all(n['site_id']==self.site_b for n in self.monitor.notifications(self.b,now=101)))

    def test_expired_session_cannot_configure_but_authorized_background_consent_persists(self):
        self.enable()
        with self.assertRaises(AuthenticationError):self.monitor.configure(self.a,self.site_a,enabled=False,now=4000)
        self.assertEqual(self.monitor.run_once(now=4000)['status'],'complete')
        self.assertEqual(self.monitor.run_once(now=4001)['status'],'idle')

    def test_concurrent_workers_only_one_claims_the_due_slot(self):
        self.enable()
        with ThreadPoolExecutor(max_workers=8) as pool:jobs=list(pool.map(lambda _:self.monitor.claim(now=100),range(8)))
        self.assertEqual(sum(job is not None for job in jobs),1)

    def seed_priority(self,site,customer,*,resolved=False):
        import json
        with self.monitor.db() as db:
            db.execute('INSERT INTO monitor_findings VALUES (?,?,?,?,?,?,?)',
                (customer,site,'priority-fixture',json.dumps({'priority':'High'}),100,100,101 if resolved else None))

    def test_known_high_incident_is_checked_before_older_normal_due_work(self):
        self.enable();self.enable(self.b,self.site_b)
        with self.monitor.db() as db:db.execute('UPDATE monitor_schedules SET next_due=110 WHERE site_id=?',(self.site_b,))
        self.seed_priority(self.site_b,self.bob.customer_id)
        self.assertEqual(self.monitor.claim(now=120)['site_id'],self.site_b)

    def test_scan_failure_outranks_high_finding(self):
        self.enable();self.enable(self.b,self.site_b)
        self.seed_priority(self.site_a,self.alice.customer_id)
        with self.monitor.db() as db:db.execute('UPDATE monitor_schedules SET last_error=1 WHERE site_id=?',(self.site_b,))
        self.assertEqual(self.monitor.claim(now=100)['site_id'],self.site_b)

    def test_scarce_capacity_defers_without_deleting_or_preempting_another_job(self):
        self.enable();self.enable(self.b,self.site_b)
        first=self.monitor.claim(now=100)
        self.assertIsNone(self.monitor.claim(now=101))
        with self.monitor.db() as db:
            waiting=db.execute('SELECT next_due,lease_token,run_id FROM monitor_schedules WHERE site_id=?',(self.site_b,)).fetchone()
        self.assertEqual(tuple(waiting),(100,None,None))
        self.monitor.cancel(first,now=101)
        self.assertEqual(self.monitor.claim(now=102)['site_id'],self.site_b)

    def test_age_limit_prevents_permanent_starvation_by_new_high_incidents(self):
        self.enable();self.enable(self.b,self.site_b)
        with self.monitor.db() as db:db.execute('UPDATE monitor_schedules SET next_due=3600 WHERE site_id=?',(self.site_b,))
        self.seed_priority(self.site_b,self.bob.customer_id)
        self.assertEqual(self.monitor.claim(now=3701)['site_id'],self.site_a)

    def test_priority_does_not_bypass_due_time_or_site_ownership(self):
        self.enable();self.enable(self.b,self.site_b)
        self.seed_priority(self.site_b,self.bob.customer_id)
        with self.monitor.db() as db:db.execute('UPDATE monitor_schedules SET next_due=1000 WHERE site_id=?',(self.site_b,))
        self.assertEqual(self.monitor.claim(now=100)['site_id'],self.site_a)

    def test_priority_is_scoped_to_tenant_and_unresolved_findings(self):
        self.enable();self.enable(self.b,self.site_b)
        self.seed_priority(self.site_a,self.bob.customer_id)  # Wrong owner's row must grant nothing.
        self.seed_priority(self.site_b,self.bob.customer_id)
        self.assertEqual(self.monitor.claim(now=100)['site_id'],self.site_b)

    def test_resolved_high_finding_does_not_promote_a_site(self):
        self.enable();self.enable(self.b,self.site_b)
        self.seed_priority(self.site_b,self.bob.customer_id,resolved=True)
        self.assertEqual(self.monitor.claim(now=100)['site_id'],self.site_a)

    def test_concurrent_workers_cannot_exceed_shared_capacity_across_different_sites(self):
        self.enable();self.enable(self.b,self.site_b)
        with ThreadPoolExecutor(max_workers=8) as pool:jobs=list(pool.map(lambda _:self.monitor.claim(now=100),range(8)))
        self.assertEqual(sum(job is not None for job in jobs),1)

    def test_high_priority_is_ranked_before_candidate_window_is_limited(self):
        self.enable();self.enable(self.b,self.site_b)
        self.seed_priority(self.site_b,self.bob.customer_id)
        for n in range(101):
            site=format(n,'032x');origin='https://site'+str(n)+'.example'
            with self.directory.db() as db:
                db.execute('INSERT INTO customer_sites VALUES (?, ?, ?, 7, ?, ?, 100)',
                    (site,self.alice.customer_id,origin,'unavailable-key',b'not-decrypted'))
            with self.monitor.db() as db:
                db.execute('INSERT INTO monitor_schedules(site_id,customer_id,origin,enabled,interval_seconds,page_limit,max_requests,next_due,revision) VALUES (?,?,?,1,900,1,3,100,1)',
                    (site,self.alice.customer_id,origin))
        self.assertEqual(self.monitor.claim(now=100)['site_id'],self.site_b)

    def test_observed_outage_drives_priority_without_model_or_repair_access(self):
        self.enable();self.enable(self.b,self.site_b)
        first=self.monitor.claim(now=100);self.monitor.publish(first,report(self.origin_a),now=100)
        second=self.monitor.claim(now=100)
        outage=make_report([dict(page=self.origin_b,http_status=503,title='Home',meta_description='Description',
            h1_count=1,images_missing_alt=0)],[],[],1)
        self.assertTrue(any(f['priority']=='High' for f in outage.findings))
        self.monitor.publish(second,outage,now=100)
        with patch('advisor_groq.cloud_exchange',side_effect=AssertionError('No AI')), \
             patch.object(self.directory,'apply',side_effect=AssertionError('No repair')):
            self.assertEqual(self.monitor.claim(now=1000)['site_id'],self.site_b)

    def test_capacity_lease_survives_a_second_service_instance(self):
        self.enable();self.enable(self.b,self.site_b)
        old=self.monitor.claim(now=100)
        restarted=MonitoringService(self.directory,self.path,scanner=self.scanner)
        self.assertIsNone(restarted.claim(now=101))
        self.monitor.cancel(old,now=102)
        self.assertEqual(restarted.claim(now=103)['site_id'],self.site_b)

    def test_malformed_priority_payload_does_not_break_the_entire_queue(self):
        self.enable();self.enable(self.b,self.site_b)
        with self.monitor.db() as db:
            db.execute('INSERT INTO monitor_findings VALUES (?,?,?,?,?,?,NULL)',
                (self.bob.customer_id,self.site_b,'damaged-json','{broken',100,100))
        self.assertEqual(self.monitor.claim(now=100)['site_id'],self.site_a)

    def test_crash_recovery_reuses_run_and_rejects_old_worker_result(self):
        self.enable();old=self.monitor.claim(now=100)
        restarted=MonitoringService(self.directory,self.path,scanner=self.scanner)
        new=restarted.claim(now=190);self.assertEqual(old['run_id'],new['run_id'])
        self.assertNotEqual(old['lease_token'],new['lease_token'])
        with self.assertRaises(LeaseLost):self.monitor.publish(old,report(self.origin_a),now=191)
        restarted.publish(new,report(self.origin_a),now=191)
        self.assertEqual(len(self.monitor.history(self.a,self.site_a,now=192)),1)

    def test_repeated_publication_cannot_duplicate_results_or_notifications(self):
        self.enable();job=self.monitor.claim(now=100)
        self.monitor.publish(job,report(self.origin_a),now=101)
        with self.assertRaises(LeaseLost):self.monitor.publish(job,report(self.origin_a),now=102)
        self.assertEqual(len(self.monitor.history(self.a,self.site_a,now=103)),1)
        self.assertEqual(self.monitor.notifications(self.a,now=103)[0]['event_count'],1)

    def test_recovery_attempts_and_request_budget_are_persistent(self):
        self.enable();job=self.monitor.claim(now=100);self.monitor.reserve_request(job,now=100)
        job=self.monitor.claim(now=190);self.monitor.reserve_request(job,now=190)
        job=self.monitor.claim(now=280);self.monitor.reserve_request(job,now=280)
        with self.assertRaises(ValueError):self.monitor.reserve_request(job,now=281)
        self.assertIsNone(self.monitor.claim(now=370))
        self.assertEqual(self.monitor.history(self.a,self.site_a,now=371)[0]['state'],'error')
        self.assertEqual(self.monitor.notifications(self.a,now=371)[0]['kind'],'monitoring_error')

    def test_new_resolved_and_changed_issues_are_coalesced_without_unchanged_spam(self):
        self.enable();self.monitor.run_once(now=100);self.monitor.run_once(now=1000)
        self.scanner.missing=False;result=self.monitor.run_once(now=1900)
        self.assertEqual(result['resolved'],1);self.assertGreater(result['changed'],0)
        self.refresh_session(self.a,1901)
        notes=self.monitor.notifications(self.a,now=1901)
        self.assertEqual(len(notes),1);self.assertEqual(notes[0]['event_count'],2)
        self.assertEqual(self.monitor.snapshot(self.a,self.site_a,now=1901)['findings'],[])

    def test_network_failure_does_not_falsely_resolve_and_repeated_errors_do_not_spam(self):
        self.enable();self.monitor.run_once(now=100);self.scanner.error=True
        self.monitor.run_once(now=1000);self.monitor.run_once(now=1900)
        self.refresh_session(self.a,1901)
        self.assertEqual(len(self.monitor.snapshot(self.a,self.site_a,now=1901)['findings']),1)
        notes=self.monitor.notifications(self.a,now=1901)
        self.assertEqual(len([n for n in notes if n['kind']=='monitoring_error']),1)
        self.scanner.error=False;self.monitor.run_once(now=2800)
        self.refresh_session(self.a,2801)
        self.assertEqual(len([n for n in self.monitor.notifications(self.a,now=2801) if n['kind']=='monitoring_recovered']),1)

    def test_unscanned_pages_are_not_assumed_fixed(self):
        self.enable();job=self.monitor.claim(now=100)
        old=make_report([dict(page=self.origin_a+'/old',http_status=200,title='',meta_description='Good',h1_count=1,images_missing_alt=0)],[],[],1)
        self.monitor.publish(job,old,now=101)
        job=self.monitor.claim(now=1001);self.monitor.publish(job,report(self.origin_a,False),now=1002)
        self.refresh_session(self.a,1003)
        self.assertEqual(len(self.monitor.snapshot(self.a,self.site_a,now=1003)['findings']),1)

    def test_removed_broken_link_is_resolved_only_when_its_sources_were_checked(self):
        self.enable();job=self.monitor.claim(now=100);url=self.origin_a+'/missing'
        rows=[dict(page=self.origin_a,http_status=200,title='Good',meta_description='Good',h1_count=1,images_missing_alt=0)]
        old=make_report(rows,[dict(link=url,status=404,found_on=self.origin_a)],[url],1,link_sources={url:{self.origin_a}})
        self.monitor.publish(job,old,now=101)
        job=self.monitor.claim(now=1001);new=make_report(rows,[],[],1,link_sources={})
        self.assertEqual(self.monitor.publish(job,new,now=1002)['resolved'],1)

    def test_disabling_or_reconfiguring_fences_inflight_worker_and_prevents_hammering(self):
        self.enable();job=self.monitor.claim(now=100)
        self.monitor.configure(self.a,self.site_a,enabled=False,now=101)
        with self.assertRaises(LeaseLost):self.monitor.checkpoint(job,now=102)
        self.monitor.configure(self.a,self.site_a,enabled=True,interval_seconds=900,page_limit=1,max_requests=3,now=103)
        self.assertIsNone(self.monitor.claim(now=104))
        self.assertIsNotNone(self.monitor.claim(now=1000))

    def test_disable_during_scan_cannot_publish_stale_notifications(self):
        self.enable()
        self.scanner.callback=lambda:self.monitor.configure(self.a,self.site_a,enabled=False,now=101)
        self.assertIn(self.monitor.run_once(now=100)['status'],('cancelled','superseded'))
        self.assertEqual(self.monitor.notifications(self.a,now=102),[])
        self.assertEqual(self.monitor.history(self.a,self.site_a,now=102)[0]['state'],'cancelled')

    def test_monitoring_never_decrypts_credentials_or_calls_autofix(self):
        self.enable()
        with patch.object(self.directory,'_credentials',side_effect=AssertionError('No secrets')), \
             patch.object(self.directory,'apply',side_effect=AssertionError('No repair')):
            result=self.monitor.run_once(now=100)
        self.assertEqual(result['status'],'complete');self.assertFalse(result['repairs_authorized'])

    def test_revoked_account_stops_background_scan(self):
        self.enable()
        with self.auth.db() as db:db.execute('UPDATE customers SET active=0 WHERE customer_id=?',(self.alice.customer_id,))
        self.assertEqual(self.monitor.run_once(now=100)['status'],'idle');self.assertEqual(self.scanner.calls,[])

    def test_unsafe_settings_and_unbounded_history_rejected(self):
        for settings in (dict(interval_seconds=1),dict(page_limit=31),dict(max_requests=0),dict(enabled='yes')):
            kwargs=dict(enabled=True,interval_seconds=900,page_limit=1,max_requests=3);kwargs.update(settings)
            with self.assertRaises(ValueError):self.monitor.configure(self.a,self.site_a,now=100,**kwargs)
        with self.assertRaises(ValueError):self.monitor.history(self.a,self.site_a,limit=10000,now=100)

    def test_request_spacing_is_shared_between_attempts(self):
        self.enable();job=self.monitor.claim(now=100)
        self.assertEqual(self.monitor.reserve_request(job,now=100),0)
        self.assertEqual(self.monitor.reserve_request(job,now=100.25),.75)
        self.assertEqual(self.monitor.reserve_request(job,now=101),0)

    def test_catchup_after_long_downtime_schedules_future_without_burst(self):
        self.enable();self.monitor.run_once(now=100000)
        self.assertIsNone(self.monitor.claim(now=100001))
        with self.monitor.db() as db:due=db.execute('SELECT next_due FROM monitor_schedules').fetchone()[0]
        self.assertEqual(due,100900)


class MonitoringScaleIsolationTests(unittest.TestCase):
    """Real SQLite scheduling/ACL stress; no HTTP, model or AutoFix capacity claim."""
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.root=Path(cls.temp.name)
        cls.auth=CustomerAuth(cls.root/'auth.sqlite')
        cls.directory=CustomerSites(cls.auth,cls.root/'sites',None)
        cls.clients=[]
        for index in range(100):
            username='scale'+str(index).zfill(3);password='Synthetic-scale-password-'+str(index)+'-1234'
            principal=cls.auth.register(username,password)
            token=cls.auth.login(username,password,now=100)
            site=format(index+1,'032x');origin='https://scale'+str(index)+'.example'
            with cls.directory.db() as db:
                db.execute('INSERT INTO customer_sites VALUES (?, ?, ?, 7, ?, ?, 100)',
                    (site,principal.customer_id,origin,'unavailable-key',b'not-decrypted'))
            cls.clients.append((principal.customer_id,token,site,origin))

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def test_ten_to_hundred_clients_with_fifty_competing_workers_remain_isolated_and_drain(self):
        import json,threading,time
        import socket
        for batch,size in enumerate((10,25,50,100)):
            with self.subTest(active_synthetic_clients=size):
                base=100+batch*1000;clients=self.clients[:size]
                # Simulated active browser sessions, not a relaxation of auth policy.
                with self.auth.db() as db:
                    db.execute('UPDATE customer_sessions SET last_seen=?,expires_at=?',(base,base+3600))
                path=self.root/('monitor-'+str(size)+'.sqlite')
                scanner=FixtureScanner();monitor=MonitoringService(self.directory,path,scanner=scanner)
                for customer,token,site,origin in clients:
                    monitor.configure(token,site,enabled=True,interval_seconds=900,page_limit=1,max_requests=3,now=base)
                customer,token,high_site,high_origin=clients[-1]
                outage=make_report([dict(page=high_origin,http_status=503,title='Home',meta_description='Description',
                    h1_count=1,images_missing_alt=0)],[],[],1)
                high=next(f for f in outage.findings if f['priority']=='High')
                with monitor.db() as db:
                    db.execute('INSERT INTO monitor_findings VALUES (?,?,?,?,?,?,NULL)',
                        (customer,high_site,'scale-priority',json.dumps(high),base,base))
                barrier=threading.Barrier(50)
                def claim(_):barrier.wait(timeout=15);return monitor.claim(now=base)
                start=time.monotonic()
                with patch('advisor_groq.cloud_exchange') as advisor,patch('advisor_groq.comparison_exchange') as broker, \
                     patch.object(self.directory,'_credentials',side_effect=AssertionError('No secret access')), \
                     patch.object(self.directory,'apply',side_effect=AssertionError('No AutoFix')), \
                     patch.object(socket,'getaddrinfo',side_effect=AssertionError('No network')):
                    with ThreadPoolExecutor(max_workers=50) as pool:jobs=list(pool.map(claim,range(50)))
                    burst=time.monotonic()-start
                    winners=[job for job in jobs if job is not None]
                    self.assertEqual(len(winners),1);self.assertEqual(winners[0]['site_id'],high_site)
                    # A reconstructed worker shares retained admission; it cannot steal the lease.
                    monitor=MonitoringService(self.directory,path,scanner=scanner)
                    self.assertIsNone(monitor.claim(now=base+1))
                    seen=set();job=winners[0]
                    while job is not None:
                        logical=base+len(seen)*2
                        self.assertNotIn(job['site_id'],seen);seen.add(job['site_id'])
                        self.assertEqual(monitor.reserve_request(job,now=logical),0)
                        monitor.publish(job,report(job['origin'],missing=False),now=logical+1)
                        job=monitor.claim(now=logical+2)
                    self.assertEqual(len(seen),size)
                    final=base+size*2+1
                    for index,(customer,token,site,origin) in enumerate(clients):
                        history=monitor.history(token,site,now=final)
                        self.assertEqual(len(history),1);self.assertEqual(history[0]['state'],'complete')
                        foreign=clients[(index+1)%size][1]
                        with self.assertRaises(PermissionError):monitor.history(foreign,site,now=final)
                    with monitor.db() as db:
                        states=db.execute('SELECT state,count(*) FROM monitor_runs GROUP BY state').fetchall()
                        self.assertEqual([(r[0],r[1]) for r in states],[('complete',size)])
                        self.assertEqual(db.execute('SELECT count(DISTINCT customer_id) FROM monitor_runs').fetchone()[0],size)
                    advisor.assert_not_called();broker.assert_not_called();self.assertEqual(scanner.calls,[])
                result={'synthetic_clients':size,'concurrent_scheduler_claimants':50,
                    'successful_concurrent_leases':1,'deferred_after_burst':size-1,
                    'completed_distinct_scheduled_runs':size,'foreign_history_requests_denied':size,
                    'priority_selected':True,'restart_preserved_lease':True,
                    'burst_wall_seconds':round(burst,4),'total_scheduler_wall_seconds':round(time.monotonic()-start,4),
                    'measurement_scope':'local single-host SQLite scheduling and ACLs; fixture HTTP reports',
                    'oracle_capacity_validated':False,'simultaneous_autofix_validated':False,
                    'real_network_requests':0,'model_calls':0}
                print(json.dumps({'monitoring_scale_fixture':result},sort_keys=True),flush=True)
