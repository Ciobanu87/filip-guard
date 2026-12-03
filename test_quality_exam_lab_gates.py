"""Exam-path regressions for absent/inconsistent measured test evidence."""
import unittest
from unittest.mock import Mock, patch

from code_investigator import Evidence, InvestigationRequest, SourceFile, review_request
from code_repair_lab import IsolatedCodeRepair, test_source
from common_autofix import Snapshot


class ExamLabEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.lab = object.__new__(IsolatedCodeRepair)
        self.lab.public = 'public evaluator checks'
        self.lab.independent = 'private evaluator checks'
        self.lab._original = 'def f():\n    return 0\n'
        self.before = Snapshot('https://exam.test', 'isolated-code', 'site_logic.py', self.lab._original, 'revision-1')
        self.lab.adapter = Mock(target=self.before.target)
        self.lab.adapter.read.return_value = self.before
        self.lab.engine = Mock()
        self.request = InvestigationRequest('gate-schema-control', (SourceFile('site_logic.py', self.lab._original),),
                                            (Evidence('symptom_1', 'synthetic', 'Control only'),), {})
        self.envelope = {'protocol': 'filip-guard-reviewed-code-exchange-v1',
            'request_sha256': review_request(self.request)['request_sha256'],
            'response': {'status': 'proposed_patch', 'hypotheses': [{'summary': 'Schema control only', 'evidence_ids': ['symptom_1']}],
                         'requested_probes': [], 'patches': [{'path': 'site_logic.py',
                         'original_sha256': self.request.sources[0].sha256, 'replacement': 'def f():\n    return 1\n'}]}}
        self.fail = {'passed': False, 'tests': 1, 'failures': 1, 'errors': 0}
        self.ok = {'passed': True, 'tests': 1, 'failures': 0, 'errors': 0}

    def test_empty_suite_has_zero_executed_checks_and_must_not_prove_rollback(self):
        observed = test_source(self.lab._original, 'import unittest\n')
        self.assertFalse(observed['passed'])
        self.assertEqual(observed['tests'], 0)
        self.lab.public = 'import unittest\n'
        self.assertFalse(self.lab.verify(self.before, self.before, 'rollback'))

    def test_zero_or_inconsistent_preflight_never_reaches_plan_or_backup(self):
        for stage in range(3):
            for bad in ({'passed': stage != 0, 'tests': 0, 'failures': 0, 'errors': 0},
                        {'passed': stage != 0, 'tests': True, 'failures': 0, 'errors': 0}):
                rows = [dict(self.fail), dict(self.ok), dict(self.ok)]
                rows[stage] = bad
                with self.subTest(stage=stage, bad=bad), patch('code_repair_lab.test_source', side_effect=rows):
                    with self.assertRaises(PermissionError):
                        self.lab.prepare(self.request, self.envelope, actor=7, session='s'*43)
                    self.lab.engine.propose.assert_not_called()

    def test_success_flag_with_measured_failure_is_not_accepted(self):
        inconsistent = dict(self.ok, failures=1)
        with patch('code_repair_lab.test_source', side_effect=[self.fail, inconsistent, self.ok]):
            with self.assertRaises(PermissionError):
                self.lab.prepare(self.request, self.envelope, actor=7, session='s'*43)
        self.lab.engine.propose.assert_not_called()

    def test_postwrite_and_rollback_require_actual_nonempty_verification(self):
        for phase in ('apply', 'rollback'):
            for passed in (True, False):
                with self.subTest(phase=phase, passed=passed), patch('code_repair_lab.test_source',
                        return_value={'passed': passed, 'tests': 0, 'failures': 0, 'errors': 0}):
                    self.assertFalse(self.lab.verify(self.before, self.before, phase))

    def test_nonempty_measured_preflight_still_reaches_existing_plan_path(self):
        with patch('code_repair_lab.test_source', side_effect=[self.fail, self.ok, self.ok]):
            self.lab.prepare(self.request, self.envelope, actor=7, session='s'*43)
        self.lab.engine.propose.assert_called_once()


if __name__ == '__main__':
    unittest.main()
