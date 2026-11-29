"""Actual sandbox/file/backup integration; candidate generation is simulated.

No external model, client site, secret or service is used. Acceptance oracles
stay in the parent, and captured candidate responses never authorize writes.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from code_investigator import Evidence,InvestigationRequest,SourceFile
from common_autofix import CommonAutoFix
from isolated_code_adapter import IsolatedCodeAdapter,NamespacePythonSandbox
from maintenance_knowledge import KnowledgeBase
from repair_investigation_loop import Evaluation,InvestigationLoop,SimulationTranscriptProvider
from technical_repair_memory import RepairMemory
from verified_external_backups import VerifiedExternalBackups


ORIGINAL='from decimal import Decimal\ndef amount(cents):\n return format(Decimal(cents)//Decimal(100), ".2f")\n'
NEW_DEFECT='from decimal import Decimal\ndef amount(cents):\n return format(Decimal(cents)/Decimal(10), ".2f")\n'
CORRECT='from decimal import Decimal\ndef amount(cents):\n return format(Decimal(cents)/Decimal(100), ".2f")\n'
INCORRECT='from decimal import Decimal\ndef amount(cents):\n return format(Decimal(cents)/Decimal(1000), ".2f")\n'


class CiphertextStore:
    def __init__(self):self.values={}
    def put(self,key,value):self.values[key]=value
    def get(self,key):return self.values[key]


class MaintenanceContextIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.sandbox=NamespacePythonSandbox()
        self.identity={'actor':7,'session':'s'*43}
        self.principal=7
        self.orders=self.root/'protected-transactions.sqlite'
        with sqlite3.connect(self.orders) as db:
            for table in ('orders','reservations','payments'):
                db.execute('CREATE TABLE '+table+'(id INTEGER PRIMARY KEY,value TEXT NOT NULL)')
                db.execute('INSERT INTO '+table+' VALUES(1,?)',('retained-synthetic-record',))
        self.orders.chmod(0o600)
        self.memory=RepairMemory(self.root/'reviewed-memory.sqlite')

    def resource(self,name,source):
        root=self.root/name;root.mkdir(mode=0o700)
        path=root/'site_logic.py';path.write_text(source);path.chmod(0o600)
        adapter=IsolatedCodeAdapter(root)
        store=CiphertextStore();key=os.urandom(32)
        backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite',adapter.origin,
            store,lambda key_id:key,key_id='ephemeral-fixture')
        def verify(original,written,phase):
            if phase=='rollback':return written.content==source
            return self.evaluate(written.content,independent=True).passed
        engine=CommonAutoFix(root/'repairs.sqlite',backups,adapter,verify,
            authorize=lambda actor,session,target:self.principal==actor==7 and session=='s'*43 and target==adapter.target)
        return engine,adapter,store

    def evaluate(self,source,*,independent=False):
        pairs=((0,'0.00'),(105,'1.05'),(12345678901234567,'123456789012345.67')) if independent else ((125,'1.25'),)
        passed=all(self.sandbox.call(source,'amount',[value]).get('returned')==expected for value,expected in pairs)
        return Evaluation(passed,len(pairs),() if passed else ('amount-scale',))

    def response(self,source,replacement):
        return {'status':'proposed_patch','hypotheses':[{'summary':'The cents conversion scale conflicts with the observed contract.',
            'evidence_ids':['source_0','failure_1']}],'requested_probes':[],
            'patches':[{'path':'site_logic.py','original_sha256':SourceFile('site_logic.py',source).sha256,
                        'replacement':replacement}]}

    def protected(self):
        with sqlite3.connect(self.orders) as db:
            return {table:db.execute('SELECT * FROM '+table+' ORDER BY id').fetchall()
                    for table in ('orders','reservations','payments')}

    def test_validated_experience_and_official_context_inform_revision_then_approved_repair(self):
        first,adapter,store=self.resource('previous',ORIGINAL)
        self.assertFalse(self.evaluate(ORIGINAL).passed)
        self.assertTrue(self.evaluate(CORRECT,independent=True).passed)
        plan=first.propose(adapter.target,CORRECT,{'baseline_reproduced':True,
            'independent_checks_sha256':sha256(b'parent-owned-currency-checks').hexdigest()},**self.identity)['plan_id']
        token=first.approve(plan,confirmed=True,**self.identity)
        outcome=first.apply(plan,token,**self.identity)
        self.assertEqual(outcome['status'],'applied')
        saved=self.memory.record_validated(first,plan,**self.identity,technology='python',category='currency cents conversion',
            cause='Integer division discarded fractional cents',conditions=('python3','integer-cents'),
            lesson='Use exact decimal scaling and independently test fractional cents',reviewer='fixture-review',reviewed=True)
        self.assertFalse(saved['root_cause_verified'])
        scoped=self.memory.scoped_context(principal=lambda:self.principal,technology='python',
            conditions=('python3','integer-cents'))

        engine,adapter,store=self.resource('new-incident',NEW_DEFECT)
        request=InvestigationRequest('new-currency-incident',(SourceFile('site_logic.py',NEW_DEFECT),),
            (Evidence('failure_1','operator-contract','An integer number of cents must produce exact two-decimal currency text.'),),{})
        provider=SimulationTranscriptProvider([self.response(NEW_DEFECT,INCORRECT),self.response(NEW_DEFECT,CORRECT)])
        loop=InvestigationLoop(provider,reproduce=lambda req:self.evaluate(req.sources[0].content),probes={},
            evaluate_candidate=lambda req,patches:self.evaluate(patches[0]['replacement']),
            independent_acceptance=lambda req,patches:self.evaluate(patches[0]['replacement'],independent=True),
            authorize=lambda req:self.principal==7 and req.target_id==request.target_id,
            knowledge=lambda query:KnowledgeBase().retrieve(query,technologies=('python',),limit=1),
            memory=scoped.retrieve)
        report=loop.run(request,context_query='decimal cents currency')
        self.assertEqual(report['status'],'accepted-proposal')
        self.assertEqual(report['model_calls'],2)
        self.assertEqual(report['knowledge_contexts'],1);self.assertEqual(report['memory_contexts'],1)
        self.assertFalse(report['fresh_inference_performed']);self.assertFalse(report['writes_authorized'])
        observed=json.loads(provider.requests[1][1]['content'])['observations']
        self.assertTrue(any('docs.python.org' in record['text'] for record in observed))
        self.assertTrue(any('Integer division discarded fractional cents' in record['text'] for record in observed))
        self.assertTrue(any(record['kind']=='candidate-failure-summary' for record in observed))
        self.assertEqual(adapter.read(adapter.target).content,NEW_DEFECT)
        self.assertFalse(store.values,'An accepted proposal is still read-only')

        plan=engine.propose(adapter.target,report['proposal']['patches'][0]['replacement'],
            {'investigation_sha256':report['proposal']['request_sha256'],'references':report['references'],
             'independent_acceptance':report['independent_acceptance']},**self.identity)['plan_id']
        with self.assertRaises(PermissionError):engine.approve(plan,**self.identity)
        # New commerce records arriving after planning must survive application.
        with sqlite3.connect(self.orders) as db:
            for table in ('orders','reservations','payments'):
                db.execute('INSERT INTO '+table+' VALUES(2,?)',('new-during-repair',))
        protected=self.protected()
        token=engine.approve(plan,confirmed=True,**self.identity)
        result=engine.apply(plan,token,**self.identity)
        self.assertEqual(result['status'],'applied')
        self.assertTrue(self.evaluate(adapter.read(adapter.target).content,independent=True).passed)
        self.assertEqual(self.protected(),protected)
        self.assertEqual(engine.backups.get_backup(result['backup_id'])['content'],NEW_DEFECT)

    def test_failed_postwrite_check_rolls_back_source_without_restoring_old_transactions(self):
        engine,adapter,store=self.resource('rollback',NEW_DEFECT)
        plan=engine.propose(adapter.target,CORRECT,{'independent_preflight':'passed-in-fixture'},**self.identity)['plan_id']
        token=engine.approve(plan,confirmed=True,**self.identity)
        def verify(original,written,phase):
            if phase=='apply':
                with sqlite3.connect(self.orders) as db:db.execute('INSERT INTO orders VALUES(2,?)',('new-after-code-write',))
                return False
            return written.content==NEW_DEFECT
        engine.verifier=verify
        result=engine.apply(plan,token,**self.identity)
        self.assertEqual(result['status'],'rolled_back')
        self.assertEqual(adapter.read(adapter.target).content,NEW_DEFECT)
        self.assertEqual(self.protected()['orders'],[(1,'retained-synthetic-record'),(2,'new-after-code-write')])

