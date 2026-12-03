import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from deployment import oracle_groq_key_entry as entry


class GroqOwnerEntryTests(unittest.TestCase):
    def test_activation_and_different_path_are_rejected(self):
        for text in ('FG_AI_AUTHORIZED=1\nFG_STATE_BACKUP_AUTHORIZED=0\n',
                     'FG_AI_AUTHORIZED=0\nFG_STATE_BACKUP_AUTHORIZED=0\nFG_GROQ_API_KEY_FILE=/other\n',
                     'FG_AI_AUTHORIZED=0\nFG_AI_AUTHORIZED=0\nFG_STATE_BACKUP_AUTHORIZED=0\n'):
            with self.assertRaises(ValueError): entry.proposed_configuration(text)

    def test_only_private_path_added_without_activation(self):
        old='FG_AI_AUTHORIZED=0\nFG_STATE_BACKUP_AUTHORIZED=0\n'
        new=entry.proposed_configuration(old)
        self.assertTrue(new.startswith(old))
        self.assertEqual(entry.proposed_configuration(new), new)
        self.assertNotIn('groq-free', new)

    def test_mismatch_and_malformed_candidates_rejected(self):
        for first, second in [('gsk_'+'a'*30, 'gsk_'+'b'*30), ('not-a-key', 'not-a-key'), ('gsk_'+'a'*300, 'gsk_'+'a'*300)]:
            with self.assertRaises(ValueError): entry.validate_candidate(first, second)

    def test_exclusive_private_install_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); key=root/'candidate'; env=root/'runtime.env'; env.write_text('old')
            entry.install_candidate(b'synthetic-fixture-only', 'held-path-config', os.getuid(), os.getgid(), key_path=key, env_path=env)
            self.assertEqual(key.stat().st_mode & 0o777, 0o400)
            self.assertEqual(env.stat().st_mode & 0o777, 0o600)
            self.assertEqual(env.read_text(), 'held-path-config')
            with self.assertRaises(FileExistsError):
                entry.install_candidate(b'different', 'different', os.getuid(), os.getgid(), key_path=key, env_path=env)
            self.assertEqual(key.read_bytes(), b'synthetic-fixture-only')

    def test_failed_config_commit_removes_only_new_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); key=root/'candidate'; env=root/'runtime.env'; env.write_text('old')
            with patch.object(entry.os, 'replace', side_effect=OSError('fixture')):
                with self.assertRaises(OSError):
                    entry.install_candidate(b'synthetic', 'new', os.getuid(), os.getgid(), key_path=key, env_path=env)
            self.assertFalse(key.exists()); self.assertEqual(env.read_text(), 'old')
            self.assertEqual(list(root.iterdir()), [env])




