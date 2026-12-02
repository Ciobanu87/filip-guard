"""Real Linux worker/watchdog processes; synthetic SDK, no external traffic."""
from concurrent.futures import ThreadPoolExecutor
import ctypes
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from external_backup_store import (ProcessS3ObjectStore,S3BackupConfig,ObjectStoreError,
    ScopedObjectStore,_backup_worker_main,_send_backup_frame,configured_s3_worker_store)


class FixtureClient:
    def __init__(self,mode,directory):self.mode,self.root=mode,Path(directory)
    def put_object(self,**kwargs):
        with (self.root/'calls').open('a') as out:out.write('put\n')
        (self.root/sha256(kwargs['Key'].encode()).hexdigest()).write_bytes(kwargs['Body'])
        (self.root/'started').write_text(str(os.getpid()))
        if self.mode=='error':raise OSError('synthetic-secret-must-not-leak')
        if self.mode=='ignore-alarm':signal.signal(signal.SIGALRM,signal.SIG_IGN)
        if self.mode in ('native','ignore-alarm'):
            ctypes.CDLL(None).sleep(30)
            (self.root/'late-write').write_text('unsafe')
        return {}
    def get_object(self,**kwargs):
        with (self.root/'calls').open('a') as out:out.write('get\n')
        data=(self.root/sha256(kwargs['Key'].encode()).hexdigest()).read_bytes()
        return {'ContentLength':len(data),'Body':io.BytesIO(data)}


def spawn_fixture(descriptor,timeout,mode,directory):
    root=str(Path(__file__).resolve().parent)
    bootstrap=('import sys;sys.path.insert(0,'+repr(root)+');'
        'from test_backup_worker import FixtureClient;'
        'from external_backup_store import _backup_worker_main;'
        '_backup_worker_main(int(sys.argv[1]),float(sys.argv[2]),int(sys.argv[3]),'
        'client_factory=lambda config,credentials:FixtureClient(sys.argv[4],sys.argv[5]))')
    return subprocess.Popen([sys.executable,'-I','-c',bootstrap,str(descriptor),str(timeout),str(os.getpid()),mode,str(directory)],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        pass_fds=(descriptor,),close_fds=True,start_new_session=True,env={'PATH':os.defpath})


def spawn_loopback_tls_worker(descriptor,timeout,port,ca):
    """Trusted fixture-only DNS mapping; production worker has no such hook."""
    import importlib.util
    roots=[str(Path(__file__).resolve().parent)]
    spec=importlib.util.find_spec('boto3')
    if spec is not None and spec.origin:roots.append(str(Path(spec.origin).resolve().parents[1]))
    bootstrap=('import sys,socket;sys.path[:0]='+repr(roots)+';'
        'original=socket.getaddrinfo;'
        'socket.getaddrinfo=lambda host,port,*a,**k:original("127.0.0.1",int(sys.argv[4]),*a,**k) if host=="object.test" else (_ for _ in ()).throw(socket.gaierror("Fixture-only DNS"));'
        'from external_backup_store import _backup_worker_main;'
        '_backup_worker_main(int(sys.argv[1]),float(sys.argv[2]),int(sys.argv[3]))')
    return subprocess.Popen([sys.executable,'-I','-c',bootstrap,str(descriptor),str(timeout),str(os.getpid()),str(port)],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        pass_fds=(descriptor,),close_fds=True,start_new_session=True,
        env={'PATH':os.defpath,'AWS_CA_BUNDLE':str(ca),'AWS_CONFIG_FILE':'/dev/null',
             'AWS_SHARED_CREDENTIALS_FILE':'/dev/null','AWS_EC2_METADATA_DISABLED':'true'})


