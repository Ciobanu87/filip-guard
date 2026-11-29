from dataclasses import replace
import unittest
import test_common_autofix as fixture
from technical_repair_memory import RepairMemory
from repair_investigation_loop import _reference

class FailureMemoryTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture.CommonAutoFixTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.memory=RepairMemory(self.fixture.root/'memory.sqlite')
        self.plan,self.token=self.fixture.approved()
        self.fields=dict(actor=7,session='s'*43,technology='python',category='boundary regression',
            cause='Candidate failed the independent boundary check',conditions=('python3.12','fixture-v1'),
            lesson='Reject this approach unless boundary regression is resolved',reviewer='operator-review',reviewed=True,now=1000)
    def recover(self):
        self.fixture.verifier=lambda before,after,phase:phase=='rollback'
        self.assertEqual(self.fixture.apply(self.plan,self.token)['status'],'rolled_back')
    def test_reviewed_failure_is_retrieved_as_warning_never_success(self):
        self.recover();self.memory.record_failure(self.fixture.engine,self.plan,**self.fields)
        records=self.memory.retrieve(actor=7,technology='python',query='boundary regression',conditions=('python3.12','fixture-v1'),now=1001)
        self.assertEqual(len(records),1);self.assertEqual(records[0]['outcome'],'validated-failure')
        self.assertFalse(records[0]['reuse_as_success_allowed'])
        self.assertIn('validated-failure',_reference('memory',records[0])[1])
    def test_unapplied_unknown_and_unreviewed_failures_cannot_be_learned(self):
        with self.assertRaises(PermissionError):self.memory.record_failure(self.fixture.engine,self.plan,**self.fields)
        self.fixture.verifier=lambda *args:False
        self.fixture.apply(self.plan,self.token)
        with self.assertRaises(PermissionError):self.memory.record_failure(self.fixture.engine,self.plan,**self.fields)
    def test_failure_requires_privacy_review_and_current_recovery(self):
        self.recover()
        with self.assertRaises(PermissionError):self.memory.record_failure(self.fixture.engine,self.plan,**(self.fields|{'reviewed':False}))
        self.fixture.adapter.current=replace(self.fixture.adapter.current,content='legitimate new edit',revision='4')
        with self.assertRaises(PermissionError):self.memory.record_failure(self.fixture.engine,self.plan,**self.fields)
    def test_compatibility_expiry_revocation_and_tenant_isolation_apply_to_failures(self):
        self.recover();saved=self.memory.record_failure(self.fixture.engine,self.plan,**self.fields)
        query=dict(actor=7,technology='python',query='boundary',conditions=('python3.12','fixture-v1'),now=1001)
        for change in ({'actor':8},{'conditions':('python3.11','fixture-v1')},{'now':1000+31*86400}):
            self.assertEqual(self.memory.retrieve(**(query|change)),[])
        self.memory.revoke(7,saved['memory_id']);self.assertEqual(self.memory.retrieve(**query),[])

if __name__=='__main__':unittest.main()
