"""Offline route -> journal -> existing Healthchecks transport, no real email/AI."""
import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from operations_alerting import Incidents,emit,opaque,model_check_config
from operations_events import record
from operations_journal import ingest

PRIMARY='https://hc-ping.com/00000000-0000-0000-0000-000000000003'
AVAILABLE='https://hc-ping.com/00000000-0000-0000-0000-000000000004'
HOST='https://hc-ping.com/00000000-0000-0000-0000-000000000001'
INCIDENT='https://hc-ping.com/00000000-0000-0000-0000-000000000002'
CONFIG=dict(primary_url=PRIMARY,availability_url=AVAILABLE,free_plan_confirmed=True,
            email_channel_confirmed=True,reminders_disabled=True)

class ModelOperatorAlertsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.root.chmod(0o700);self.journal=Incidents(self.root)
        self.calls=[];self.mail=[];self.states={PRIMARY:False,AVAILABLE:False,HOST:False,INCIDENT:False}
        p=patch('operations_alerting.urllib.request.build_opener',side_effect=AssertionError('Live delivery forbidden'))
        p.start();self.addCleanup(p.stop)
    def event(self,state,number):
        return {'__CURSOR':'cursor-'+str(number),'__REALTIME_TIMESTAMP':str(number*1000000),
            'MESSAGE':json.dumps({'fg_operator_event':1,'kind':'ai-route','state':state,
                                 'reference':sha256(b'autofix-model-router-v1').hexdigest()})}
    def send(self,url,failed):
        self.calls.append((url,failed))
        if self.states[url]!=failed:
            self.mail.append((url,'DOWN' if failed else 'UP'));self.states[url]=failed
        return True
    def tick(self,journal=None,**overrides):
        return emit(journal or self.journal,HOST,INCIDENT,send=overrides.get('send',self.send),
                    ai_model_checks=overrides.get('config',CONFIG))
    def pending(self):
        with self.journal.db() as db:return db.execute('SELECT state FROM ai_route_events WHERE delivered=0 ORDER BY rowid').fetchall()
    def test_all_three_required_transitions_survive_aggregate_already_down(self):
        source=opaque('unrelated-uncertain-write');self.journal.fail('autofix',source,1)
        self.states[INCIDENT]=True
        for number,state in enumerate(('primary','reserve','unavailable','primary'),2):
            ingest(self.journal,[self.event(state,number)])
            self.assertTrue(self.tick()['model_route_delivery_confirmed'])
        self.assertIn((PRIMARY,'DOWN'),self.mail) # switch to reserve
        self.assertIn((AVAILABLE,'DOWN'),self.mail) # both down even while primary already down
        self.assertIn((PRIMARY,'UP'),self.mail) # primary recovery
        self.assertEqual(self.journal.active()[0][0],source)
        self.assertNotIn((INCIDENT,False),self.calls)
    def test_same_state_poll_and_replayed_journal_do_not_duplicate_emails(self):
        events=[self.event('reserve',1),self.event('reserve',2)]
        ingest(self.journal,events);self.tick()
        for _ in range(3):
            ingest(Incidents(self.root),events);self.tick(Incidents(self.root))
        self.assertEqual(self.mail,[(PRIMARY,'DOWN')]);self.assertEqual(self.pending(),[])
    def test_multiple_changes_between_ticks_are_not_coalesced_away(self):
        ingest(self.journal,[self.event(s,n) for n,s in enumerate(('reserve','primary','reserve'),1)])
        self.tick()
        self.assertEqual(self.mail,[(PRIMARY,'DOWN'),(PRIMARY,'UP'),(PRIMARY,'DOWN')])
    def test_partial_delivery_retains_queue_and_withholds_host_heartbeat(self):
        ingest(self.journal,[self.event('unavailable',1)])
        def partly(url,failed):
            if url==AVAILABLE:return False
            return self.send(url,failed)
        result=self.tick(send=partly)
        self.assertFalse(result['heartbeat_confirmed']);self.assertEqual(self.pending(),[('unavailable',)])
        self.assertNotIn((HOST,False),self.calls)
        self.tick()
        self.assertEqual(self.mail.count((PRIMARY,'DOWN')),1)
        self.assertEqual(self.mail.count((AVAILABLE,'DOWN')),1);self.assertEqual(self.pending(),[])
    def test_missing_model_channels_never_claim_delivery(self):
        ingest(self.journal,[self.event('reserve',1)])
        result=self.tick(config=None)
        self.assertFalse(result['model_route_delivery_confirmed']);self.assertFalse(result['heartbeat_confirmed'])
        self.assertEqual(self.pending(),[('reserve',)]);self.assertEqual(self.calls,[(INCIDENT,False)])
    def test_legacy_monitor_without_route_events_needs_no_new_configuration(self):
        result=self.tick(config=None)
        self.assertTrue(result['heartbeat_confirmed'])
        self.assertEqual(self.calls,[(INCIDENT,False),(HOST,False)])
    def test_free_email_reminder_flags_must_be_explicit_true(self):
        for field in ('free_plan_confirmed','email_channel_confirmed','reminders_disabled'):
            for invalid in (False,1,'true',None):
                with self.subTest(field=field,value=invalid),self.assertRaises(ValueError):
                    model_check_config({**CONFIG,field:invalid},other_urls=(HOST,INCIDENT))
        self.assertFalse(self.calls)
    def test_check_aliases_cannot_clear_other_incidents(self):
        for value in (HOST,INCIDENT,AVAILABLE):
            with self.assertRaises(ValueError):self.tick(config={**CONFIG,'primary_url':value})
        self.assertFalse(self.calls)
    def test_old_event_does_not_reverse_new_model_state(self):
        ingest(self.journal,[self.event('reserve',20)]);self.tick()
        ingest(self.journal,[self.event('primary',10)]);self.tick()
        self.assertEqual(self.mail,[(PRIMARY,'DOWN')])
    def test_unknown_route_and_untrusted_reference_are_rejected(self):
        for change in ({'state':'unknown'},{'state':'quota-expired'},{'reference':'a'*64}):
            event=self.event('primary',1);body=json.loads(event['MESSAGE']);body.update(change);event['MESSAGE']=json.dumps(body)
            with self.assertRaises(ValueError):ingest(self.journal,[event])
        self.assertEqual(self.pending(),[])
    def test_event_has_no_customer_source_url_or_model_response(self):
        output=io.StringIO()
        with patch.dict(os.environ,{'FG_OPERATOR_EVENTS':'1'}),contextlib.redirect_stdout(output):
            record('ai-route','reserve','autofix-model-router-v1')
        event=json.loads(output.getvalue())
        self.assertEqual(set(event),{'fg_operator_event','kind','state','reference'})
        self.assertNotIn('https:',output.getvalue());self.assertNotIn('autofix-model-router-v1',output.getvalue())
    def test_existing_opt_in_remains_disabled_until_operator_runtime_enabled(self):
        output=io.StringIO()
        with patch.dict(os.environ,{'FG_OPERATOR_EVENTS':'0'}),contextlib.redirect_stdout(output):
            record('ai-route','reserve','autofix-model-router-v1')
        self.assertEqual(output.getvalue(),'')
    def test_backlog_of_21_progresses_five_per_cycle_without_history_loss(self):
        ingest(self.journal,[self.event('primary' if n%2 else 'reserve',n) for n in range(1,22)])
        for remaining in (16,11,6,1,0):
            self.assertTrue(self.tick(Incidents(self.root))['heartbeat_confirmed'])
            self.assertEqual(len(self.pending()),remaining)
        with self.journal.db() as db:self.assertEqual(db.execute('SELECT count(*) FROM ai_route_events').fetchone()[0],21)
    def test_router_emits_confirmed_success_and_both_unavailable_without_extra_calls(self):
        import test_primary_reserve_investigation as fixtures
        from code_investigator import InvestigationHeld
        f=fixtures.PrimaryReserveTests();f.setUp();self.addCleanup(f.doCleanups)
        output=io.StringIO()
        with patch.dict(os.environ,{'FG_OPERATOR_EVENTS':'1'}),contextlib.redirect_stdout(output):
            f.router(f.req(1));f.now+=61
            f.states[f.router.PRIMARY]='model-unavailable';f.router(f.req(2));f.now+=61
            f.states[f.router.RESERVE]='model-unavailable'
            with self.assertRaises(InvestigationHeld):f.router(f.req(3))
            f.states[f.router.PRIMARY]='available';f.router(f.req(4))
        events=[json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([e['state'] for e in events],['primary','reserve','unavailable','primary'])
        self.assertEqual(f.spent(),3);self.assertEqual(f.calls,[f.router.PRIMARY,f.router.RESERVE,f.router.PRIMARY])
