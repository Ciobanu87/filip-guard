"""Only new regressions for Dot's four v3 findings. No provider/SSH access."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import operations_quality_object_v3 as op
import quality_object_v3_preflight as gate

class ExecutionGatesTests(unittest.TestCase):
    def environment(self):
        return {'can_admins_bypass':False,'protection_rules':[{'type':'required_reviewers','reviewers':[
            {'type':'User','reviewer':{'id':gate.OWNER_ID,'login':gate.OWNER}}]}],
            'deployment_branch_policy':{'protected_branches':False,'custom_branch_policies':True}}

    def branches(self):
        return {'branch_policies':[{'type':'branch','name':'filip-guard-development'}]}

    def test_owner_gate_denies_missing_reviewer_other_reviewer_bypass_and_other_branch(self):
        gate.environment_gate(self.environment(),self.branches())
        for mutate in (lambda e:e.update(can_admins_bypass=True),lambda e:e.update(protection_rules=[]),
            lambda e:e['protection_rules'][0]['reviewers'][0]['reviewer'].update(id=7),
            lambda e:e['protection_rules'][0]['reviewers'].append({'type':'Team','reviewer':{'id':8}})):
            env=self.environment();mutate(env)
            with self.assertRaises(ValueError):gate.environment_gate(env,self.branches())
        with self.assertRaises(ValueError):gate.environment_gate(self.environment(),{'branch_policies':[{'type':'branch','name':'main'}]})

    def test_only_exact_grant_activation_not_other_source_or_multiple_commits(self):
        before='a'*40;after='b'*40
        event={'before':before,'head_commit':{'message':gate.MESSAGES['execute']}}
        commit={'sha':after,'parents':[{'sha':before}]};grant={'parent_commit':before}
        comparison={'status':'ahead','total_commits':1,'files':[{'filename':gate.GRANT,'status':'modified'}]}
        with patch.dict(os.environ,GITHUB_SHA=after):
            gate.activation_gate(event,commit,comparison,grant,'execute')
            for changed in ({'total_commits':2},{'files':comparison['files']+[{'filename':'operations_quality_object_v3.py','status':'modified'}]},
                {'files':[{'filename':gate.GRANT,'status':'renamed'}]}):
                bad={**comparison,**changed}
                with self.assertRaises(ValueError):gate.activation_gate(event,commit,bad,grant,'execute')

    def test_owner_run_review_rejects_denied_other_actor_and_other_environment(self):
        review={'state':'approved','user':{'id':gate.OWNER_ID,'login':gate.OWNER},'environments':[{'name':gate.ENVIRONMENT}]}
        gate.approval_gate([review],'a'*40,10)
        for field,value in (('state','rejected'),('user',{'id':1,'login':'intruder'}),('environments',[{'name':'other'}])):
            with self.assertRaises(ValueError):gate.approval_gate([{**review,field:value}],'a'*40,10)

    def test_transitive_manifest_has_all_dot_paths_and_no_live_dependencies(self):
        needed={'operations_oracle_groq_presence.py','operations_quality_exam.py','operations_oracle_ssh_probe.py',
                'requirements.txt','reports/quality-009-dot-public-handoff-20261203.json','tests/ai_model_evaluation/corpus.py',
                'tests/ai_model_evaluation/manifest.json','tests/ai_model_evaluation/corpus.json','deployment/quality-009-v3-runtime.lock'}
        self.assertTrue(needed<=set(op.source_files()))
        workflow=Path('.github/workflows/quality-009-v3.yml').read_text()
        self.assertNotIn('pip install',workflow)
        self.assertNotIn('base64',workflow)
        self.assertNotIn('upload-artifact',workflow)
        self.assertIn('needs: no-secrets-preflight',workflow)
        self.assertIn('quality_object_v3_preflight.py --approved',workflow)

    def test_live_actions_are_immutable_commits_not_moving_tags(self):
        import re
        workflow=Path('.github/workflows/quality-009-v3.yml').read_text()
        uses=re.findall(r'uses: ([^\s]+)',workflow)
        self.assertEqual(len(uses),4)
        for action in uses:self.assertRegex(action,r'^actions/(checkout|setup-python)@[a-f0-9]{40}$')

    def test_private_handoff_marker_never_publicly_serialized_and_file_mode_0600(self):
        marker='SYNTHETIC_PRIVATE_CANDIDATE_NONCE_RECEIPT'
        result={'status':marker,'confirmed_new_attempts':True,'exam_attempts_consumed':4,
            'authority_result':{'receipt':{'candidate':marker,'exchange_nonce':marker}},'unexpected':marker}
        public=json.dumps(op.public_status(result))
        self.assertNotIn(marker,public);self.assertNotIn('receipt',public);self.assertIsNone(op.public_status(result)['confirmed_new_attempts'])
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'private.json';op.private_save(out,result)
            self.assertEqual(out.stat().st_mode & 0o777,0o600)
            self.assertEqual(json.loads(out.read_text()),result)

if __name__=='__main__':unittest.main()
