import subprocess
import time
import unittest
from unittest.mock import patch
from code_investigator import investigation_time_budget
from isolated_code_adapter import NamespacePythonSandbox
from polyglot_code_lab import PolyglotSandbox


class InvestigationRunnerDeadlineTests(unittest.TestCase):
    def exercise(self, invoke):
        children = []; spawn = subprocess.Popen
        def capture(*args, **kwargs):
            child = spawn(*args, **kwargs); children.append(child); return child
        began = time.monotonic()
        with patch('isolated_code_adapter.subprocess.Popen',side_effect=capture):
            try:
                with investigation_time_budget(began+0.3):
                    result = invoke()
                    self.assertEqual(result['sandbox_status'],'timeout')
            except TimeoutError:
                pass
        self.assertTrue(children)
        self.assertTrue(all(child.poll() is not None for child in children))
        self.assertLess(time.monotonic()-began,2)

    def test_running_sandbox_is_killed_and_reaped_at_shared_deadline(self):
        self.exercise(lambda:NamespacePythonSandbox(seconds=6).call('def hang():\n while True: pass\n','hang'))

    def test_javascript_runner_obeys_shared_deadline(self):
        self.exercise(lambda:PolyglotSandbox(seconds=6).call('javascript','module.exports.hang=()=>{while(true){}};','hang'))

    def test_php_runner_obeys_shared_deadline(self):
        self.exercise(lambda:PolyglotSandbox(seconds=6).call('php','<?php function hang(){while(true){}}','hang'))