class GroqCatalogueMetadataTests(unittest.TestCase):
    def setUp(self):
        import operations_oracle_groq_presence as operation
        self.operation=operation
        self.remote={'__name__':'offline_metadata_test'}
        exec(compile(operation.REMOTE_CATALOGUE,'<reviewed-metadata-source>','exec'),self.remote)
        self.key='gsk_'+'a'*30  # Synthetic only.

    def test_explicit_oracle_metadata_approval_required_before_ssh(self):
        env={'GITHUB_REF':'refs/heads/filip-guard-development','GITHUB_REPOSITORY':'Ciobanu87/filip-guard'}
        with patch.dict(os.environ,env,clear=True),patch('sys.argv',['op','--comparison-catalogue']),patch.object(self.operation,'run_pinned_command') as ssh:
            with self.assertRaises(ValueError):self.operation.main()
            ssh.assert_not_called()

    def test_private_regular_single_link_file_required_without_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);key=root/'key';key.write_text(self.key);key.chmod(0o400)
            self.assertEqual(self.remote['read_private_key'](key,os.getuid()),self.key)
            self.assertEqual(key.stat().st_mode & 0o777,0o400)
            with self.assertRaises(ValueError):self.remote['read_private_key'](key,os.getuid()+1)
            key.chmod(0o644)
            with self.assertRaises(ValueError):self.remote['read_private_key'](key,os.getuid())
            key.chmod(0o400);alias=root/'alias';alias.symlink_to(key)
            with self.assertRaises(OSError):self.remote['read_private_key'](alias,os.getuid())
            alias.unlink();os.link(key,alias)
            with self.assertRaises(ValueError):self.remote['read_private_key'](key,os.getuid())

    def fetch(self,*,status=200,body=None,addresses=None,headers=None,capture_status=False):
        import json
        from unittest.mock import Mock
        socket_module=self.remote['socket'];ssl_module=self.remote['ssl'];http=self.remote['http'].client
        raw=Mock();tls=Mock();context=Mock();context.wrap_socket.return_value=tls
        response=Mock();response.status=status
        response.getheader.return_value='application/json'
        response.read.return_value=(json.dumps({'data':[{'id':'openai/gpt-oss-120b'}]}).encode() if body is None else body)
        response.getheaders.return_value=headers or [('x-ratelimit-remaining-requests','999'),('x-ratelimit-remaining-tokens','7900')]
        addresses=addresses or [(2,1,6,'',('8.8.8.8',443))]
        with patch.object(socket_module,'getaddrinfo',return_value=addresses),patch.object(socket_module,'create_connection',return_value=raw) as connect,patch.object(ssl_module,'create_default_context',return_value=context),patch.object(http,'HTTPResponse',return_value=response):
            try:result=self.remote['fetch_catalogue'](self.key,capture_status=capture_status)
            finally:self.connect=connect;self.tls=tls;self.context=context
        return result

    def test_http_observation_mode_keeps_status_but_never_reflects_error_body(self):
        import json
        for status in (401,403,429,500):
            result=self.fetch(status=status,body=self.key.encode(),capture_status=True)
            self.assertEqual(result['http_status'],status)
            self.assertIsNone(result['catalogue_visible']['openai/gpt-oss-120b'])
            self.assertFalse(result['effective_permissions_verified'])
            self.assertFalse(result['tokens_per_day_remaining_verified'])
            self.assertEqual(result['metadata_requests'],1)
            self.assertNotIn(self.key,json.dumps(result))
            self.tls.sendall.assert_called_once()

    def test_new_http_observation_mode_still_requires_explicit_approval_before_ssh(self):
        env={'GITHUB_REF':'refs/heads/filip-guard-development','GITHUB_REPOSITORY':'Ciobanu87/filip-guard'}
        with patch.dict(os.environ,env,clear=True),patch('sys.argv',['op','--comparison-catalogue-http']),patch.object(self.operation,'run_pinned_command') as ssh:
            with self.assertRaises(ValueError):self.operation.main()
            ssh.assert_not_called()

    def test_get_only_fixed_verified_destination_no_inference_or_permission_claim(self):
        import json
        result=self.fetch()
        sent=self.tls.sendall.call_args.args[0]
        self.assertTrue(sent.startswith(b'GET /openai/v1/models HTTP/1.1\r\n'))
        self.assertNotIn(b'/chat/completions',sent)
        self.context.wrap_socket.assert_called_once()
        self.assertEqual(self.context.wrap_socket.call_args.kwargs['server_hostname'],'api.groq.com')
        self.tls.close.assert_called_once()
        self.assertFalse(result['effective_permissions_verified']);self.assertFalse(result['free_plan_verified'])
        self.assertFalse(result['tokens_per_day_remaining_verified']);self.assertEqual(result['inference_calls'],0)
        self.assertNotIn(self.key,json.dumps(result))
        self.assertEqual(result['rate_limit_metadata']['tokens_per_minute_remaining'],7900)

    def test_errors_redirects_and_oversize_do_not_retry_or_return_raw_body(self):
        for status in (302,401,403,429,500):
            with self.assertRaises(ValueError) as caught:self.fetch(status=status,body=self.key.encode())
            self.assertNotIn(self.key,str(caught.exception));self.connect.assert_called_once();self.tls.close.assert_called_once()
        with self.assertRaises(ValueError):self.fetch(body=b'x'*65537)

    def test_private_dns_rejected_before_socket_even_with_one_public_address(self):
        addresses=[(2,1,6,'',('8.8.8.8',443)),(2,1,6,'',('127.0.0.1',443))]
        with self.assertRaises(ValueError):self.fetch(addresses=addresses)
        self.connect.assert_not_called()

    def test_duplicate_and_malformed_quota_headers_are_not_trusted(self):
        result=self.fetch(headers=[('x-ratelimit-remaining-tokens','100'),
            ('X-Ratelimit-Remaining-Tokens','200'),('x-ratelimit-remaining-requests','private text')])
        self.assertEqual(result['rate_limit_metadata'],{})




    def test_existing_ssh_workflow_is_explicitly_suspended_before_source_publish(self):
        text=(Path(__file__).parent/'.github/workflows/oracle-groq-presence.yml').read_text()
        self.assertIn('if: false && github.repository',text)
        legacy=text.split('  approved-catalogue-once:')[0]
        self.assertNotIn('FG_OCI_GROQ_METADATA_AUTHORIZED:',legacy)
        if '  approved-catalogue-once:' in text:
            self.assertIn('github.run_attempt == 1',text)
            self.assertIn("github.event.before == '538e4e33f690b527dbb106cf00958326f62bb23e'",text)
            self.assertIn("github.event.repository.private == false",text)
            self.assertIn(' --comparison-catalogue',text)



