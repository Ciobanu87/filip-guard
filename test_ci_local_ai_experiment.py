"""Admission/generator/grammar tests; never download a runtime or infer."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from advisor_provider import OllamaProvider
from code_investigator import CodeInvestigator
from test_repair_investigation_loop import request,candidate

DIRECTORY=Path(__file__).parent/'tests/ci_local_model'
def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,DIRECTORY/filename)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result

class CIModelExperimentTests(unittest.TestCase):
    def test_runtime_cases_are_seeded_distinct_and_contain_no_candidate_source(self):
        cases=module('fresh_synthetic_cases','cases.py')
        first=cases.generate(1234);second=cases.generate(5678)
        self.assertEqual(first,cases.generate(1234));self.assertNotEqual(first,second)
        self.assertEqual(len({f['source'] for f,h in first}),3)
        for fixture,hidden in first:
            self.assertFalse({'replacement','patch','candidate','solution'} & set(fixture))
            self.assertNotIn('independent_calls',fixture)
            self.assertGreater(len(hidden),len(fixture['public_calls']))
            compile(fixture['source'],'synthetic','exec')
    def test_pinned_acquisition_refuses_execution_outside_authorized_ci(self):
        sys.path.insert(0,str(DIRECTORY))
        try:prepare=module('ci_local_model_prepare','prepare.py')
        finally:sys.path.pop(0)
        with tempfile.TemporaryDirectory() as directory,patch.dict('os.environ',{},clear=True),patch('urllib.request.urlopen') as network:
            with self.assertRaises(RuntimeError):prepare.acquire({},Path(directory))
        network.assert_not_called()
    def test_consumed_approval_rejects_even_valid_ci_before_network_or_files(self):
        sys.path.insert(0,str(DIRECTORY))
        try:prepare=module('ci_consumed_approval','prepare.py')
        finally:sys.path.pop(0)
        request=json.loads((DIRECTORY.parents[1]/'deployment/LOCAL_AI_EXPERIMENT_REQUEST.json').read_text())
        environment={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'Ciobanu87/filip-guard',
            'GITHUB_REF':'refs/heads/filip-guard-development','GITHUB_RUN_ATTEMPT':'1',
            'FG_PUBLIC_REPOSITORY':'true'}
        self.assertEqual(request['authorization_state'],'consumed')
        with tempfile.TemporaryDirectory() as directory,patch.dict('os.environ',environment,clear=True),patch('urllib.request.urlopen') as network:
            target=Path(directory)/'not-created'
            with self.assertRaises(RuntimeError):prepare.acquire(request,target)
            self.assertFalse(target.exists())
        network.assert_not_called()

    def test_plain_and_variant_manifests_verify_every_blob_and_reject_tampering(self):
        from hashlib import sha256
        sys.path.insert(0,str(DIRECTORY))
        try:prepare=module('ci_manifest_verifier','prepare.py')
        finally:sys.path.pop(0)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'blobs').mkdir()
            def blob(data):
                digest=sha256(data).hexdigest();(root/'blobs'/('sha256-'+digest)).write_bytes(data)
                return {'digest':'sha256:'+digest,'size':len(data)}
            layer=blob(b'synthetic-weight-fixture');config=blob(b'{}')
            content=json.dumps({'config':config,'layers':[layer]},separators=(',',':')).encode()
            child=blob(content);expected=child['digest'][7:19]
            path=root/'manifests/registry.ollama.ai/library/qwen3/0.6b';path.parent.mkdir(parents=True)
            path.write_bytes(content)
            self.assertEqual(prepare.verify_model_store(root,expected)['verified_layers'],2)
            path.write_text(json.dumps({'manifests':[{'digest':child['digest'],'runner':'llama','format':'gguf'}]}))
            measured=prepare.verify_model_store(root,expected)
            self.assertEqual(measured['selected_model_manifest_sha256'],child['digest'][7:])
            (root/'blobs'/layer['digest'].replace(':','-')).write_bytes(b'tampered')
            with self.assertRaises(RuntimeError):prepare.verify_model_store(root,expected)
            with self.assertRaises(RuntimeError):prepare.verify_model_store(root,'0'*12)

    def test_v2_content_addressed_manifest_takes_precedence_over_legacy_anchor(self):
        from hashlib import sha256
        sys.path.insert(0,str(DIRECTORY))
        try:prepare=module('ci_v2_verifier','prepare.py')
        finally:sys.path.pop(0)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'blobs').mkdir()
            data=b'{}';digest=sha256(data).hexdigest();(root/'blobs'/('sha256-'+digest)).write_bytes(data)
            body=json.dumps({'config':{'digest':'sha256:'+digest,'size':2},'layers':[]},separators=(',',':')).encode()
            identity=sha256(body).hexdigest();blob=root/'blobs'/('sha256-'+identity);blob.write_bytes(body)
            legacy=root/'manifests/registry.ollama.ai/library/qwen3/0.6b';legacy.parent.mkdir(parents=True);legacy.write_bytes(body+b'\n')
            modern=root/'manifests-v2/ollama.com/library/qwen3/0.6b';modern.parent.mkdir(parents=True);modern.symlink_to(blob)
            self.assertEqual(prepare.verify_model_store(root,identity[:12])['model_manifest_sha256'],identity)
            modern.unlink();modern.symlink_to(legacy)
            with self.assertRaises(RuntimeError):prepare.verify_model_store(root,identity[:12])

    def test_runtime_preserves_existing_home_without_inheriting_credentials(self):
        sys.path.insert(0,str(DIRECTORY))
        try:runtime=module('ci_runtime_environment','experiment.py')
        finally:sys.path.pop(0)
        with patch.dict('os.environ',{'HOME':'/existing-ci-home','GROQ_API_KEY':'synthetic-canary'},clear=True):
            environment=runtime.runtime_env(Path('/synthetic-models'))
        self.assertEqual(environment['HOME'],'/existing-ci-home')
        self.assertNotIn('GROQ_API_KEY',environment)
        self.assertEqual(environment['OLLAMA_NO_CLOUD'],'1')
        self.assertEqual(environment['OLLAMA_HOST'],'127.0.0.1:11434')

    def test_real_decode_schema_binds_only_identifiers_not_replacement(self):
        provider=OllamaProvider('qwen3:0.6b')
        with patch.object(provider,'generate',return_value=candidate()) as generate:
            CodeInvestigator(provider,local_inference_authorized=True,call_admission=lambda digest:True).investigate(request())
        schema=generate.call_args.args[1]
        patch_branch=next(b for b in schema['oneOf'] if b['properties']['status']['enum']==['proposed_patch'])
        self.assertEqual(patch_branch['properties']['requested_probes']['maxItems'],0)
        self.assertEqual(patch_branch['properties']['patches']['minItems'],1)
        fields=patch_branch['properties']['patches']['items']['properties']
        self.assertEqual(fields['path']['enum'],['logic.py'])
        self.assertEqual(fields['original_sha256']['enum'],[request().sources[0].sha256])
        self.assertNotIn('enum',fields['replacement'])

if __name__=='__main__':unittest.main()
