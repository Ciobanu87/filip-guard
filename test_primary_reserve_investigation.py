"""Offline routing with existing journal and loop; all model/network IO mocked."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import json
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from advisor_provider import OllamaProvider
from code_investigator import (PrimaryReserveInvestigationExchange as Router,
                               LocalInvestigationAdmission, InvestigationHeld, review_request)
from repair_investigation_loop import InvestigationLoop, Evaluation
from test_repair_investigation_loop import request, candidate


class PrimaryReserveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'existing.sqlite'
        self.local = OllamaProvider('qwen3:0.6b')
        self.create_ledger()
        self.now = 100000
        self.scope = 'a'*32 + ':' + 'b'*32
        self.calls = []
        self.allowed = {key:True for key in Router.SAFETY_FIELDS}
        self.states = {Router.PRIMARY:'available', Router.RESERVE:'available'}
        self.status_override = None
        self.router = self.make_router()
        for target in ('socket.create_connection','advisor_groq._fixed_exchange','advisor_provider.OllamaProvider._exchange'):
            guard = patch(target, side_effect=AssertionError('Real network forbidden'))
            guard.start(); self.addCleanup(guard.stop)

    def create_ledger(self):
        import advisor_quota
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE advisor_requests(scope TEXT NOT NULL,request_hash TEXT NOT NULL,started REAL NOT NULL,expires REAL NOT NULL,day INTEGER NOT NULL,state TEXT NOT NULL,result TEXT,PRIMARY KEY(scope,request_hash))')
            db.execute('CREATE TABLE advisor_budget(day INTEGER PRIMARY KEY,calls INTEGER NOT NULL)')
            advisor_quota.install(db)
        self.path.chmod(0o600)

    def status(self, model):
        if self.status_override is not None:return self.status_override
        return {'model':model,'status':self.states[model], 'observed_at':self.now,
                'valid_until':self.now+300, 'source':'trusted-model-status'}

    def exchange(self, model, req):
        self.calls.append(model)
        return {'request_sha256':review_request(req)['request_sha256'], 'response':candidate()}

    def make_router(self, **overrides):
        values = dict(exchange=self.exchange, availability=self.status,
                      safety=lambda model,digest:dict(self.allowed), scope=lambda:self.scope,
                      clock=lambda:self.now)
        values.update(overrides)
        return Router(self.path, **values)

    def req(self, number=0):return replace(request(), target_id='incident-'+str(number))
    def records(self):
        with sqlite3.connect(self.path) as db:
            return db.execute('SELECT state,result,expires FROM advisor_requests').fetchall()
    def spent(self):
        with sqlite3.connect(self.path) as db:
            return db.execute('SELECT coalesce(sum(calls),0) FROM advisor_budget').fetchone()[0]

    def test_primary_reserve_primary_without_probes_across_restarts(self):
        self.router(self.req(0)); self.now+=61
        self.states[Router.PRIMARY]='model-unavailable'
        self.make_router()(self.req(1)); self.now+=61
        self.states[Router.PRIMARY]='available'
        self.make_router()(self.req(2))
        self.assertEqual(self.calls,[Router.PRIMARY,Router.RESERVE,Router.PRIMARY])
        self.assertEqual(self.spent(),3)
        self.assertEqual([json.loads(r[1])['model'] for r in self.records()],self.calls)

    def test_unknown_stale_mismatched_and_quota_status_cannot_select_reserve(self):
        good=self.status(Router.PRIMARY)
        for changes in ({'status':'unknown'}, {'status':'quota-exhausted'}, {'model':Router.RESERVE},
                        {'observed_at':self.now+1}, {'valid_until':self.now},
                        {'valid_until':float('inf')}, {'source':'quota-timer'},
                        {'observed_at':True}, {'valid_until':self.now+301}):
            with self.subTest(changes=changes):
                self.status_override={**good,**changes}
                with self.assertRaises((InvestigationHeld,PermissionError)):self.router(self.req())
        self.assertFalse(self.calls); self.assertEqual(self.spent(),0)

    def test_both_unavailable_hold_before_reservation(self):
        self.states={m:'model-unavailable' for m in self.states}
        with self.assertRaises(InvestigationHeld):self.router(self.req())
        self.assertFalse(self.calls); self.assertEqual(self.spent(),0)

    def test_each_safety_gate_blocks_both_routes(self):
        for primary_status in ('available','model-unavailable'):
            self.states[Router.PRIMARY]=primary_status
            for key in Router.SAFETY_FIELDS:
                for invalid in (False,1,'true',None):
                    with self.subTest(status=primary_status,key=key,invalid=invalid):
                        self.allowed[key]=invalid
                        with self.assertRaises(PermissionError):self.router(self.req())
                        self.allowed[key]=True
        self.assertEqual(self.spent(),0); self.assertFalse(self.calls)

    def test_uncertain_timeout_never_fails_over_even_after_ttl_restart_and_recovery(self):
        def lost(model, req):
            self.calls.append(model); raise TimeoutError('Lost response')
        with self.assertRaises(TimeoutError):self.make_router(exchange=lost)(self.req())
        self.now+=90000
        self.states[Router.PRIMARY]='model-unavailable'
        with self.assertRaises(InvestigationHeld):self.make_router()(self.req(1))
        self.states[Router.PRIMARY]='available'
        with self.assertRaises(InvestigationHeld):self.make_router()(self.req(2))
        self.assertEqual(self.calls,[Router.PRIMARY]); self.assertEqual(self.spent(),1)
        self.assertEqual(self.records()[0][0],'pending')
        # The existing local admission must also respect this retained hold.
        local=LocalInvestigationAdmission(self.path,provider=self.local,
            scope=lambda:self.scope,authorize=lambda:True,clock=lambda:self.now)
        self.assertFalse(local('f'*64))

    def test_provider_error_schema_error_and_auth_errors_do_not_retry(self):
        from advisor_diagnostics import AdvisorFailure
        for number,error in enumerate((AdvisorFailure('http_error','http',http_status=429),
                                       AdvisorFailure('http_error','http',http_status=503),
                                       AdvisorFailure('http_error','http',http_status=401))):
            # A separate journal represents each independent failure fixture.
            with self.subTest(error=error.diagnostic):
                original=self.path; self.path=self.path.parent/('failure-'+str(number)+'.sqlite')
                self.create_ledger()
                def failed(model, req):self.calls.append(model); raise error
                before=len(self.calls)
                with self.assertRaises(AdvisorFailure):self.make_router(exchange=failed)(self.req(number))
                self.assertEqual(len(self.calls),before+1)
                self.assertEqual(self.records()[0][0],'pending'); self.assertEqual(self.spent(),1)
                self.path=original

    def test_invalid_response_binding_and_full_local_schema_remain_held(self):
        def invalid(model, req):
            result=self.exchange(model,req);result['response']['patches'][0]['original_sha256']='0'*64
            return result
        with self.assertRaises(InvestigationHeld):self.make_router(exchange=invalid)(self.req())
        self.assertEqual(self.records()[0][0],'pending')
        self.now+=61
        with self.assertRaises(InvestigationHeld):self.router(self.req(1))
        self.assertEqual(self.spent(),1); self.assertEqual(len(self.calls),1)

    def test_duplicate_is_not_replayed_after_model_or_session_change(self):
        self.router(self.req());self.now+=61
        self.states[Router.PRIMARY]='model-unavailable';self.scope='a'*32+':'+'c'*32
        with self.assertRaises(InvestigationHeld):self.make_router()(self.req())
        self.assertEqual(len(self.calls),1);self.assertEqual(self.spent(),1)

    def test_shared_quota_hold_is_not_bypassed_using_reserve(self):
        import advisor_quota
        with sqlite3.connect(self.path) as db:
            advisor_quota.record(db,'groq-free:'+Router.PRIMARY,self.now,
                                 {'http_status':429,'retry_after_seconds':200})
        self.states[Router.PRIMARY]='model-unavailable'
        with self.assertRaises(InvestigationHeld):self.router(self.req())
        self.assertFalse(self.calls);self.assertEqual(self.spent(),0)

    def test_budget_and_pacing_are_shared_across_models(self):
        self.router(self.req())
        self.states[Router.PRIMARY]='model-unavailable'
        with self.assertRaises(InvestigationHeld):self.router(self.req(1))
        self.now+=61
        with self.assertRaises(InvestigationHeld):self.make_router(daily_calls=1)(self.req(1))
        self.assertEqual(self.spent(),1);self.assertEqual(len(self.calls),1)

    def test_concurrent_distinct_requests_have_one_dispatch(self):
        entered=threading.Event();release=threading.Event()
        def delayed(model, req):
            entered.set()
            if not release.wait(5):raise RuntimeError('Test rendezvous failed')
            return self.exchange(model,req)
        with ThreadPoolExecutor(2) as pool:
            first=pool.submit(self.make_router(exchange=delayed),self.req())
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(InvestigationHeld):self.make_router()(self.req(1))
            finally:release.set()
            first.result(timeout=5)
        self.assertEqual(len(self.calls),1);self.assertEqual(self.spent(),1)

    def test_revocation_after_reservation_retains_budget_without_dispatch(self):
        checks=[]
        def guard(model,digest):
            checks.append(model)
            if len(checks)==3:return {**self.allowed,'authorized':False}
            return dict(self.allowed)
        with self.assertRaises(PermissionError):self.make_router(safety=guard)(self.req())
        self.assertEqual(self.spent(),1);self.assertFalse(self.calls)
        self.assertEqual(self.records()[0][0],'pending')

    def test_missing_ledger_does_not_create_new_history(self):
        self.path=self.path.parent/'missing.sqlite'
        with self.assertRaises(ValueError):self.make_router()
        self.assertFalse(self.path.exists())

    def test_existing_loop_accepts_router_and_independent_checks_without_write_authority(self):
        loop=InvestigationLoop(None,reviewed_exchange=self.router,
            lab_profile=lambda req:'a'*64, max_model_calls=3,max_probe_calls=2,
            authorize=lambda req:True,reproduce=lambda req:Evaluation(False,1,('mismatch',)),
            probes={'reproduce':lambda req:Evaluation(False,1,('mismatch',))},
            evaluate_candidate=lambda req,patches:Evaluation(True,2),
            independent_acceptance=lambda req,patches:Evaluation(True,3))
        result=loop.run(self.req())
        self.assertEqual(result['status'],'accepted-proposal')
        self.assertFalse(result['writes_authorized']);self.assertFalse(result['changes_applied'])
        self.assertEqual(self.calls,[Router.PRIMARY])
        self.assertEqual(result['inference_mode'],'guarded-primary-reserve-exchange')

    def test_primary_recovery_requires_fresh_evidence_not_elapsed_time(self):
        self.states[Router.PRIMARY]='model-unavailable'
        self.router(self.req())
        old=self.status(Router.PRIMARY)
        self.now+=301
        self.status_override=old
        with self.assertRaises(InvestigationHeld):self.make_router()(self.req(1))
        self.assertEqual(self.calls,[Router.RESERVE])

    def test_routed_loop_requires_measured_lab_profile(self):
        with self.assertRaises(InvestigationHeld):
            InvestigationLoop(None,reviewed_exchange=self.router,max_model_calls=3,max_probe_calls=2,
                authorize=lambda req:True,reproduce=lambda req:Evaluation(False,1,('mismatch',)),
                probes={},evaluate_candidate=lambda req,patches:Evaluation(True,1),
                independent_acceptance=lambda req,patches:Evaluation(True,1))

    def test_independent_rejection_does_not_invoke_reserve(self):
        loop=InvestigationLoop(None,reviewed_exchange=self.router,
            lab_profile=lambda req:'a'*64,max_model_calls=3,max_probe_calls=2,
            authorize=lambda req:True,reproduce=lambda req:Evaluation(False,1,('mismatch',)),
            probes={'reproduce':lambda req:Evaluation(False,1,('mismatch',))},
            evaluate_candidate=lambda req,patches:Evaluation(True,1),
            independent_acceptance=lambda req,patches:Evaluation(False,1,('hidden-check',)))
        result=loop.run(self.req())
        self.assertEqual(result['reason'],'independent-acceptance-failed')
        self.assertEqual(self.calls,[Router.PRIMARY]);self.assertEqual(self.spent(),1)

    def test_root_admission_exception_keeps_intent_and_never_dispatches_reserve(self):
        def root_held(model, req):raise PermissionError('Authoritative root gate held')
        with self.assertRaises(PermissionError):self.make_router(exchange=root_held)(self.req())
        self.assertFalse(self.calls);self.assertEqual(self.spent(),1)
        self.assertEqual(self.records()[0][0],'pending')

    def test_rolling_limit_does_not_reset_at_utc_day_boundary(self):
        self.now=172790
        self.router(self.req());self.now+=61
        with self.assertRaises(InvestigationHeld):self.make_router(daily_calls=1)(self.req(1))
        self.assertEqual(len(self.calls),1);self.assertEqual(self.spent(),1)

    def test_retained_unknown_counts_remain_spent_across_midnight(self):
        self.now=172810
        with sqlite3.connect(self.path) as db:
            db.execute('INSERT INTO advisor_budget VALUES(?,?)',(1,8))
        with self.assertRaises(InvestigationHeld):self.router(self.req())
        self.assertEqual(self.spent(),8);self.assertFalse(self.calls)

    def test_retained_provider_reference_cannot_mutate_validated_response(self):
        captured=[];checks=[]
        def exchange(model, req):
            value=self.exchange(model, req);captured.append(value);return value
        def guard(model,digest):
            checks.append(model)
            if captured:
                captured[0]['response']['patches'][0]['original_sha256']='0'*64
            return dict(self.allowed)
        result=self.make_router(exchange=exchange,safety=guard)(self.req())
        self.assertNotEqual(result['response']['patches'][0]['original_sha256'],'0'*64)
        self.assertEqual(self.spent(),1)