class ComparisonMemoryBundleTests(unittest.TestCase):
    def test_pinned_bundle_loads_broker_in_child_without_network_key_or_install(self):
        import json,subprocess,sys
        import operations_oracle_groq_presence as operation
        root=Path(__file__).parent
        bundle,digest=operation.comparison_source_bundle(root)
        self.assertEqual(len(bundle['modules']),12)
        self.assertEqual([m['name'] for m in bundle['modules']],
            [name for name,path in operation.COMPARISON_MODULES])
        self.assertEqual(sum(m['name']=='quality_exam_admission' for m in bundle['modules']),1)
        self.assertFalse(any('evaluator_only' in m['source'] for m in bundle['modules']))
        code='''import json,socket,sys
from operations_oracle_groq_presence import load_comparison_bundle
bundle,digest=json.loads(sys.stdin.read())
def deny(*a,**k):raise AssertionError('Network forbidden')
socket.create_connection=deny;socket.getaddrinfo=deny
runtime=load_comparison_bundle(bundle,expected_sha256=digest,trusted_source_approved=True)
print(json.dumps({'broker_available':hasattr(runtime,'ComparisonBroker'),'network_calls':0,'key_reads':0}))
'''
        result=subprocess.run([sys.executable,'-B','-c',code],input=json.dumps([bundle,digest]),
            cwd=root,capture_output=True,text=True,timeout=10,check=True)
        self.assertEqual(json.loads(result.stdout),{'broker_available':True,'network_calls':0,'key_reads':0})

    def test_isolated_bundle_exercises_lazy_https_dependencies_without_network(self):
        import inspect,json,subprocess,sys
        import operations_oracle_groq_presence as operation
        root=Path(__file__).parent
        bundle,digest=operation.comparison_source_bundle(root)
        code='import json,sys,socket\nCOMPARISON_MODULES='+repr(operation.COMPARISON_MODULES)+'\n'
        code+=inspect.getsource(operation.load_comparison_bundle)
        code+='''
from unittest.mock import Mock,patch
bundle,digest=json.loads(sys.stdin.read())
def deny(*args,**kwargs):raise AssertionError('Real network forbidden')
with patch.object(socket,'socket',side_effect=deny):
    runtime=load_comparison_bundle(bundle,expected_sha256=digest,trusted_source_approved=True)
    import advisor_groq,ssl
    tls=Mock();raw=Mock();context=Mock();context.wrap_socket.return_value=tls
    body=b'{"ok":true}'
    tls.recv.return_value=b'HTTP/1.1 200 OK\\r\\nContent-Type: application/json\\r\\nContent-Length: '+str(len(body)).encode()+b'\\r\\n\\r\\n'+body
    addresses=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443))]
    with patch.object(socket,'getaddrinfo',return_value=addresses),patch.object(socket,'create_connection',return_value=raw) as connect,patch.object(ssl,'create_default_context',return_value=context) as defaults:
        result=advisor_groq._fixed_exchange(b'{}','gsk_'+'x'*30,60)
        assert result['ok'] is True
        defaults.assert_called_once_with()
        assert connect.call_args.args[0]==('8.8.8.8',443)
        assert context.wrap_socket.call_args.kwargs['server_hostname']=='api.groq.com'
        tls.do_handshake.assert_called_once_with()
        tls.sendall.assert_called_once()
        tls.close.assert_called_once_with()
print(json.dumps({'lazy_https_dependencies_available':True,'real_network_calls':0,'ai_calls':0}))
'''
        with tempfile.TemporaryDirectory() as isolated:
            result=subprocess.run([sys.executable,'-I','-B','-c',code],input=json.dumps([bundle,digest]),
                cwd=isolated,capture_output=True,text=True,timeout=10,check=True)
        self.assertEqual(json.loads(result.stdout),{
            'lazy_https_dependencies_available':True,'real_network_calls':0,'ai_calls':0})

    def test_missing_approval_or_changed_runtime_is_rejected_before_execution(self):
        import copy
        import operations_oracle_groq_presence as operation
        bundle,digest=operation.comparison_source_bundle(Path(__file__).parent)
        with self.assertRaises(ValueError):operation.load_comparison_bundle(bundle,expected_sha256=digest)
        changed=copy.deepcopy(bundle);changed['modules'][0]['source']+='\nraise RuntimeError("must never execute")'
        with self.assertRaises(ValueError):operation.load_comparison_bundle(changed,expected_sha256=digest,trusted_source_approved=True)


