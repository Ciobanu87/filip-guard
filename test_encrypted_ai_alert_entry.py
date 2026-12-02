"""Synthetic only. Native encryption and systemd mounts are proved on Oracle."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from deployment import oracle_ai_alert_credentials as entry
from operations_healthchecks import with_model_credentials
import operations_oracle_operator_control as bridge


def url(n):return 'https://hc-ping.com/00000000-0000-0000-0000-'+format(n,'012x')
def checks():return dict(primary_url=url(3),availability_url=url(4),free_plan_confirmed=True,email_channel_confirmed=True,reminders_disabled=True)
PROOF={'credential_read':True,'memory_backed':True,'real_ai_calls':0}


class EncryptedCredentialReaderTests(unittest.TestCase):
    def test_existing_config_is_unchanged_without_credential_mount(self):
        value={'host_url':url(1),'incident_url':url(2)}
        self.assertIs(with_model_credentials(value,{}),value)
    def test_decrypted_checks_are_added_only_in_memory(self):
        value={'host_url':url(1),'incident_url':url(2)}
        with patch('operations_healthchecks.private_json',return_value=checks()) as read:
            loaded=with_model_credentials(value,{'CREDENTIALS_DIRECTORY':'/run/credentials/test'})
        self.assertNotIn('ai_model_checks',value)
        self.assertEqual(loaded['ai_model_checks'],checks())
        self.assertEqual(str(read.call_args.args[0]),'/run/credentials/test/ai-model-checks')
    def test_existing_different_checks_and_duplicate_lanes_are_held(self):
        value={'host_url':url(1),'incident_url':url(2),'ai_model_checks':{**checks(),'primary_url':url(9)}}
        with patch('operations_healthchecks.private_json',return_value=checks()):
            with self.assertRaises(ValueError):with_model_credentials(value,{'CREDENTIALS_DIRECTORY':'/private'})
        with patch('operations_healthchecks.private_json',return_value={**checks(),'primary_url':url(1)}):
            with self.assertRaises(ValueError):with_model_credentials(value,{'CREDENTIALS_DIRECTORY':'/private'})

    def test_encrypted_pipe_is_bounded_and_never_uses_plaintext_arguments(self):
        import operations_healthchecks as monitor
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'cipher';path.write_bytes(b'host-encrypted-synthetic');path.chmod(0o600)
            original=os.fstat
            def owned(fd):
                values=list(original(fd));values[4]=0;return os.stat_result(values)
            result=subprocess.CompletedProcess([],0,json.dumps(checks()).encode(),b'')
            with patch.object(monitor.os,'fstat',side_effect=owned),patch.object(monitor.subprocess,'run',return_value=result) as decrypt:
                self.assertEqual(monitor.encrypted_model_checks(path),checks())
                self.assertEqual(decrypt.call_args.kwargs['input'],b'host-encrypted-synthetic')
                self.assertNotIn(url(3),str(decrypt.call_args.args))
                self.assertEqual(decrypt.call_args.kwargs['stderr'],subprocess.DEVNULL)
                path.chmod(0o644)
                with self.assertRaises(ValueError):monitor.encrypted_model_checks(path)
                self.assertEqual(decrypt.call_count,1)
    def test_decrypt_failure_and_oversize_plaintext_never_become_checks(self):
        import operations_healthchecks as monitor
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'cipher';path.write_bytes(b'cipher');path.chmod(0o600)
            original=os.fstat
            def owned(fd):
                values=list(original(fd));values[4]=0;return os.stat_result(values)
            with patch.object(monitor.os,'fstat',side_effect=owned):
                for result in (subprocess.CompletedProcess([],1,b'secret',b''),subprocess.CompletedProcess([],0,b'x'*8193,b'')):
                    with patch.object(monitor.subprocess,'run',return_value=result):
                        with self.assertRaises(ValueError) as caught:monitor.encrypted_model_checks(path)
                        self.assertNotIn('secret',str(caught.exception))


class EncryptedOperatorEntryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        for key,name in [('BASE','base'),('OPS','ops')]:
            path=self.root/name;path.mkdir(mode=0o700)
            p=patch.object(entry,key,path);p.start();self.addCleanup(p.stop)
        for key,name in [('CONFIG','healthchecks.json'),('CIPHER','model.cred'),('UNIT','monitor.service')]:
            p=patch.object(entry,key,self.root/name);p.start();self.addCleanup(p.stop)
        self.original=json.dumps(dict(schema=1,authorized=True,host_url=url(1),incident_url=url(2),**{k:False for k in entry.FLAGS})).encode()
        entry.CONFIG.write_bytes(self.original);entry.CONFIG.chmod(0o600)
        self.old=b'# reviewed predecessor\n'
        (entry.BASE/'operations_healthchecks.py').write_bytes(self.old)
        self.unit=(Path(__file__).parent/'deployment/oracle-prepared/filip-guard-operator-monitor.service.example').read_bytes()
        entry.UNIT.write_bytes(self.unit)
        self.data={'action':'prepare-encrypted-ai-entry',
                   'monitor_source':(Path(__file__).parent/'operations_healthchecks.py').read_text(),
                   'expected_monitor_sha256':hashlib.sha256(self.old).hexdigest(),
                   'expected_unit_sha256':hashlib.sha256(self.unit).hexdigest()}
        uid=patch('os.geteuid',return_value=0);uid.start();self.addCleanup(uid.stop)
        stat_original=os.fstat
        def metadata(fd):
            values=list(stat_original(fd));values[4]=0;return os.stat_result(values)
        own=patch('os.fstat',side_effect=metadata);own.start();self.addCleanup(own.stop)
        # Installed private_json has its own lstat ownership guard; inject fixture config only.
        private=patch('operations_healthchecks.private_json',side_effect=lambda path:json.loads(Path(path).read_bytes()))
        private.start();self.addCleanup(private.stop)
        idle=patch.object(entry,'inactive');idle.start();self.addCleanup(idle.stop)
        native=patch.object(entry,'native_proof',return_value=PROOF);native.start();self.addCleanup(native.stop)
        self.calls=[]
        command=patch.object(entry,'call',side_effect=lambda args,**kw:self.calls.append((args,kw)) or b'')
        command.start();self.addCleanup(command.stop)
        state=patch.object(entry.subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'active',b''))
        state.start();self.addCleanup(state.stop)
        self.ciphers={}
        def seal(raw):
            cipher=('opaque-systemd-fixture-'+str(len(self.ciphers))).encode();self.ciphers[cipher]=raw;return cipher
        enc=patch.object(entry,'encrypt',side_effect=seal);enc.start();self.addCleanup(enc.stop)
        dec=patch.object(entry,'decrypt',side_effect=lambda value:self.ciphers[value]);dec.start();self.addCleanup(dec.stop)

    def install(self,**changes):
        data={**self.data,'action':'install-encrypted-ai-checks','checks':checks(),**changes}
        return entry.dispatch(data)

    def test_hidden_entry_retains_first_encrypted_slot_after_disconnect(self):
        entry.dispatch(self.data)
        prompts=[]
        def disconnected(slot):
            prompts.append(slot)
            if slot=='availability_url':raise EOFError('Disconnected TTY')
            return url(3)
        with self.assertRaises(EOFError):entry.interactive_entry(self.data,disconnected)
        pending=entry.CONFIG.with_name('ai-model-checks.pending.cred')
        self.assertNotIn(url(3).encode(),pending.read_bytes())
        self.assertEqual(json.loads(entry.decrypt(pending.read_bytes()))['values'],{'primary_url':url(3)})
        resumed=[]
        result=entry.interactive_entry(self.data,lambda slot:resumed.append(slot) or url(4))
        self.assertEqual(resumed,['availability_url'])
        self.assertEqual(result['status'],'encrypted-ai-checks-installed-not-live-validated')
        self.assertEqual(entry.CONFIG.read_bytes(),self.original)
    def test_hidden_entry_refuses_bad_native_binding_before_prompt(self):
        entry.dispatch(self.data)
        (entry.OPS/'encrypted-ai-entry-ready.json').write_text('{}')
        with self.assertRaises(ValueError):entry.interactive_entry(self.data,lambda _:self.fail('No private prompt allowed'))
    def test_hidden_entry_rejects_duplicate_lane_without_overwriting_first(self):
        entry.dispatch(self.data)
        with self.assertRaises(ValueError):entry.interactive_entry(self.data,lambda _:url(3))
        saved=json.loads(entry.decrypt(entry.CONFIG.with_name('ai-model-checks.pending.cred').read_bytes()))
        self.assertEqual(saved['values'],{'primary_url':url(3)})
        self.assertFalse(entry.CIPHER.exists())

    def test_saved_private_entry_resumes_without_secret_export(self):
        entry.dispatch(self.data)
        draft=entry.CONFIG.with_name('healthchecks.ai-entry.pending.json')
        resume={**self.data,'action':'resume-encrypted-ai-checks'}
        result=entry.dispatch(resume)
        self.assertEqual(result['missing_fields'],['primary_url','availability_url'])
        for values,missing in (({'primary_url':url(3)},['availability_url']),
                               ({'primary_url':url(3),'availability_url':url(4)},None)):
            draft.write_text(json.dumps({'schema':1,'base_sha256':hashlib.sha256(self.original).hexdigest(),'values':values}))
            result=entry.dispatch(resume)
            if missing:self.assertEqual(result['missing_fields'],missing)
            else:self.assertEqual(result['status'],'encrypted-ai-checks-installed-not-live-validated')
            self.assertNotIn(url(3),json.dumps(result))
        self.assertEqual(entry.CONFIG.read_bytes(),self.original)

    def test_prepare_proves_native_reader_without_config_or_unit_changes(self):
        result=entry.dispatch(self.data)
        self.assertEqual(result['status'],'encrypted-ai-entry-preflight-passed')
        self.assertEqual(entry.CONFIG.read_bytes(),self.original)
        self.assertEqual(entry.UNIT.read_bytes(),self.unit)
        self.assertFalse(entry.CIPHER.exists())

    def test_private_configuration_failures_have_precise_nonsecret_phases(self):
        for change,phase in (({'unknown':'synthetic-private-value'},'private-config-schema'),
                             ({'authorized':False},'private-config-authorization'),
                             ({'expected_ai':True},'private-config-expected-state')):
            value=json.loads(self.original);value.update(change)
            entry.CONFIG.write_text(json.dumps(value))
            with self.assertRaises(ValueError) as caught:entry.dispatch(self.data)
            self.assertEqual(entry.PHASE,phase)
            self.assertNotIn('synthetic-private-value',str(caught.exception))
            self.assertFalse(entry.CIPHER.exists());self.assertEqual(self.calls,[])

    def test_install_requires_matching_prior_native_proof(self):
        with self.assertRaises(FileNotFoundError):self.install()
        self.assertFalse(entry.CIPHER.exists())
        entry.dispatch(self.data)
        with self.assertRaises(ValueError):self.install(monitor_source=self.data['monitor_source']+'\n# changed')

    def test_encrypted_install_preserves_config_protections_and_is_idempotent(self):
        entry.dispatch(self.data);result=self.install()
        self.assertEqual(result['status'],'encrypted-ai-checks-installed-not-live-validated')
        self.assertEqual(entry.CONFIG.read_bytes(),self.original)
        self.assertEqual(json.loads(entry.decrypt(entry.CIPHER.read_bytes())),checks())
        self.assertNotIn(url(3).encode(),entry.CIPHER.read_bytes())
        self.assertNotIn(b'LoadCredentialEncrypted=',entry.UNIT.read_bytes())
        self.assertEqual(entry.UNIT.read_bytes(),self.unit)
        self.assertIn('already-installed',self.install()['status'])
        self.assertFalse(any('start' in args and any(unit in args for unit in entry.APP) for args,_ in self.calls))

    def test_different_replay_and_unknown_predecessor_cannot_overwrite(self):
        entry.dispatch(self.data);self.install()
        with self.assertRaises(ValueError):self.install(checks={**checks(),'primary_url':url(9)})
        entry.UNIT.write_bytes(entry.UNIT.read_bytes().replace(b'ProtectSystem=strict',b'ProtectSystem=false'))
        with self.assertRaises(ValueError):self.install()

    def test_rollback_after_source_write_preserves_encrypted_input_for_controlled_resume(self):
        entry.dispatch(self.data)
        real=entry.call;failed=[False]
        def interrupt(args,**kw):
            if args==['systemctl','daemon-reload'] and not failed[0]:failed[0]=True;raise OSError('synthetic interruption')
            return real(args,**kw)
        with patch.object(entry,'call',side_effect=interrupt):
            with self.assertRaises(OSError):self.install()
        self.assertEqual((entry.BASE/'operations_healthchecks.py').read_bytes(),self.old)
        self.assertEqual(entry.UNIT.read_bytes(),self.unit)
        self.assertEqual(entry.CONFIG.read_bytes(),self.original)
        self.assertIn('installed',self.install()['status'])

    def test_foreign_partial_draft_or_active_production_prevents_install(self):
        entry.dispatch(self.data)
        draft=entry.CONFIG.with_name('healthchecks.ai-entry.pending.json')
        draft.write_text(json.dumps({'base_sha256':hashlib.sha256(self.original).hexdigest(),'values':{'primary_url':url(9)}}))
        with self.assertRaises(ValueError):self.install()
        self.assertFalse(entry.CIPHER.exists())
        with patch.object(entry,'inactive',side_effect=ValueError):
            with self.assertRaises(ValueError):entry.dispatch(self.data)


class EncryptedEntryBridgeTests(unittest.TestCase):
    def marker(self):return dict(action='install-encrypted-ai-checks',expected_monitor_sha256='a'*64,expected_unit_sha256='b'*64)
    def test_native_failure_exposes_only_fixed_code_and_credential_metadata(self):
        layout={'root_owned':True,'regular':True,'private':True,'links':0,'read_only':True}
        result=subprocess.CompletedProcess([],1,json.dumps({'credential_layout':layout}).encode(),
            b'Root-controlled private configuration required: synthetic-secret-must-not-leak')
        with patch.object(entry,'PHASE','native-credential-mount'),patch.object(entry,'NATIVE_FAILURE','not-entered'),patch.object(entry,'CREDENTIAL_LAYOUT',{}),patch.object(entry.subprocess,'run',return_value=result):
            with self.assertRaises(ValueError) as caught:entry.call(['systemd-run'])
            self.assertEqual(entry.NATIVE_FAILURE,'credential-file-layout')
            self.assertEqual(entry.CREDENTIAL_LAYOUT,layout)
            self.assertNotIn('synthetic-secret-must-not-leak',str(caught.exception))
    def test_missing_secret_fails_before_ssh_and_never_prints_payload(self):
        output=io.StringIO()
        with patch.object(bridge,'run_pinned_command') as ssh,redirect_stdout(output):
            self.assertEqual(bridge.encrypted_ai_entry(Path(__file__).parent,self.marker(),{'FG_HC_PRIMARY_URL':url(3)}),1)
        ssh.assert_not_called();self.assertNotIn(url(3),output.getvalue())
        self.assertEqual(json.loads(output.getvalue())['missing_fields'],['availability_url'])
    def test_secret_only_enters_stdin_and_remote_output_is_allowlisted(self):
        output=io.StringIO();report={'status':'encrypted-ai-checks-installed-not-live-validated','real_ai_calls':0,'production_active':False,'unexpected_secret':url(3)}
        with patch.object(bridge,'run_pinned_command',return_value=json.dumps(report)) as ssh,redirect_stdout(output):
            self.assertEqual(bridge.encrypted_ai_entry(Path(__file__).parent,self.marker(),{'FG_HC_PRIMARY_URL':url(3),'FG_HC_AVAILABILITY_URL':url(4)}),0)
        self.assertNotIn(url(3),ssh.call_args.args[0]);self.assertNotIn(url(3),output.getvalue())
        self.assertEqual(json.loads(ssh.call_args.kwargs['input_data'])['checks'],checks())
    def test_workflow_uses_existing_environment_and_no_secret_interpolation_in_shell(self):
        workflow=(Path(__file__).parent/'.github/workflows/oracle-operator-control.yml').read_text()
        self.assertIn('environment: filip-guard-oracle',workflow)
        self.assertIn('FG_HC_PRIMARY_URL: ${{ secrets.FG_HC_PRIMARY_URL }}',workflow)
        self.assertNotIn('run: echo',workflow)
        self.assertIn('cancel-in-progress: false',workflow)
