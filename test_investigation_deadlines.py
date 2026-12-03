import sqlite3
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from code_investigator import (CodeInvestigator, InvestigationHeld,
    investigation_time_budget, investigation_timeout)
from repair_investigation_loop import Evaluation, InvestigationLoop, SimulationTranscriptProvider
from test_repair_investigation_loop import request, candidate


class InvestigationDeadlineTests(unittest.TestCase):
    def test_existing_routing_ledger_reads_and_writes_clip_sqlite_busy_timeout(self):
        from test_primary_reserve_investigation import PrimaryReserveTests
        fixture = PrimaryReserveTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        connect = sqlite3.connect; observed = []
        def capture(*args, **kwargs):
            observed.append(kwargs.get('timeout', 5))
            return connect(*args, **kwargs)
        with patch('sqlite3.connect', side_effect=capture):
            with investigation_time_budget(2, lambda: 0):
                fixture.router(fixture.req())
        self.assertTrue(observed)
        self.assertTrue(all(0 < value <= 2 for value in observed), observed)
        self.assertEqual(len(fixture.calls), 1)  # Existing offline fake exchange.

    def test_nested_budget_only_shrinks_and_does_not_leak_between_runs(self):
        now = [0.0]
        with investigation_time_budget(10, lambda: now[0]):
            self.assertEqual(investigation_timeout(20), 10)
            now[0] = 3
            self.assertEqual(investigation_timeout(20), 7)
            with investigation_time_budget(5, lambda: now[0]):
                self.assertEqual(investigation_timeout(20), 2)
            self.assertEqual(investigation_timeout(20), 7)
        self.assertEqual(investigation_timeout(20), 20)

    def loop(self, reproduce, provider, clock=time.monotonic, seconds=10):
        return InvestigationLoop(provider, reproduce=reproduce, probes={'reproduce':reproduce},
            evaluate_candidate=lambda *a:Evaluation(True,1),
            independent_acceptance=lambda *a:Evaluation(True,1), authorize=lambda r:True,
            clock=clock,max_seconds=seconds)

    def test_provider_receives_remaining_timeout_instead_of_fixed_twenty(self):
        now = [0.0]; observed = []
        provider = SimulationTranscriptProvider([candidate()]); generate = provider.generate
        def capture(*args, **kwargs):
            observed.append(kwargs['timeout']); return generate(*args, **kwargs)
        provider.generate = capture
        def reproduce(r): now[0] = 7; return Evaluation(False,1,('boundary',))
        result = self.loop(reproduce,provider,clock=lambda:now[0]).run(request())
        self.assertEqual(result['status'],'accepted-proposal')
        self.assertEqual(observed,[3])

    def test_insufficient_provider_window_does_not_launch(self):
        now = [0.0]; provider = SimulationTranscriptProvider([candidate()])
        def reproduce(r): now[0] = 9.5; return Evaluation(False,1,('boundary',))
        result = self.loop(reproduce,provider,clock=lambda:now[0]).run(request())
        self.assertEqual(result['reason'],'time-budget'); self.assertEqual(provider.calls,0)

    def test_expired_budget_cannot_reserve_inference(self):
        from advisor_provider import OllamaProvider
        now = [0.0]; reserved = []
        provider = OllamaProvider('qwen3:0.6b')
        investigator = CodeInvestigator(provider,local_inference_authorized=True,
            call_admission=lambda digest:reserved.append(digest) or True)
        with patch.object(provider,'generate') as generate:
            with investigation_time_budget(1,lambda:now[0]):
                now[0] = 1
                with self.assertRaises(TimeoutError):investigator.investigate(request())
            generate.assert_not_called()
        self.assertEqual(reserved,[])

    def test_expiry_after_reservation_retains_persistent_hold_without_dispatch(self):
        from test_local_investigation_loop import LocalLoopTests
        contract = LocalLoopTests(); contract.setUp(); self.addCleanup(contract.doCleanups)
        original = contract.admission(); now = [0.0]
        def reserve(digest):
            accepted = original(digest); now[0] = 5; return accepted
        investigator = CodeInvestigator(contract.provider,local_inference_authorized=True,call_admission=reserve)
        with patch.object(contract.provider,'generate') as generate:
            with investigation_time_budget(5,lambda:now[0]):
                with self.assertRaises(TimeoutError):investigator.investigate(request())
            generate.assert_not_called()
        with sqlite3.connect(contract.path) as db:
            self.assertEqual(db.execute('SELECT state FROM advisor_requests').fetchall(),[('pending',)])
            self.assertEqual(db.execute('SELECT calls FROM advisor_budget').fetchall(),[(1,)])
        with self.assertRaises(InvestigationHeld):
            CodeInvestigator(contract.provider,local_inference_authorized=True,
                call_admission=original).investigate(request())

    def test_stalled_callback_is_interrupted_before_its_next_instruction(self):
        finished = []; provider = SimulationTranscriptProvider([candidate()])
        def stall(r):
            time.sleep(3); finished.append(True); return Evaluation(False,1,('boundary',))
        started = time.monotonic()
        result = self.loop(stall,provider,seconds=1).run(request())
        self.assertEqual(result['reason'],'time-budget')
        self.assertLess(time.monotonic()-started,2.5)
        self.assertEqual(finished,[]); self.assertEqual(provider.calls,0)

    def test_thread_cannot_silently_run_unbounded_callback(self):
        def attempt():
            with investigation_time_budget(time.monotonic()+1):return True
        with ThreadPoolExecutor(1) as pool:
            with self.assertRaises(InvestigationHeld):pool.submit(attempt).result()

    def test_expired_runner_has_only_one_three_second_reap_allowance(self):
        import subprocess
        from unittest.mock import Mock
        from isolated_code_adapter import NamespacePythonSandbox
        process = Mock(pid=123456789)
        process.communicate.side_effect = subprocess.TimeoutExpired('synthetic runner', 1)
        with patch('isolated_code_adapter.subprocess.Popen',return_value=process), \
             patch('isolated_code_adapter.os.killpg'), \
             patch('isolated_code_adapter.shutil.which',return_value='/usr/bin/unshare'):
            result = NamespacePythonSandbox().call('def compute(): return 1','compute')
        self.assertEqual(result['sandbox_status'],'timeout')
        self.assertEqual(process.wait.call_count,1)
        process.wait.assert_called_with(timeout=3)
