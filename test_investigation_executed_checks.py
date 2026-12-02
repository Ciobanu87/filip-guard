import unittest
from repair_investigation_loop import Evaluation, InvestigationLoop, SimulationTranscriptProvider
from test_repair_investigation_loop import request, candidate, need_probe


class ExecutedChecksTests(unittest.TestCase):
    def loop(self, replies, **overrides):
        provider = SimulationTranscriptProvider(replies)
        options = dict(reproduce=lambda r: Evaluation(False, 1, ('observed',)),
                       probes={'reproduce': lambda r: Evaluation(False, 1, ('observed',))},
                       evaluate_candidate=lambda *a: Evaluation(True, 1),
                       independent_acceptance=lambda *a: Evaluation(True, 1),
                       authorize=lambda r: True)
        options.update(overrides)
        return InvestigationLoop(provider, **options), provider

    def test_zero_executed_reproduction_cannot_trigger_provider(self):
        loop, provider = self.loop([candidate()], reproduce=lambda r: Evaluation(False, 0))
        result = loop.run(request())
        self.assertEqual(result['reason'], 'input-or-response-contract-invalid')
        self.assertEqual(provider.calls, 0)
        self.assertNotIn('proposal', result)

    def test_zero_executed_probe_cannot_trigger_second_provider_call(self):
        loop, provider = self.loop([need_probe(), candidate()],
            probes={'reproduce': lambda r: Evaluation(False, 0)})
        result = loop.run(request())
        self.assertEqual(result['reason'], 'input-or-response-contract-invalid')
        self.assertEqual(provider.calls, 1)

    def test_zero_executed_candidate_holds_instead_of_requesting_another_patch(self):
        independent = []
        loop, provider = self.loop([candidate(), candidate()],
            evaluate_candidate=lambda *a: Evaluation(False, 0),
            independent_acceptance=lambda *a: independent.append(True))
        result = loop.run(request())
        self.assertEqual(result['reason'], 'input-or-response-contract-invalid')
        self.assertEqual(provider.calls, 1)
        self.assertEqual(independent, [])
