"""Actual baseline reproduction and input mutation rejection, no model call."""
import importlib.util
from pathlib import Path
import unittest
from maintenance_benchmark import evaluate_calls

class FreshCaseSandboxTests(unittest.TestCase):
    def test_all_newly_generated_sources_reproduce_before_inference(self):
        path=Path(__file__).resolve().parents[1]/'ci_local_model/cases.py'
        spec=importlib.util.spec_from_file_location('fresh_cases_under_test',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        for fixture,hidden in module.generate(34254991):
            with self.subTest(case=fixture['id']):
                result=evaluate_calls(fixture,fixture['source'],fixture['public_calls'])
                self.assertTrue(result['available']);self.assertFalse(result['passed'])
    def test_expected_result_cannot_hide_mutation_of_protected_inputs(self):
        fixture={'runtime':'python','function':'compute'}
        result=evaluate_calls(fixture,'def compute(values):\n values.sort()\n return sum(values)\n',
            [{'args':[[3,1]],'expected':4}])
        self.assertTrue(result['available']);self.assertFalse(result['passed'])

if __name__=='__main__':unittest.main()
