"""Synthetic safety contracts only; no WooCommerce/Magento/PrestaShop repair claims."""
from dataclasses import replace
from hashlib import sha256
import unittest
from unittest.mock import patch
from repair_safety_admission import SafetyAssessment
from test_common_autofix import CommonAutoFixTests


class RemainingSyntheticContracts(CommonAutoFixTests):
    def late_evidence_withdrawal(self, flag, records):
        phases = []
        def assess(original, candidate, evidence, phase):
            phases.append(phase)
            result = SafetyAssessment(original.revision, sha256(candidate.encode()).hexdigest(),
                                      True, True, True, True, 'no-interruption', True)
            return replace(result, **{flag: not records})
        self.engine.safety_assessor = assess
        plan, token = self.approved()
        original = self.adapter.current
        read = self.backups.get_backup
        def changed_after_backup(*args):
            result = read(*args)
            records.append('synthetic-new-evidence')
            return result
        with patch.object(self.backups, 'get_backup', side_effect=changed_after_backup):
            with self.assertRaises(PermissionError):
                self.apply(plan, token)
        self.assertIn('prewrite', phases)
        self.assertEqual(self.adapter.current, original)
        self.assertEqual(self.adapter.writes, [])
        restarted = self.new_engine()
        restarted.safety_assessor = assess
        review = restarted.recovery_review(plan, actor=7, session='s' * 43)
        self.assertFalse(review['automatic_retry_allowed'])
        self.assertFalse(review['mutations_authorized'])
        self.assertTrue(review['backup_revalidation_required'])
        self.assertEqual(records, ['synthetic-new-evidence'])

    def test_ops007_clean_baseline_withdrawn_after_backup_blocks_restore(self):
        self.late_evidence_withdrawal('isolated_tests_passed', [])

    def test_platform006_new_transaction_invalidates_recovery_before_write(self):
        self.late_evidence_withdrawal('recovery_feasible', [])

    def uncertain_external_effect(self, label):
        effects = []
        plan, token = self.approved()
        compare = self.adapter.compare_and_swap
        def lost_receipt(*args, **kwargs):
            compare(*args, **kwargs)
            effects.append(label)
            raise TimeoutError('synthetic receipt unavailable')
        with patch.object(self.adapter, 'compare_and_swap', side_effect=lost_receipt):
            result = self.apply(plan, token)
        self.assertEqual(result['status'], 'outcome_unknown')
        restarted = self.new_engine()
        with patch.object(self.backups, 'create_backup', wraps=self.backups.create_backup) as backup:
            self.assertEqual(self.apply(plan, token, restarted), result)
            # A fresh plan is not allowed to clear the old uncertain resource hold.
            self.engine = restarted
            other = restarted.propose(self.adapter.current.target, 'second candidate',
                                      {'synthetic': label}, **self.identity)['plan_id']
            other_token = restarted.approve(other, confirmed=True, **self.identity)
            with self.assertRaises(PermissionError):
                self.apply(other, other_token)
            backup.assert_not_called()
        review = restarted.recovery_review(plan, actor=7, session='s' * 43)
        self.assertFalse(review['operation_outcome_proven'])
        self.assertFalse(review['automatic_retry_allowed'])
        self.assertEqual(effects, [label])
        self.assertEqual(len(self.adapter.writes), 1)

    def test_woo005_synthetic_fulfillment_receipt_loss_blocks_replay_and_new_plan(self):
        self.uncertain_external_effect('synthetic-fulfillment')

    def test_platform008_synthetic_ack_loss_blocks_replay_and_new_plan(self):
        self.uncertain_external_effect('synthetic-queue-ack')


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(RemainingSyntheticContracts(name)
                             for name in RemainingSyntheticContracts.__dict__
                             if name.startswith('test_'))
