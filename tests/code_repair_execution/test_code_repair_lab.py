"""Replay of captured in-session generated patches, NOT a new inference claim."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from code_repair_lab import IsolatedCodeRepair, test_source, investigation
from isolated_code_adapter import IsolatedCodeAdapter
from verified_external_backups import VerifiedExternalBackups


class MemoryCiphertextStore:
    def __init__(self):self.objects={}
    def put(self,key,value):self.objects[key]=value
    def get(self,key):return self.objects[key]


def fixtures():
    root=Path(__file__).resolve().parents[1]/'code_repair_cases'
    return (json.loads((root/'cases.json').read_text())['cases'],
            json.loads((root/'hidden_checks.json').read_text())['checks'],
            json.loads((root/'generated_responses.json').read_text())['responses'])


class CodeRepairLabTests(unittest.TestCase):
    def test_unauthorized_actor_cannot_trigger_preflight_execution(self):
        cases,checks,replies=fixtures();case=cases[0]
        lab,store,identity,root=self.build(case,checks[case['id']])
        from code_investigator import InvestigationRequest,SourceFile,Evidence
        request=InvestigationRequest(case['id'],(SourceFile(case['source_path'],case['source']),),
            (Evidence('failure_1','failure','Synthetic'),),{})
        with patch('code_repair_lab.test_source') as execute:
            with self.assertRaises(PermissionError):lab.prepare(request,replies[case['id']],**(identity|{'actor':8}))
            execute.assert_not_called()
        self.assertFalse(store.objects)

    def build(self,case,checks):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        root=Path(temporary.name);path=root/'site_logic.py';path.write_text(case['source']);path.chmod(0o600)
        adapter=IsolatedCodeAdapter(root)
        store=MemoryCiphertextStore();key=os.urandom(32)
        backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite',adapter.origin,
            store,lambda key_id:key,key_id='ephemeral-lab')
        session='s'*43
        authorize=lambda actor,token,target: actor==7 and token==session and target==adapter.target
        lab=IsolatedCodeRepair(root/'repairs.sqlite',backups,adapter,case['public_checks'],checks,authorize=authorize)
        return lab,store,{'actor':7,'session':session},root

    def prepare(self,case,checks,envelope):
        baseline=test_source(case['source'],case['public_checks'])
        self.assertFalse(baseline['passed'])
        lab,store,identity,root=self.build(case,checks)
        prepared=lab.prepare(investigation(case,baseline),envelope,**identity)
        self.assertTrue(prepared['evidence']['candidate']['passed'])
        self.assertTrue(prepared['evidence']['acceptance']['passed'])
        self.assertFalse(store.objects,'Preflight cannot create backups or write the target')
        return lab,store,identity,root,prepared['plan']['plan_id']

    def test_four_distinct_captured_candidates_apply_and_survive_restart_without_replay(self):
        cases,checks,replies=fixtures()
        for case in cases:
            with self.subTest(case=case['id']):
                lab,store,identity,root,plan=self.prepare(case,checks[case['id']],replies[case['id']])
                with self.assertRaises(PermissionError):lab.engine.approve(plan,**identity)
                token=lab.engine.approve(plan,confirmed=True,**identity)
                outcome=lab.engine.apply(plan,token,**identity)
                self.assertEqual(outcome['status'],'applied')
                current=lab.adapter.read(lab.adapter.target)
                self.assertTrue(test_source(current.content,checks[case['id']])['passed'])
                self.assertEqual(lab.engine.backups.get_backup(outcome['backup_id'])['content'],case['source'])
                self.assertTrue(store.objects)
                self.assertTrue(all(value.startswith(b'FILIP-GUARD-CONTENT-BACKUP-v1') for value in store.objects.values()))
                from common_autofix import CommonAutoFix
                restarted=CommonAutoFix(root/'repairs.sqlite',lab.engine.backups,lab.adapter,lab.verify,
                    authorize=lab.engine.authorize)
                with patch.object(lab.adapter,'compare_and_swap') as write:
                    self.assertEqual(restarted.apply(plan,token,**identity),outcome);write.assert_not_called()

    def test_four_real_file_rollbacks_restore_the_exact_broken_source(self):
        cases,checks,replies=fixtures()
        for case in cases:
            with self.subTest(case=case['id']):
                lab,store,identity,root,plan=self.prepare(case,checks[case['id']],replies[case['id']])
                # A separate postwrite health failure is deliberately injected.
                # Rollback itself executes and is independently checked.
                verify=lab.verify
                lab.engine.verifier=lambda original,written,phase:False if phase=='apply' else verify(original,written,phase)
                token=lab.engine.approve(plan,confirmed=True,**identity)
                outcome=lab.engine.apply(plan,token,**identity)
                self.assertEqual(outcome['status'],'rolled_back')
                self.assertEqual(lab.adapter.read(lab.adapter.target).content,case['source'])
                self.assertFalse(test_source(case['source'],case['public_checks'])['passed'])

    def test_lost_reply_after_actual_code_write_stays_unknown_and_never_replays(self):
        cases,checks,replies=fixtures();case=cases[0]
        lab,store,identity,root,plan=self.prepare(case,checks[case['id']],replies[case['id']])
        token=lab.engine.approve(plan,confirmed=True,**identity);compare=lab.adapter.compare_and_swap
        def lost(*args,**kwargs):compare(*args,**kwargs);raise TimeoutError('Fixture lost reply')
        with patch.object(lab.adapter,'compare_and_swap',side_effect=lost):outcome=lab.engine.apply(plan,token,**identity)
        self.assertEqual(outcome['status'],'outcome_unknown')
        self.assertTrue(test_source(lab.adapter.read(lab.adapter.target).content,checks[case['id']])['passed'])
        with patch.object(lab.adapter,'compare_and_swap') as write:
            self.assertEqual(lab.engine.apply(plan,token,**identity),outcome);write.assert_not_called()
        review=lab.engine.recovery_review(plan,**identity)
        self.assertFalse(review['operation_outcome_proven']);self.assertFalse(review['automatic_retry_allowed'])

    def test_patch_that_only_fits_public_check_is_rejected_before_approval_or_backup(self):
        cases,checks,replies=fixtures();case=cases[2]
        lab,store,identity,root=self.build(case,checks[case['id']])
        baseline=test_source(case['source'],case['public_checks'])
        envelope=copy.deepcopy(replies[case['id']])
        envelope['response']['patches'][0]['replacement']='def feature_enabled(config,key,default=False):\n return default if key not in config else config[key] != "false"\n'
        self.assertTrue(test_source(envelope['response']['patches'][0]['replacement'],case['public_checks'])['passed'])
        with self.assertRaises(PermissionError):lab.prepare(investigation(case,baseline),envelope,**identity)
        self.assertFalse(store.objects)
        self.assertEqual(lab.adapter.read(lab.adapter.target).content,case['source'])

    def test_source_change_after_investigation_refuses_stale_candidate(self):
        cases,checks,replies=fixtures();case=cases[0]
        lab,store,identity,root=self.build(case,checks[case['id']])
        baseline=test_source(case['source'],case['public_checks'])
        before=lab.adapter.read(lab.adapter.target)
        lab.adapter.compare_and_swap(before,case['source']+'\n# Later edit\n',operation_id='other')
        with self.assertRaises(PermissionError):lab.prepare(investigation(case,baseline),replies[case['id']],**identity)
        self.assertFalse(store.objects)
