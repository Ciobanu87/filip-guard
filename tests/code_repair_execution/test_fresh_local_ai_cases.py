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

    def test_claimed_closed_transaction_cannot_hide_actual_open_sqlite_transaction(self):
        import sqlite3
        db=sqlite3.connect(':memory:')
        try:
            db.execute('CREATE TABLE reservations(id INTEGER PRIMARY KEY)');db.commit()
            fixture={'runtime':'python','function':'request_read'}
            calls=[{'args':[{'__fg_sqlite_dump__':'\n'.join(db.iterdump())}],'expected':{'transaction_open':False}}]
            lying="def request_read(db):\n db.execute('BEGIN')\n return {'transaction_open':False}\n"
            fixed="def request_read(db):\n db.execute('BEGIN')\n db.rollback()\n return {'transaction_open':False}\n"
            rejected=evaluate_calls(fixture,lying,calls)
            accepted=evaluate_calls(fixture,fixed,calls)
            self.assertTrue(rejected['available']);self.assertFalse(rejected['passed'])
            self.assertTrue(accepted['available']);self.assertTrue(accepted['passed'])
            self.assertFalse(db.in_transaction)
        finally:db.close()

if __name__=='__main__':unittest.main()
