"""New handoff/accounting regressions; no replay of completed repair fixtures."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from quality_exam_preparation import preparation_report, prepare_public_case, prepare_public_exam, reconcile_history


ROOT = Path(__file__).resolve().parent


class QualityExamPreparationTests(unittest.TestCase):
    def setUp(self):
        self.inputs = [json.loads((ROOT / p).read_text()) for p in (
            'reports/ai-comparison-final-metrics-20261201.json',
            'reports/ai-comparison-closure-20261201.json',
            'reports/ai-comparison-live-progress.json')]

    def test_existing_readonly_export_reconciles_without_granting_remaining_budget(self):
        with patch('socket.socket', side_effect=AssertionError('No network')):
            r = preparation_report(ROOT)
        h = r['history']
        self.assertEqual((h['historical_attempts'], h['known_usage_calls'], h['unknown_usage_calls']), (11, 7, 4))
        self.assertEqual((h['known_total_tokens'], h['unknown_reserved_tokens']), (20498, 28384))
        self.assertEqual(h['historical_arithmetic_difference'], 171)
        self.assertEqual(h['authorized_additional_calls'], 0)
        self.assertFalse(h['current_daily_balance_verified'])
        self.assertFalse(h['live_authoritative_ledger_read'])
        self.assertEqual(r['minimum_possible_real_calls'], 3)
        self.assertEqual(r['planning_total_reserved_tokens'], 21288)
        self.assertFalse(r['ready_for_inference_approval'])

    def test_zero_export_activity_is_not_zero_lifetime_calls(self):
        self.assertEqual(self.inputs[0]['real_ai_calls'], 0)
        self.assertEqual(reconcile_history(*self.inputs)['historical_attempts'], 11)

    def test_divergent_saved_counter_is_held_without_choosing_lower_number(self):
        self.inputs[2]['data']['attempts_consumed'] = 10
        with self.assertRaises(ValueError):
            reconcile_history(*self.inputs)

    def test_unknown_usage_cannot_be_zeroed_or_refunded(self):
        self.inputs[0]['models']['gpt-oss-120b']['unknown_conservative_reserved_tokens'] = 0
        with self.assertRaises(ValueError):
            reconcile_history(*self.inputs)

    def test_duplicate_response_cannot_replace_missing_usage(self):
        self.inputs[0]['responses'][2] = deepcopy(self.inputs[0]['responses'][1])
        with self.assertRaises(ValueError):
            reconcile_history(*self.inputs)

    def test_reasoning_is_not_added_twice(self):
        self.inputs[0]['responses'][0][5] += self.inputs[0]['responses'][0][6]
        with self.assertRaises(ValueError):
            reconcile_history(*self.inputs)

    def packet(self):
        # Schema test only, not an exam defect or a captured solution.
        public = {'id': 'handoff-schema-control', 'source': 'def identity(x):\n    return x\n',
            'symptom': 'Synthetic handoff shape only.', 'contract': 'Return the input.',
            'public_checks': 'Public reproduction supplied separately by evaluator.'}
        commitment = {'case_id': public['id'], 'public_sha256': sha256(json.dumps(public,
            sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest(),
            'oracle_sha256': 'a'*64, 'evaluator_sha256': 'b'*64,
            'investigator_freeze_sha256': 'c'*64, 'author': 'Dot',
            'lineage': 'fresh-independent-after-freeze'}
        return public, commitment

    def test_public_handoff_serializes_exact_existing_transport_without_reading_oracle(self):
        public, commitment = self.packet()
        with patch('socket.socket', side_effect=AssertionError('No network')), \
             patch('pathlib.Path.open', side_effect=AssertionError('No private files')):
            r = prepare_public_case(public, commitment, investigator_freeze_sha256='c'*64)
        body = json.dumps(r['payload'], sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
        self.assertEqual(r['payload_sha256'], sha256(body).hexdigest())
        self.assertEqual(r['payload']['max_completion_tokens'], 4096)
        self.assertFalse(r['inference_authorized'])
        self.assertFalse(r['independence_custody_verified'])
        self.assertNotIn('oracle_sha256', body.decode())

    def test_reference_or_hidden_material_attached_to_public_packet_is_rejected(self):
        for field in ('reference_source', 'healthy_source', 'oracle', 'independent_checks'):
            public, commitment = self.packet()
            public[field] = 'must never be serialized'
            with self.assertRaises(ValueError):
                prepare_public_case(public, commitment, investigator_freeze_sha256='c'*64)

    def test_v2_preparation_changes_only_wire_profile_and_grants_no_authority(self):
        public, commitment = self.packet()
        original = deepcopy((public, commitment))
        with patch('socket.socket', side_effect=AssertionError('No network')), \
             patch('pathlib.Path.open', side_effect=AssertionError('No files')):
            old = prepare_public_case(public, commitment, investigator_freeze_sha256='c'*64)
            new = prepare_public_case(public, commitment, investigator_freeze_sha256='c'*64,
                                      profile='documented-v2')
        self.assertEqual((public, commitment), original)
        self.assertEqual(old['request_sha256'], new['request_sha256'])
        self.assertNotEqual(old['payload_sha256'], new['payload_sha256'])
        before, after = deepcopy(old['payload']), deepcopy(new['payload'])
        self.assertEqual(before.pop('reasoning_format'), 'hidden')
        self.assertIs(after.pop('include_reasoning'), False)
        self.assertEqual(before, after)
        for field in ('inference_authorized','independence_custody_verified','input_token_count_verified'):
            self.assertIs(new[field], False)

    def test_v2_batch_propagates_profile_and_remains_unadmitted(self):
        cases = []
        for i in range(3):
            public, commitment = self.packet()
            public['id'] += str(i)
            public['source'] += '# synthetic schema control ' + str(i) + '\n'
            commitment.update(case_id=public['id'], public_sha256=sha256(json.dumps(public,
                sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest())
            cases.append({'public':public,'commitment':commitment})
        with patch('socket.socket', side_effect=AssertionError('No network')):
            result = prepare_public_exam(cases, investigator_freeze_sha256='c'*64,
                                         profile='documented-v2')
        self.assertIs(result['ready_for_inference'], False)
        self.assertEqual(result['automatic_retries'], 0)
        self.assertIs(result['automatic_fallback'], False)
        for packet in result['packets']:
            self.assertIs(packet['payload']['include_reasoning'], False)
            self.assertNotIn('reasoning_format', packet['payload'])
        with self.assertRaises(ValueError):
            prepare_public_exam(cases, investigator_freeze_sha256='c'*64, profile='unknown')

    def test_changed_public_source_and_stale_runner_commitment_are_rejected(self):
        public, commitment = self.packet()
        public['source'] += '# changed\n'
        with self.assertRaises(ValueError):
            prepare_public_case(public, commitment, investigator_freeze_sha256='c'*64)
        public, commitment = self.packet()
        with self.assertRaises(ValueError):
            prepare_public_case(public, commitment, investigator_freeze_sha256='d'*64)

    def test_self_authored_or_unfrozen_case_cannot_be_called_independent(self):
        for key, value in (('author', 'Work'), ('lineage', 'existing-sealed-005')):
            public, commitment = self.packet()
            commitment[key] = value
            with self.assertRaises(ValueError):
                prepare_public_case(public, commitment, investigator_freeze_sha256='c'*64)

    def test_batch_does_not_count_duplicate_sources_or_ids_as_three_defects(self):
        public, commitment = self.packet()
        repeated = [{'public': public, 'commitment': commitment}] * 3
        with self.assertRaises(ValueError):
            prepare_public_exam(repeated, investigator_freeze_sha256='c'*64)
        with self.assertRaises(ValueError):
            prepare_public_exam(repeated[:1], investigator_freeze_sha256='c'*64)


if __name__ == '__main__':
    unittest.main()