class ComparisonDispatchPreparationTests(unittest.TestCase):
    def test_approved_reservation_profile_prepares_without_fabricating_a_renderer(self):
        import importlib.util,json,shlex
        import operations_oracle_groq_presence as op
        spec=importlib.util.spec_from_file_location('reservation_profile',Path(__file__).parent/'tests/ai_model_evaluation/budget.py')
        runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
        bundle,digest=op.comparison_source_bundle(Path(__file__).parent)
        command,payload=op.prepare_comparison_dispatch(bundle,{'action':'status'},expected_bundle_sha256=digest,
            expected_manifest_sha256='a'*64,expected_envelopes_sha256='b'*64,
            expected_reservation_policy_sha256=runtime.RESERVATION_POLICY_SHA256,admission={})
        source=shlex.split(command)[-1]
        self.assertIn("'renderer': None",source)
        self.assertIn(runtime.RESERVATION_POLICY_SHA256,source)
        self.assertNotIn('renderer_sha256',json.dumps(json.loads(payload)['admission']))
        compile(source,'<reservation-profile>','exec')

    def prepare(self,action='status',admission=None):
        import operations_oracle_groq_presence as op
        bundle,digest=op.comparison_source_bundle(Path(__file__).parent)
        data={'action':action}
        return op.prepare_comparison_dispatch(bundle,data,expected_bundle_sha256=digest,
            expected_manifest_sha256='a'*64,expected_envelopes_sha256='b'*64,
            expected_renderer_sha256='c'*64,admission=admission or {})

    def test_preparation_only_compiles_source_with_fixed_paths_and_no_io(self):
        import json,shlex,socket
        import operations_oracle_groq_presence as op
        with patch.object(socket,'create_connection') as network,patch.object(op,'run_pinned_command') as ssh:
            command,payload=self.prepare()
        network.assert_not_called();ssh.assert_not_called()
        parts=shlex.split(command)
        self.assertEqual(parts[:7],['sudo','-n','--','/usr/bin/python3','-I','-B','-c'])
        self.assertIn("/etc/filip-guard/secrets/groq-api-key",parts[-1])
        self.assertIn("/srv/filip-guard/state/ai-comparison-20261129.sqlite",parts[-1])
        self.assertEqual(set(json.loads(payload)),{'bundle','request','admission'})
        compile(parts[-1],'<reviewed-dispatch>','exec')
        import re
        self.assertFalse(bool(re.search(r'gsk_[A-Za-z0-9_-]{20,}',payload.decode())))

    def test_changed_bundle_and_unpinned_profile_refused_before_ssh(self):
        import operations_oracle_groq_presence as op
        bundle,digest=op.comparison_source_bundle(Path(__file__).parent)
        with self.assertRaises(ValueError):op.prepare_comparison_dispatch(bundle,{},expected_bundle_sha256='f'*64,
            expected_manifest_sha256='a'*64,expected_envelopes_sha256='b'*64,
            expected_renderer_sha256='c'*64,admission={})
        with self.assertRaises(ValueError):op.prepare_comparison_dispatch(bundle,{},expected_bundle_sha256=digest,
            expected_manifest_sha256='a'*64,expected_envelopes_sha256='b'*64,
            expected_renderer_sha256=None,admission={})

    def launch(self,action,proof):
        import io,json,shlex,stat
        from types import SimpleNamespace
        command,payload=self.prepare(action,proof)
        namespace={};source=shlex.split(command)[-1].rsplit('\ntry:main()',1)[0]
        exec(compile(source,'<offline-launcher>','exec'),namespace)
        events=[];result={}
        def operation(*args,**kwargs):
            self.assertEqual(events,['groups','gid','uid'])
            if action=='execute':result['credential']=kwargs['key_provider']()
            return {'status':'offline-launcher-contract','key_exported':False}
        key='gsk_'+'a'*30
        with patch('sys.stdin',SimpleNamespace(buffer=io.BytesIO(payload))),patch('sys.stdout',io.StringIO()),\
             patch('os.geteuid',return_value=0),patch('pwd.getpwnam',return_value=SimpleNamespace(pw_uid=1234,pw_gid=1234)),\
             patch('signal.alarm'),patch('resource.setrlimit'),patch('os.umask'),\
             patch('os.setgroups',side_effect=lambda value:events.append('groups')),\
             patch('os.setgid',side_effect=lambda value:events.append('gid')),\
             patch('os.setuid',side_effect=lambda value:events.append('uid')),\
             patch('os.lstat',return_value=SimpleNamespace(st_mode=stat.S_IFDIR|0o755,st_uid=0)),\
             patch('os.open',return_value=42) as opening,patch('os.close') as closing,\
             patch('os.fstat',return_value=SimpleNamespace(st_mode=stat.S_IFREG|0o400,st_uid=1234,st_nlink=1,st_size=len(key))),\
             patch('os.read',side_effect=lambda *args:(self.assertEqual(events,['groups','gid','uid']) or key.encode())) as reading:
            namespace['load_comparison_bundle']=lambda *a,**k:object()
            namespace['process_comparison_request']=operation
            namespace['main']()
            result.update(opened=opening.call_count,read=reading.call_count,closed=closing.call_count)
        return result

    def test_status_launcher_drops_privileges_without_opening_or_reading_key(self):
        result=self.launch('status',{})
        self.assertEqual((result['opened'],result['read'],result['closed']),(0,0,0))

    def test_execute_launcher_reads_descriptor_only_after_privilege_drop_and_closes_it(self):
        from importlib.util import spec_from_file_location,module_from_spec
        spec=spec_from_file_location('offline_dispatch_budget',Path(__file__).parent/'tests/ai_model_evaluation/budget.py')
        runtime=module_from_spec(spec);spec.loader.exec_module(runtime)
        proof={k:True for k in runtime.ComparisonBroker.REQUIRED_GATES}
        proof.update(approval_scope='gpt-oss-comparison-182-synthetic-only',manifest_sha256='a'*64)
        result=self.launch('execute',proof)
        self.assertEqual((result['opened'],result['read'],result['closed']),(1,1,1))
        self.assertEqual(result['credential'],'gsk_'+'a'*30)

    def test_unadmitted_execute_never_reaches_credential_or_network(self):
        import io,shlex
        from types import SimpleNamespace
        command,payload=self.prepare('execute',{})
        namespace={};exec(compile(shlex.split(command)[-1].rsplit('\ntry:main()',1)[0],'<offline-launcher>','exec'),namespace)
        with patch('sys.stdin',SimpleNamespace(buffer=io.BytesIO(payload))),patch('os.geteuid',return_value=0),\
             patch('pwd.getpwnam',return_value=SimpleNamespace(pw_uid=1234,pw_gid=1234)),\
             patch('signal.alarm'),patch('resource.setrlimit'),patch('os.umask'),patch('os.open') as opening:
            with self.assertRaisesRegex(ValueError,'admission held'):namespace['main']()
            opening.assert_not_called()


if __name__=='__main__':unittest.main()
