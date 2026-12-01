"""Independent audit regressions: isolated journals, simulated IO, zero AI calls."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from operations_alerting import Incidents,opaque,emit,wall_deadline,ObserverDeadlineExceeded
from operations_journal import ingest,collect_journal,_journal_records
from operations_observer import collect,collect_routing_evidence
import test_ai_model_operator_alerts as alerts
import test_primary_reserve_investigation as routing
import test_common_autofix_observer as common

class AuditMonitorTests(unittest.TestCase):
    def fixture(self,kind):
        f=kind();f.setUp();self.addCleanup(f.doCleanups)
        if kind is routing.PrimaryReserveTests:
            destination=f.path.parent/'advisor.sqlite';f.path.rename(destination);f.path=destination;f.router=f.make_router()
        return f
    def test_21_transitions_interrupted_after_individual_ack_resume_without_loss(self):
        f=self.fixture(alerts.ModelOperatorAlertsTests)
        ingest(f.journal,[f.event('primary' if n%2 else 'reserve',n) for n in range(1,22)])
        attempts=[]
        def interrupted(url,failed):
            attempts.append(url)
            if len(attempts)==4:raise SystemExit()
            return f.send(url,failed)
        with self.assertRaises(SystemExit):f.tick(send=interrupted)
        self.assertEqual(len(f.pending()),20)
        for expected in (15,10,5,0):
            self.assertTrue(f.tick(Incidents(f.root))['heartbeat_confirmed'])
            self.assertEqual(len(f.pending()),expected)
        with f.journal.db() as db:self.assertEqual(db.execute('SELECT count(*) FROM ai_route_events').fetchone()[0],21)
    def test_whole_delivery_deadline_cannot_be_swallowed_by_transport_error_handlers(self):
        f=self.fixture(alerts.ModelOperatorAlertsTests);ingest(f.journal,[f.event('reserve',1)])
        def stalled(*_):time.sleep(.1);return True
        began=time.monotonic()
        with self.assertRaises(TimeoutError),wall_deadline(.02):f.tick(send=stalled)
        self.assertLess(time.monotonic()-began,.15);self.assertEqual(len(f.pending()),1)
        self.assertTrue(f.tick()['heartbeat_confirmed'])
    def test_full_journal_page_advances_and_restart_reads_oldest_remaining(self):
        f=self.fixture(alerts.ModelOperatorAlertsTests)
        events=[f.event('primary',n) for n in range(1,1006)]
        commands=[]
        from types import SimpleNamespace
        def run(command,**kwargs):
            commands.append(command)
            after=next((x for x in command if x.startswith('--after-cursor=')),None)
            values=events if after is None else events[int(after.split('cursor-')[1]):]
            return SimpleNamespace(stdout='\n'.join(json.dumps(x) for x in values))
        collect_journal(f.journal,runner=run)
        with f.journal.db() as db:self.assertEqual(db.execute("SELECT value FROM metadata WHERE name='journal_cursor'").fetchone()[0],'cursor-1000')
        collect_journal(Incidents(f.root),runner=run)
        with f.journal.db() as db:
            self.assertEqual(db.execute("SELECT value FROM metadata WHERE name='journal_cursor'").fetchone()[0],'cursor-1005')
            self.assertEqual(db.execute('SELECT count(*) FROM ai_route_events').fetchone()[0],1005)
        self.assertNotIn('-n',commands[0]);self.assertIn('--no-tail',commands[0])
    def test_real_stream_reader_yields_oldest_1000_not_tail(self):
        command=[sys.executable,'-c','import json; [print(json.dumps({"n":i}),flush=True) for i in range(1005)]']
        rows=list(_journal_records(command))
        self.assertEqual([r['n'] for r in rows],list(range(1000)))
    def test_later_corruption_does_not_lose_already_persisted_cursor(self):
        f=self.fixture(alerts.ModelOperatorAlertsTests)
        bad=f.event('unknown',2)
        with self.assertRaises(ValueError):ingest(f.journal,[f.event('reserve',1),bad])
        with f.journal.db() as db:self.assertEqual(db.execute("SELECT value FROM metadata WHERE name='journal_cursor'").fetchone()[0],'cursor-1')
        with self.assertRaises(ValueError):ingest(f.journal,[{'MESSAGE':'ordinary but cursor missing'}])
    def test_pending_real_age_detected_despite_nonexpiring_uncertainty_hold(self):
        f=self.fixture(routing.PrimaryReserveTests)
        def lost(*_):raise TimeoutError()
        with self.assertRaises(TimeoutError):f.make_router(exchange=lost)(f.req())
        ops=f.path.parent/'ops';ops.mkdir(mode=0o700);journal=Incidents(ops)
        before=f.path.read_bytes();collect(f.path.parent,journal,now=f.now+601,expect_ai=True)
        self.assertEqual(f.path.read_bytes(),before)
        self.assertIn(opaque('ai-stalled'),[r[0] for r in journal.active()])
        self.assertEqual(f.records()[0][0],'pending');self.assertEqual(f.spent(),1)
    def test_persistent_receipt_and_unavailability_detected_if_both_event_streams_failed(self):
        f=self.fixture(routing.PrimaryReserveTests)
        f.states[f.router.PRIMARY]='model-unavailable';f.states[f.router.RESERVE]='model-unavailable'
        with patch.dict(os.environ,{'FG_OPERATOR_EVENTS':'1'}),patch('builtins.print',side_effect=OSError()),patch('operations_events.os.write',side_effect=OSError()):
            with self.assertRaises(routing.InvestigationHeld):f.router(f.req())
        self.assertEqual(f.spent(),0)
        ops=f.path.parent/'ops';ops.mkdir(mode=0o700);journal=Incidents(ops)
        collect_routing_evidence(f.path,journal)
        with journal.db() as db:self.assertEqual(db.execute('SELECT state FROM ai_route_events WHERE delivered=0').fetchall(),[('unavailable',)])
        f.now+=61;f.states[f.router.PRIMARY]='available'
        with patch.dict(os.environ,{'FG_OPERATOR_EVENTS':'0'}):f.router(f.req(1))
        collect_routing_evidence(f.path,Incidents(ops))
        with journal.db() as db:self.assertEqual(db.execute('SELECT state FROM ai_route_events WHERE delivered=0 ORDER BY rowid').fetchall(),[('unavailable',),('primary',)])
    def test_routing_success_counts_as_provider_recovery_without_releasing_pending(self):
        f=self.fixture(routing.PrimaryReserveTests);ops=f.path.parent/'ops';ops.mkdir(mode=0o700);journal=Incidents(ops)
        with sqlite3.connect(f.path) as db:
            db.execute('INSERT INTO advisor_requests VALUES(?,?,?,?,?,?,?)',('old','1'*64,10,40,0,'failed','{}'))
            db.execute('INSERT INTO advisor_budget VALUES(0,1)')
        collect(f.path.parent,journal,now=100,expect_ai=True)
        self.assertIn(opaque('provider','groq'),[r[0] for r in journal.active()])
        f.router(f.req());collect(f.path.parent,journal,now=f.now+1,expect_ai=True)
        self.assertNotIn(opaque('provider','groq'),[r[0] for r in journal.active()])
    def test_safe_root_reconciliation_keeps_all_counted_attempts_and_never_resends(self):
        f=self.fixture(routing.PrimaryReserveTests)
        with self.assertRaises(TimeoutError):f.make_router(exchange=lambda *_:(_ for _ in ()).throw(TimeoutError()))(f.req())
        def receipt(model,digest):
            from test_repair_investigation_loop import candidate
            return {'model':model,'request_sha256':digest,'response':candidate(),
                    'consumption_known':True,'authority_journal_verified':True}
        known=f.make_router(recover=receipt)
        result=known.recover_known_response(f.req())
        self.assertEqual(result['request_sha256'],routing.review_request(f.req())['request_sha256'])
        self.assertEqual(f.spent(),1);self.assertEqual(f.calls,[])
        self.assertEqual(f.records()[0][0],'autofix-routing-response-received')
        f.now+=61;known(f.req(1));self.assertEqual(f.spent(),2)
        with self.assertRaises(routing.InvestigationHeld):known(f.req())
    def test_unknown_consumption_or_foreign_receipt_cannot_clear_global_pending(self):
        f=self.fixture(routing.PrimaryReserveTests)
        with self.assertRaises(TimeoutError):f.make_router(exchange=lambda *_:(_ for _ in ()).throw(TimeoutError()))(f.req())
        for proof in ({},{'model':f.router.PRIMARY,'request_sha256':routing.review_request(f.req())['request_sha256'],
                         'response':routing.candidate(),'consumption_known':False,'authority_journal_verified':True}):
            with self.assertRaises(routing.InvestigationHeld):f.make_router(recover=lambda *_:proof).recover_known_response(f.req())
            self.assertEqual(f.records()[0][0],'pending');self.assertEqual(f.spent(),1)
        f.scope='c'*32+':'+'d'*32
        with self.assertRaises(routing.InvestigationHeld):f.make_router(recover=lambda *_:{}).recover_known_response(f.req())
    def test_inventory_and_readonly_collection_for_100_customers(self):
        f=self.fixture(common.CommonObserverTests);paths=[]
        for n in range(100):
            path=f.state/'sites'/'customers'/format(n,'032x')/'sites'/format(n+1,'032x')/'repairs.sqlite'
            path.parent.mkdir(parents=True,mode=0o700)
            # Intermediate mkdir parents mode is not used as evidence; secure fixture explicitly.
            for parent in path.parents:
                if parent==f.state:break
                parent.chmod(0o700)
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE common_repair_plans(plan_id TEXT,actor INTEGER,session_digest TEXT,payload TEXT,expires_at REAL,state TEXT,approval_digest TEXT,approval_metadata TEXT,result TEXT)')
                db.execute('INSERT INTO common_repair_plans VALUES(?,?,?,?,?,?,?,?,?)',(format(n+1,'032x'),7,'s','{}',100,'outcome_unknown',None,None,None))
            path.chmod(0o600);paths.append((path,path.read_bytes()))
        started=time.monotonic();result=collect(f.state,f.journal,now=1000)
        self.assertEqual(result['common_sources_read'],100);self.assertEqual(len(f.journal.active()),100)
        self.assertTrue(all(path.read_bytes()==before for path,before in paths))
        self.assertLess(time.monotonic()-started,10)
    def test_dns_100_requests_under_saturation_create_at_most_four_workers(self):
        import wordpress_dns_deadline as dns
        release=threading.Event();calls=[];slots=threading.BoundedSemaphore(4)
        def blocked(*_a,**_k):calls.append(1);release.wait(3);return [('unused',)]
        with patch.object(dns,'_SLOTS',slots),patch.object(dns.socket,'getaddrinfo',side_effect=blocked):
            try:
                with ThreadPoolExecutor(4) as pool:
                    futures=[pool.submit(dns.getaddrinfo_with_deadline,'fixture.test',timeout=.02) for _ in range(4)]
                    for future in futures:
                        with self.assertRaises(dns.DNSDeadlineExceeded):future.result()
                for _ in range(100):
                    with self.assertRaises(dns.DNSDeadlineExceeded):dns.getaddrinfo_with_deadline('fixture.test',timeout=.0001)
                self.assertEqual(len(calls),4)
            finally:
                release.set()
                for _ in range(4):self.assertTrue(slots.acquire(timeout=1))
                for _ in range(4):slots.release()
