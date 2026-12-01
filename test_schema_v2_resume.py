"""Synthetic six-call history migration; no provider/network or history reset."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from advisor_diagnostics import AdvisorFailure
import comparison_controlled_batches as controlled
import test_controlled_comparison as previous

class SchemaV2Resume(unittest.TestCase):
    def setUp(self):
        self.fixture=previous.ControlledComparisonTests('test_all_cases_and_equal_89_caps_preserved')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        f=self.fixture;f.claim()
        req=f.corpus.request_for_fixture(f.corpus.load()[0]['cases'][0]['fixture'])
        # Explicit mock provider; this cannot create an actual scored evaluation.
        from advisor_groq import comparison_body
        packet=f.broker.reviewed_packet(req,f.model)
        report=f.broker.execute(packet,model=f.model,case=f.case,turn=1)
        f.ledger.acknowledge(f.model,f.case,1,report['response_sha256'])
        controlled.finish_model(f.ledger,f.case,f.nonce,f.model,dict(model=f.model,case_id=f.case,
            independent_checkpoint_confirmed=True,evidence_sha256='e'*64,outcome='repaired'))
        f.now+=61;f.model=f.budget.MODELS[1];f.proof.update(model=f.model,expires_at=f.now+120)
        f.exchange.side_effect=AdvisorFailure('http_error','http',http_status=400,
            provider_code='json_validate_failed',provider_type='invalid_request_error')
        with self.assertRaises(ValueError):
            f.broker.execute(f.broker.reviewed_packet(req,f.model),model=f.model,case=f.case,turn=1)
        controlled.halt(f.ledger,f.nonce)
        self.assertEqual(f.ledger.summary()['reserved_calls'],6)
        with f.ledger._connection() as db:self.original=f.ledger._validate(db)

    def test_explicit_migration_preserves_six_and_skips_first_case(self):
        f=self.fixture
        with self.assertRaises(ValueError):controlled.authorize_v2(f.ledger)
        controlled.authorize_v2(f.ledger,owner_approved=True)
        controlled.authorize_v2(f.ledger,owner_approved=True)
        with f.ledger._connection() as db:self.assertEqual(f.ledger._validate(db),self.original)
        self.assertEqual(f.ledger.terminal_failures(),3)
        f.now+=61
        result=controlled.claim(f.ledger,'b'*64,now=f.now)
        self.assertEqual(result['case_id'],'web-code-1')
        self.assertEqual(result['models'],list(reversed(f.budget.MODELS)))
        proof={**f.proof,'expires_at':f.now+120,'batch_nonce':'b'*64,'comparison_protocol':'schema-v2'}
        controlled.validate_admission(f.ledger,proof,f.model,'web-code-1',f.now,3)
        with self.assertRaises(ValueError):controlled.validate_admission(f.ledger,proof,f.model,f.case,f.now,3)
        with self.assertRaises(ValueError):controlled.validate_admission(f.ledger,{**proof,'comparison_protocol':'v1'},f.model,'web-code-1',f.now,3)
        snap=json.loads(json.dumps(controlled.snapshot(f.ledger)))
        mirror=f.budget.ComparisonLedger(Path(f.temp.name)/'v2-mirror.sqlite',manifest_sha256=f.ledger.manifest,initialize=True)
        controlled.import_snapshot(mirror,snap)
        self.assertEqual(mirror.summary()['reserved_calls'],6)
        self.assertEqual(mirror.terminal_failures(),3)

    def test_altered_historical_incident_does_not_authorize(self):
        f=self.fixture
        with f.ledger._connection() as db:
            db.execute("UPDATE controlled_pairs SET state='running' WHERE case_id=?",(f.case,))
        with self.assertRaises(ValueError):controlled.authorize_v2(f.ledger,owner_approved=True)
        self.assertEqual(f.ledger.summary()['reserved_calls'],6)

    def test_v2_body_identical_except_model_and_validator_unchanged(self):
        from advisor_groq import comparison_body,comparison_contract
        from code_investigator import SCHEMA,SYSTEM
        f=self.fixture;request=f.corpus.request_for_fixture(f.corpus.load()[0]['cases'][1]['fixture'])
        bodies=[json.loads(comparison_body(request,m)[0]) for m in f.budget.MODELS]
        for b in bodies:b.pop('model')
        self.assertEqual(*bodies)
        schema,system=comparison_contract('web-code-1')
        self.assertNotIn('maxLength',json.dumps(schema));self.assertIn('maxLength',json.dumps(SCHEMA))
        self.assertTrue(system.startswith(SYSTEM))
        self.assertEqual(sum(f.ledger.case_call_limit(c) for c in controlled.order()[1:]),86)

class Complementarity(unittest.TestCase):
    def test_only_matched_v2_pairs_enter_observed_union(self):
        from operations_controlled_comparison import GitHubCheckpoint
        class Memory(GitHubCheckpoint):
            def request(self,method,body=None):return {'content':{'sha':'a'*40},'commit':{'sha':'b'*40}}
        store=Memory('test-only-token')
        def item(case,model,repaired):return dict(case_id=case,model='openai/gpt-oss-'+model,independent_repair_verified=repaired)
        store.data={'cases':[item('web-code-1','120b',True),item('web-code-1','20b',False),item('database-1','20b',True)],
            'historical_v1_cases':[item('commerce-booking-1','120b',True)],'receipts':[]}
        store.commit();value=store.data['complementary_analysis']
        self.assertEqual(value['matched_pairs'],1);self.assertEqual(value['120b_only'],1)
        self.assertEqual(value['20b_only'],0);self.assertFalse(value['routing_or_joint_pipeline_validated'])
