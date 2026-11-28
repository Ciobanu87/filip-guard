"""Actual isolated execution job, separate from fast provider contract tests."""
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


if __name__=='__main__':
    suite=unittest.defaultTestLoader.discover(str(Path(__file__).parent),pattern='test_*.py')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    successful=result.wasSuccessful() and result.testsRun==13 and not result.skipped
    print(json.dumps({'status':'isolated-code-repair-passed' if successful else 'isolated-code-repair-failed',
        'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
        'skipped':len(result.skipped),'captured_candidate_cases':4,
        'fresh_inference_performed':False,'autonomous_runtime_inference_proven':False,
        'production_active':False,'groq_calls':0,'smtp_messages':0,'b2_calls':0}))
    raise SystemExit(0 if successful else 1)
