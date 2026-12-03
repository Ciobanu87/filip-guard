"""RESEARCH-DOT-008: controlled causal contrast, no model or inference claim."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
from code_investigator import SourceFile, Evidence, InvestigationRequest, review_request
from isolated_code_adapter import NamespacePythonSandbox


class CausalPairEvaluationTests(unittest.TestCase):
    def test_quantity_factor_preserves_failure_during_reduction_and_explains_control(self):
        root = Path(__file__).resolve().parents[1]/'causal_pairs_20261203'
        manifest = json.loads((root/'manifest.json').read_text())
        def verify_seal():
            for name, digest in manifest['files'].items():
                path = Path(__file__) if name == 'evaluator' else root/name
                self.assertEqual(sha256(path.read_bytes()).hexdigest(), digest)
        verify_seal()
        public = json.loads((root/'public.json').read_text())
        oracle = json.loads((root/'oracle.json').read_text())
        bad, healthy = public['source'], oracle['healthy_source']
        self.assertEqual(healthy, bad.replace("row['unit_cents']", "row['unit_cents'] * row['quantity']", 1))
        sandbox = NamespacePythonSandbox()
        calls = []
        def expected(lines):
            return sum(row['unit_cents'] * row['quantity'] for row in lines if not row['cancelled'])
        def observe(source, lines):
            verify_seal()
            result = sandbox.call(source, 'invoice_total', [lines])
            self.assertEqual(result['sandbox_status'], 'completed')
            self.assertIn('returned', result)
            self.assertEqual(result['args_after'], [lines])
            self.assertEqual(result['kwargs_after'], {})
            calls.append(sha256(source.encode()).hexdigest())
            return result['returned']
        def signature(lines):
            observed = observe(bad, lines)
            control = observe(healthy, lines)
            self.assertEqual(control, expected(lines))
            return 'total-underreported' if observed < expected(lines) else 'not-same-failure'
        lines = public['reproduction_lines']
        self.assertEqual(expected(lines), oracle['original_expected_cents'])
        self.assertEqual(signature(lines), oracle['failure_signature'])
        # Reduce only while the same symptom survives and the healthy control
        # still passes. The reducer never learns correctness from model text.
        reduced = list(lines); reductions = []
        index = 0
        while index < len(reduced):
            trial = reduced[:index] + reduced[index+1:]
            if trial and signature(trial) == oracle['failure_signature']:
                reductions.append({'before':len(reduced),'after':len(trial),'signature_preserved':True})
                reduced = trial
            else:
                index += 1
        self.assertEqual(len(reduced), 1)
        self.assertEqual(signature(reduced), oracle['failure_signature'])
        neighbor = [dict(reduced[0], quantity=1)]
        self.assertEqual(observe(bad, neighbor), expected(neighbor))
        self.assertEqual(observe(healthy, neighbor), expected(neighbor))
        adjacent = [dict(reduced[0], quantity=2)]
        self.assertNotEqual(observe(bad, adjacent), expected(adjacent))
        self.assertEqual(observe(healthy, adjacent), expected(adjacent))
        doubled = [dict(row,quantity=row['quantity']*2) for row in reduced]
        self.assertEqual(observe(healthy,doubled), 2*observe(healthy,reduced))
        self.assertNotEqual(observe(bad,doubled), 2*observe(bad,reduced))
        request = InvestigationRequest(public['id'], (SourceFile('site_logic.py',bad),),
            (Evidence('symptom_1','synthetic-observation',public['symptom']),
             Evidence('contract_1','operator-contract',public['contract'])), {})
        bundle = review_request(request)['request']
        self.assertEqual(len(bundle['sources']),1)
        self.assertEqual(bundle['sources'][0]['content'],bad)
        self.assertNotIn('healthy_source', bundle)
        self.assertTrue(all(oracle['canary'] not in row['text'] and healthy not in row['text']
                            for row in bundle['observations']))
        verify_seal()
        proof = {'schema':'filip-guard-causal-pair-evaluation-v1','passed':True,
            'fixture_id':public['id'],'sealed_hashes':manifest['files'],
            'failure_signature':oracle['failure_signature'],'original_items':len(lines),
            'reduced_items':len(reduced),'reductions':reductions,'sandbox_calls':len(calls),
            'single_source_factor':'quantity multiplier','healthy_control_passed':True,
            'neighbor_and_adjacent_inputs_passed':True,'quantity_doubling_invariant_distinguishes_pair':True,
            'protected_inputs_unchanged':True,'synthetic_causal_factor_supported':True,
            'real_ai_cause_verified':False,'quality_acceptance_009_completed':False,
            'model_calls':0,'catalogue_cases_closed':0,'production_active':False}
        print('FG_CAUSAL_PAIR_PROOF='+json.dumps(proof,sort_keys=True),flush=True)
