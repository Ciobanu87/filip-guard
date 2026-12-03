"""Trusted disposable benchmark orchestration, not an inference provider.

Defects, test oracles and reviewed model responses are separate inputs. This
module contains no case-specific repair or expected replacement. Tests stay in
the trusted parent; only source plus function arguments enter the code sandbox.
No production factory, credentials, provider calls or service activation.
"""
from contextlib import contextmanager
import ast
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
import sys
import threading
import types
import unittest

from code_investigator import InvestigationRequest, SourceFile, Evidence, validate_response
from common_autofix import CommonAutoFix

_MODULE_LOCK=threading.RLock()
from isolated_code_adapter import NamespacePythonSandbox


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


def test_source(source, checks, *, sandbox=None):
    """checks is trusted operator benchmark code, NEVER model output."""
    with _MODULE_LOCK:
        return _test_source(source,checks,sandbox=sandbox)


def _test_source(source, checks, *, sandbox=None):
    sandbox=sandbox or NamespacePythonSandbox()
    module=types.ModuleType('site_logic')
    errors={'ValueError':ValueError,'TypeError':TypeError,'KeyError':KeyError,
            'IndexError':IndexError,'ZeroDivisionError':ZeroDivisionError,
            'RuntimeError':RuntimeError,'PermissionError':PermissionError}
    def remote(name):
        def call(*args,**kwargs):
            result=sandbox.call(source,name,args,kwargs)
            if result.get('sandbox_status')!='completed':raise RuntimeError('Candidate exceeded sandbox deadline')
            if 'error_type' in result:raise errors.get(result['error_type'],RuntimeError)('Isolated candidate error')
            expected_args=[{'__fg_sqlite_dump__':'\n'.join(v.iterdump())} if isinstance(v,sqlite3.Connection) else v for v in args]
            if canonical(result['args_after'])!=canonical(expected_args) or canonical(result['kwargs_after'])!=canonical(kwargs):
                raise AssertionError('Candidate changed protected verification input')
            return result['returned']
        return call
    try:names=[n.name for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)]
    except SyntaxError:return {'passed':False,'tests':0,'failures':0,'errors':1,'diagnostic':'syntax-error'}
    for name in names:
        if not name.startswith('_'):setattr(module,name,remote(name))
    previous=sys.modules.get('site_logic')
    sys.modules['site_logic']=module
    namespace={'__name__':'trusted_acceptance_checks'}
    try:
        exec(compile(checks,'<trusted-acceptance>','exec'),namespace)
        classes=[value for value in namespace.values() if isinstance(value,type)
                 and issubclass(value,unittest.TestCase)]
        suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in classes)
        result=unittest.TextTestRunner(stream=io.StringIO(),verbosity=0).run(suite)
    finally:
        if previous is None:sys.modules.pop('site_logic',None)
        else:sys.modules['site_logic']=previous
    return {'passed':result.wasSuccessful() and result.testsRun>0 and not result.skipped,
            'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
            'skipped':len(result.skipped)}


def investigation(case, baseline):
    return InvestigationRequest(target_id=case['id'],
        sources=(SourceFile(case['source_path'],case['source']),),
        observations=(Evidence('contract_1','operator-contract',case['operator_contract']),
                      Evidence('failure_1','isolated-reproduction',canonical(baseline)),
                      Evidence('public_checks_1','public-reproduction-test',case['public_checks'])),
        probes={'reproduce':'Run the trusted public reproduction against the unchanged isolated snapshot.'})


def _measured_checks(result, *, passed):
    """Require executed, consistent checks on every lab path, including restore."""
    if type(result) is not dict or result.get('passed') is not passed:
        return False
    counts = [result.get(name) for name in ('tests', 'failures', 'errors')]
    if any(type(n) is not int or n < 0 for n in counts):
        return False
    tests, failures, errors = counts
    return tests > 0 and failures + errors <= tests and ((failures + errors == 0) is passed)


class IsolatedCodeRepair:
    """One operator-owned laboratory source and frozen acceptance oracles.

    A valid model response alone never reaches approval. Both reproduction and
    independent preflight must run in the namespace sandbox before a plan exists.
    Existing CommonAutoFix supplies approvals/backup/CAS/rollback/journaling.
    """
    def __init__(self, database, backups, adapter, public_checks, independent_checks, *, authorize):
        self.adapter=adapter
        self.public=public_checks;self.independent=independent_checks
        self._original=adapter.read(adapter.target).content
        self.engine=CommonAutoFix(database,backups,adapter,self.verify,authorize=authorize)

    def verify(self, original, written, phase):
        if phase=='rollback':
            # Rollback restores the reviewed broken source, not a fictitious
            # functional success. The baseline reproduction must fail again.
            return written.content==self._original and _measured_checks(test_source(written.content,self.public), passed=False)
        return (_measured_checks(test_source(written.content,self.public), passed=True)
                and _measured_checks(test_source(written.content,self.independent), passed=True))

    def prepare(self, request, envelope, *, actor, session, now=None):
        self.engine._authorize(actor,session,self.adapter.target)
        if (type(envelope) is not dict or set(envelope)!={'protocol','request_sha256','response'}
                or envelope['protocol']!='filip-guard-reviewed-code-exchange-v1'):
            raise PermissionError('Reviewed exchange envelope required')
        result=validate_response(request,envelope['response'],request_sha256=envelope['request_sha256'])
        if result['status']!='proposed_patch' or len(result['patches'])!=1:
            raise PermissionError('Single-source reviewed patch required')
        source=request.sources[0];patch=result['patches'][0]
        current=self.adapter.read(self.adapter.target)
        if (len(request.sources)!=1 or source.path!=current.resource or source.content!=current.content
                or patch['path']!=current.resource):
            raise PermissionError('Investigation no longer matches source')
        baseline=test_source(current.content,self.public)
        self.engine._authorize(actor,session,self.adapter.target)
        if not _measured_checks(baseline, passed=False):raise PermissionError('No executed defect reproduction')
        candidate=test_source(patch['replacement'],self.public)
        self.engine._authorize(actor,session,self.adapter.target)
        acceptance=test_source(patch['replacement'],self.independent)
        self.engine._authorize(actor,session,self.adapter.target)
        from common_autofix import unchanged
        unchanged(current,self.adapter.read(self.adapter.target))
        if not _measured_checks(candidate, passed=True) or not _measured_checks(acceptance, passed=True):
            raise PermissionError('Independent isolated preflight rejected patch')
        evidence={'request_sha256':result['request_sha256'],'hypotheses':result['hypotheses'],
            'public_checks_sha256':sha256(self.public.encode()).hexdigest(),
            'independent_checks_sha256':sha256(self.independent.encode()).hexdigest(),
            'baseline':baseline,'candidate':candidate,'acceptance':acceptance,
            'inference_mode':result['inference_mode'],'inference_independently_attested':False}
        plan=self.engine.propose(self.adapter.target,patch['replacement'],evidence,
            actor=actor,session=session,now=now)
        return {'plan':plan,'evidence':evidence,'inference_independently_attested':False,
                'autonomous_repair_demonstrated':False}
