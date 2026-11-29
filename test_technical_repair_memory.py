"""Memory admission from actual common-engine receipts, not model success claims."""
import json
from pathlib import Path
import tempfile
import unittest

import test_common_autofix as fixture
from technical_repair_memory import RepairMemory


class TechnicalMemoryTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture.CommonAutoFixTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.memory=RepairMemory(self.fixture.root/'memory.sqlite')
        self.plan,self.token=self.fixture.approved()
        self.identity={'actor':7,'session':'s'*43}
        self.record=dict(technology='python',category='boundary calculation',cause='Inclusive comparison rejected adjacent intervals',
            conditions=('python3','half-open-intervals'),lesson='Verify adjacency and occupied overlap independently',reviewer='operator-review',reviewed=True,now=1000)

    def applied(self):
        result=self.fixture.apply(self.plan,self.token);self.assertEqual(result['status'],'applied');return result

    def remember(self,**changes):
        return self.memory.record_validated(self.fixture.engine,self.plan,**self.identity,**(self.record|changes))

    def lookup(self,**changes):
        return self.memory.retrieve(**({'actor':7,'technology':'python','query':'adjacent intervals','conditions':('python3','half-open-intervals'),'now':1001}|changes))

    def test_verified_repair_is_recalled_as_advice_never_authority(self):
        self.applied();saved=self.remember();result=self.lookup()
        self.assertEqual(len(result),1);self.assertEqual(result[0]['memory_id'],saved['memory_id'])
        self.assertFalse(result[0]['writes_authorized']);self.assertTrue(result[0]['requires_fresh_diagnosis'])
        self.assertTrue(result[0]['untrusted_reference'])

    def test_unapplied_model_claim_and_unreviewed_success_are_rejected(self):
        with self.assertRaises(PermissionError):self.remember()
        self.applied()
        with self.assertRaises(PermissionError):self.remember(reviewed=False)
        with self.assertRaises(PermissionError):self.memory.record_validated(object(),self.plan,**self.identity,**self.record)

    def test_wrong_actor_incompatible_conditions_expiry_and_revocation(self):
        self.applied();saved=self.remember()
        self.assertEqual(self.lookup(actor=8),[])
        self.assertEqual(self.lookup(conditions=('python3',)),[])
        self.assertEqual(self.lookup(now=1000+31*86400),[])
        with self.assertRaises(PermissionError):self.memory.revoke(8,saved['memory_id'])
        self.memory.revoke(7,saved['memory_id']);self.assertEqual(self.lookup(),[])

    def test_raw_site_keys_email_code_and_identifiers_are_not_retained(self):
        self.applied()
        for text in ('https://customer.example/private','owner@example.com','password=secret',
                     'gsk_abcdefghijklmnopqrstuvwxyz','def handle(request): return 1','private 123456789012'):
            with self.subTest(text=text),self.assertRaises(ValueError):self.remember(lesson=text)
        with self.memory.db() as db:self.assertEqual(db.execute('SELECT count(*) FROM reviewed_repair_memory').fetchone()[0],0)

    def test_backup_loss_or_changed_resource_prevents_learning(self):
        self.applied();self.fixture.store.objects.clear()
        with self.assertRaises(Exception):self.remember()

    def test_newer_resource_cannot_be_misrepresented_as_the_verified_repair(self):
        self.applied();self.fixture.adapter.current=__import__('dataclasses').replace(self.fixture.adapter.current,content='later edit',revision='3')
        with self.assertRaises(Exception):self.remember()

    def test_memory_database_contains_no_raw_code_site_or_plan_identity(self):
        self.applied();self.remember()
        with self.memory.db() as db:
            rows=[dict(r) for r in db.execute('SELECT * FROM reviewed_repair_memory')]
        raw=json.dumps(rows)
        for private in ('old source','new source','https://code.test',self.plan,'s'*43):self.assertNotIn(private,raw)
        with self.assertRaises(PermissionError):self.remember()

    def test_rolled_back_or_unknown_repairs_are_not_success_memory(self):
        self.fixture.verifier=lambda *args:False
        result=self.fixture.apply(self.plan,self.token)
        self.assertNotEqual(result['status'],'applied')
        with self.assertRaises(PermissionError):self.remember()

    def test_nonfinite_and_boolean_times_cannot_create_or_recall_memory(self):
        self.applied()
        for stamp in (float('nan'),float('inf'),-1,True):
            with self.subTest(stamp=stamp),self.assertRaises(ValueError):self.remember(now=stamp)
            with self.assertRaises(ValueError):self.lookup(now=stamp)

    def test_scoped_facade_uses_trusted_principal_and_rechecks_revocation(self):
        self.applied();self.remember()
        principal=[7]
        context=self.memory.scoped_context(principal=lambda:principal[0],technology='python',
            conditions=('python3','half-open-intervals'),clock=lambda:1001)
        self.assertEqual(len(context.retrieve('adjacent intervals')),1)
        with self.assertRaises(TypeError):context.retrieve('adjacent intervals',actor=8)
        principal[0]=8;self.assertEqual(context.retrieve('adjacent intervals'),[])
        calls=[7,None]
        context=self.memory.scoped_context(principal=lambda:calls.pop(0),technology='python',
            conditions=('python3','half-open-intervals'),clock=lambda:1001)
        with self.assertRaises(PermissionError):context.retrieve('adjacent intervals')

    def test_pattern_filter_does_not_claim_a_general_privacy_or_cause_guarantee(self):
        self.applied();saved=self.remember()
        self.assertTrue(saved['privacy_reviewed'])
        self.assertFalse(saved['privacy_guaranteed_by_pattern_filter'])
        self.assertFalse(saved['root_cause_verified'])
        self.assertFalse(self.lookup()[0]['root_cause_verified'])
