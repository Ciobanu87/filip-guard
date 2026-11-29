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



class ComparisonBrokerRepairBridgeTests(unittest.TestCase):
    """A mocked model transport joined to real namespace/backup/write/recovery.

    The candidate below is maintainer authored; no fresh AI success or new
    catalogue coverage is claimed. It is never part of model-facing context.
    """
    def load_module(self,name):
        import importlib.util
        root=Path(__file__).resolve().parents[2]/'tests/ai_model_evaluation'
        spec=importlib.util.spec_from_file_location('bridge_'+name,root/(name+'.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

    def test_mock_broker_proposal_requires_approval_and_real_checks_backup_and_rollback(self):
        from code_investigator import review_request
        from maintenance_benchmark import execute_fixture
        budget=self.load_module('budget');corpus=self.load_module('corpus')
        public,private,manifest=corpus.load();case='web-code-1';model=budget.MODELS[0]
        fixture=next(c['fixture'] for c in public['cases'] if c['id']==case)
        replacement=('def '+fixture['function']+'(data, names):\n'
            '    return all(name in data and isinstance(data[name], str) and bool(data[name].strip()) for name in names)\n')
        candidate={'status':'proposed_patch','hypotheses':[{'summary':'The required field contract rejects whitespace and non-string values.',
            'evidence_ids':['source_0','contract_1','public_checks_1']}],'requested_probes':[],
            'patches':[{'path':fixture['source_path'],'original_sha256':sha256(fixture['source'].encode()).hexdigest(),
                       'replacement':replacement}]}
        manifest_sha=sha256(json.dumps(manifest,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        envelopes={entry['id']:corpus.investigator_envelope(entry['id']) for entry in public['cases']}
        counter=budget.InputTokenCounter(lambda text:[1]*500,lambda payload:'offline mock only',
            tokenizer_sha256='a'*64,renderer_sha256='b'*64,verified=True)
        proof={gate:True for gate in budget.ComparisonBroker.REQUIRED_GATES}
        proof.update(model=model,approval_scope='gpt-oss-comparison-182-synthetic-only',manifest_sha256=manifest_sha,
            expires_at=1200,requests_remaining=10,tokens_remaining_minute=8000,tokens_remaining_day=200000)
        calls=[]
        def mocked_exchange(*args):
            calls.append(1)
            return {'model':model,'usage':{'prompt_tokens':500,'completion_tokens':100,'total_tokens':600},
                'choices':[{'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(candidate)}}]}
        with tempfile.TemporaryDirectory() as directory:
            ledger=budget.ComparisonLedger(Path(directory)/'journal.sqlite',manifest_sha256=manifest_sha,initialize=True)
            for index,candidate_model in enumerate(budget.MODELS):
                ledger.reserve(candidate_model,'calibration',1,sha256(candidate_model.encode()).hexdigest(),now=1+index*61,admitted=True,input_tokens=500)
                ledger.finish(candidate_model,'calibration',1,input_tokens=500,output_tokens=100)
            broker=budget.ComparisonBroker(ledger,manifest=manifest,initial_envelopes=envelopes,counter=counter,
                key_provider=lambda:'gsk_'+'x'*30,exchange=mocked_exchange,authorize=lambda selected:dict(proof),clock=lambda:1000)
            packet=corpus.comparison_payload(case,model,count_tokens=counter)
            received=broker.execute(packet,model=model,case=case,turn=1)
            request=corpus.request_for_fixture(fixture)
            self.assertEqual(review_request(request)['request_sha256'],packet['investigation_sha256'])
            envelope={'request_sha256':packet['investigation_sha256'],'response':candidate}
            checks=private['cases'][case]['checks']
            held=execute_fixture(fixture,checks,envelope,reviewed_request=request)
            self.assertEqual(held['status'],'approval-required');self.assertFalse(held['changes_applied'])
            applied=execute_fixture(fixture,checks,envelope,reviewed_request=request,approve_disposable=True)
            self.assertEqual(applied['status'],'applied');self.assertTrue(applied['encrypted_backup_verified'])
            self.assertTrue(applied['independent']['passed']);self.assertTrue(applied['followup_checks']['passed'])
            recovered=execute_fixture(fixture,checks,envelope,reviewed_request=request,approve_disposable=True,force_rollback=True)
            self.assertEqual(recovered['status'],'rolled_back');self.assertTrue(recovered['final_source_matches_original'])
            self.assertTrue(recovered['encrypted_backup_verified'])
            self.assertFalse(applied['fresh_inference_performed'])
            broker.acknowledge(received)
            self.assertEqual(ledger.summary()['unresolved_or_failed'],0)
            self.assertEqual(len(calls),1,'Simulated transport only; no real inference')

    def test_external_exchange_cannot_rebind_another_fixture_snapshot(self):
        from maintenance_benchmark import execute_fixture
        from code_investigator import review_request
        corpus=self.load_module('corpus');public,private,_=corpus.load()
        first=public['cases'][0]['fixture'];second=public['cases'][1]['fixture']
        request=corpus.request_for_fixture(second)
        with self.assertRaises(PermissionError):
            execute_fixture(first,private['cases'][first['id']]['checks'],
                {'request_sha256':review_request(request)['request_sha256'],'response':{}},reviewed_request=request)