@unittest.skipUnless(sys.platform=='linux','Linux process watchdog required')
class BackupWorkerTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.processes=[]
        self.addCleanup(self.cleanup)
        self.config=S3BackupConfig('https://synthetic-store.invalid','synthetic-bucket')
        self.credentials=lambda:('synthetic-access-must-not-leak','synthetic-secret-must-not-leak')
    def cleanup(self):
        for p in self.processes:
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait(timeout=3)
    def store(self,mode='ok',timeout=3):
        store=ProcessS3ObjectStore(self.config,self.credentials,transfer_timeout=timeout)
        def spawn(fd,seconds):
            child=spawn_fixture(fd,seconds,mode,self.root);self.processes.append(child);return child
        store._spawn=spawn
        return store
    def until_started(self):
        until=time.monotonic()+2
        while time.monotonic()<until:
            if (self.root/'started').exists():return
            time.sleep(.005)
        self.fail('Synthetic SDK was not entered')
    def test_worker_put_get_from_ui_thread_preserves_bytes_and_leaves_no_process(self):
        store=self.store()
        with ThreadPoolExecutor(1) as pool:
            self.assertIsNone(pool.submit(store.put,'archive',b'encrypted-synthetic').result(timeout=4))
            self.assertEqual(pool.submit(store.get,'archive').result(timeout=4),b'encrypted-synthetic')
        self.assertEqual((self.root/'calls').read_text().splitlines(),['put','get'])
        self.assertTrue(all(p.poll()==0 for p in self.processes))
    def test_native_stall_killed_once_and_never_finishes_late(self):
        store=self.store('native',.5);began=time.monotonic()
        with self.assertRaisesRegex(ObjectStoreError,'reconciliation'):store.put('archive',b'encrypted')
        self.assertLess(time.monotonic()-began,2)
        self.assertEqual((self.root/'calls').read_text(),'put\n')
        self.assertIsNotNone(self.processes[0].poll());self.assertFalse((self.root/'late-write').exists())
    def test_parent_deadline_also_kills_worker_which_ignores_alarm(self):
        store=self.store('ignore-alarm',.5)
        with self.assertRaises(ObjectStoreError):store.put('archive',b'encrypted')
        self.assertEqual(self.processes[0].returncode,-signal.SIGKILL)
        self.assertFalse((self.root/'late-write').exists())
        self.assertEqual((self.root/'calls').read_text(),'put\n')
    def test_busy_slot_rejects_before_credentials_or_second_sdk(self):
        first=self.store('ignore-alarm',.8)
        with ThreadPoolExecutor(1) as pool:
            pending=pool.submit(first.put,'first',b'encrypted');self.until_started()
            provider=unittest.mock.Mock(return_value=self.credentials())
            second=ProcessS3ObjectStore(self.config,provider)
            with self.assertRaisesRegex(ObjectStoreError,'not started'):second.put('second',b'encrypted')
            provider.assert_not_called()
            with self.assertRaises(ObjectStoreError):pending.result(timeout=2)
        self.assertEqual((self.root/'calls').read_text(),'put\n')
    def test_secrets_not_in_worker_argv_or_environment_and_errors_sanitized(self):
        store=self.store('ignore-alarm',.8)
        with ThreadPoolExecutor(1) as pool:
            pending=pool.submit(store.put,'archive',b'encrypted');self.until_started()
            pid=self.processes[0].pid
            process_bytes=(Path('/proc')/str(pid)/'cmdline').read_bytes()+(Path('/proc')/str(pid)/'environ').read_bytes()
            for value in self.credentials():self.assertNotIn(value.encode(),process_bytes)
            with self.assertRaises(ObjectStoreError) as caught:pending.result(timeout=2)
            for value in self.credentials():self.assertNotIn(value,str(caught.exception))
        with self.assertRaises(ObjectStoreError) as caught:self.store('error').put('archive',b'encrypted')
        self.assertNotIn('synthetic-secret-must-not-leak',str(caught.exception))
    def test_default_spawn_scrubs_unrelated_keys_and_uses_no_shell(self):
        channel,peer=socket.socketpair();self.addCleanup(peer.close)
        with channel:
            with patch.dict(os.environ,{'GROQ_API_KEY':'synthetic-unrelated-secret','AWS_ACCESS_KEY_ID':'ambient-forbidden'}),patch('subprocess.Popen') as popen:
                ProcessS3ObjectStore._spawn(channel.fileno(),2)
            args,kwargs=popen.call_args
            self.assertNotIn('shell',kwargs);self.assertEqual(kwargs['stdin'],subprocess.DEVNULL)
            self.assertNotIn('GROQ_API_KEY',kwargs['env']);self.assertNotIn('AWS_ACCESS_KEY_ID',kwargs['env'])
            self.assertIn('-I',args[0]);self.assertTrue(kwargs['start_new_session'])
    def test_namespace_and_encrypted_backup_readback_remain_independent(self):
        from verified_external_backups import VerifiedExternalBackups
        underlying=self.store();a=ScopedObjectStore(underlying,'a'*32,'b'*32);b=ScopedObjectStore(underlying,'c'*32,'d'*32)
        backups=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite','https://fixture.test',a,lambda _:b'k'*32,key_id='synthetic')
        identifier=backups.create_backup('https://fixture.test',1,'private synthetic content')
        self.assertEqual(backups.get_backup(identifier)['content'],'private synthetic content')
        with backups.db() as db:leaf=db.execute('SELECT object_id FROM external_backups').fetchone()[0]
        with self.assertRaises(ObjectStoreError):b.get(leaf)
        for p in self.root.iterdir():
            if len(p.name)==64:self.assertNotIn(b'private synthetic content',p.read_bytes())
    def test_failed_or_uncertain_upload_never_records_verified_receipt(self):
        from verified_external_backups import VerifiedExternalBackups
        backups=VerifiedExternalBackups(self.root/'backups.sqlite',self.root/'receipts.sqlite','https://fixture.test',self.store('native',.5),lambda _:b'k'*32,key_id='synthetic')
        with self.assertRaises(Exception):backups.create_backup('https://fixture.test',1,'content')
        with backups.db() as db:self.assertEqual(db.execute('SELECT count(*) FROM external_backups').fetchone()[0],0)
        self.assertEqual((self.root/'calls').read_text(),'put\n')
    def test_invalid_key_or_bytes_never_starts_process_or_loads_credentials(self):
        provider=unittest.mock.Mock(return_value=self.credentials());store=ProcessS3ObjectStore(self.config,provider)
        with patch.object(store,'_spawn') as spawn:
            for key,content in [('../other',b'ciphertext'),('archive',b''),('archive','plaintext')]:
                with self.assertRaises(ValueError):store.put(key,content)
            spawn.assert_not_called();provider.assert_not_called()
    def test_configured_factory_is_lazy_and_does_not_contact_provider(self):
        provider=unittest.mock.Mock(return_value=self.credentials())
        self.assertIsInstance(configured_s3_worker_store(self.config,provider),ProcessS3ObjectStore)
        provider.assert_not_called()
    def test_os_alarm_terminates_native_sdk_without_parent_receive_watchdog(self):
        parent,child=socket.socketpair();self.addCleanup(parent.close)
        process=spawn_fixture(child.fileno(),.5,'native',self.root);child.close();self.processes.append(process)
        deadline=time.monotonic()+2
        request={'operation':'put','key':'archive','config':{'endpoint_url':self.config.endpoint_url,'bucket':self.config.bucket,'region':self.config.region},'credentials':self.credentials()}
        _send_backup_frame(parent,json.dumps(request).encode(),deadline);_send_backup_frame(parent,b'encrypted',deadline)
        self.assertEqual(process.wait(timeout=2),-signal.SIGALRM)
        self.assertEqual((self.root/'calls').read_text(),'put\n')
        self.assertFalse((self.root/'late-write').exists())

    def test_parent_death_terminates_inflight_native_transfer(self):
        # A separate supervisor dies without cleanup, while the parent test
        # observes that its worker cannot survive and perform a late write.
        bootstrap='''import json,os,socket,sys,time
sys.path.insert(0,sys.argv[1])
from test_backup_worker import spawn_fixture
from external_backup_store import _send_backup_frame
from pathlib import Path
root=Path(sys.argv[2]);parent,child=socket.socketpair()
worker=spawn_fixture(child.fileno(),4,'native',root);child.close()
request={'operation':'put','key':'archive','config':{'endpoint_url':'https://synthetic-store.invalid','bucket':'synthetic-bucket','region':'us-east-1'},'credentials':['synthetic-id','synthetic-secret']}
_send_backup_frame(parent,json.dumps(request).encode(),time.monotonic()+2)
_send_backup_frame(parent,b'encrypted',time.monotonic()+2)
until=time.monotonic()+2
while time.monotonic()<until and not (root/'started').exists():time.sleep(.005)
os._exit(0 if (root/'started').exists() else 2)
'''
        supervisor=subprocess.Popen([sys.executable,'-I','-c',bootstrap,str(Path(__file__).resolve().parent),str(self.root)],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL)
        self.addCleanup(lambda:supervisor.poll() is None and supervisor.kill())
        self.assertEqual(supervisor.wait(timeout=3),0)
        pid=int((self.root/'started').read_text());status=Path('/proc')/str(pid)/'status'
        until=time.monotonic()+1
        while time.monotonic()<until:
            if not status.exists() or '\nState:\tZ' in status.read_text():break
            time.sleep(.005)
        else:self.fail('Worker survived its parent')
        self.assertFalse((self.root/'late-write').exists())


if __name__=='__main__':unittest.main()
