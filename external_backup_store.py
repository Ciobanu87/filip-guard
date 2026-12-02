"""Configurable S3-compatible object adapter; no external account is configured.

SDK credentials must be supplied explicitly by trusted server code. Never use
client-controlled endpoint/bucket/keys or the SDK's ambient credential chain.
"""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit

MAX_OBJECT_BYTES = 65 * 1024 * 1024


class ObjectStoreError(ConnectionError):
    pass


@dataclass(frozen=True)
class S3BackupConfig:
    endpoint_url: str
    bucket: str
    region: str = 'us-east-1'

    def validate(self):
        try:
            endpoint = urlsplit(self.endpoint_url)
            valid = (endpoint.scheme == 'https' and bool(endpoint.hostname)
                     and endpoint.username is None and endpoint.password is None
                     and endpoint.path in ('', '/') and not endpoint.query and not endpoint.fragment
                     and endpoint.port in (None,443))
        except (TypeError,ValueError):
            valid = False
        if (not valid or type(self.bucket) is not str or not re.fullmatch('[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]',self.bucket)
                or '..' in self.bucket or type(self.region) is not str
                or not re.fullmatch('[a-z0-9-]{1,64}',self.region)):
            raise ValueError('Invalid trusted object-store configuration')
        return self


class S3ObjectStore:
    def __init__(self, client, bucket, *, transfer_timeout=30):
        import math
        if type(transfer_timeout) not in (int,float) or not math.isfinite(transfer_timeout) or not 0<transfer_timeout<=30:
            raise ValueError('Bounded whole-transfer deadline required')
        self.client,self.bucket,self.transfer_timeout=client,bucket,transfer_timeout

    @staticmethod
    def _key(key):
        if type(key) is not str or len(key)>512 or not re.fullmatch('[A-Za-z0-9_./-]+',key) or '..' in key or key.startswith('/'):
            raise ValueError('Invalid backup object identifier')
        return key

    def _put(self, object_id, ciphertext):
        key=self._key(object_id)
        if type(ciphertext) is not bytes or not 0<len(ciphertext)<=MAX_OBJECT_BYTES:
            raise ValueError('Invalid encrypted backup object')
        try:
            self.client.put_object(Bucket=self.bucket,Key=key,Body=ciphertext,ContentType='application/octet-stream')
        except Exception:
            raise ObjectStoreError('Encrypted backup upload failed') from None

    def _get(self, object_id):
        key=self._key(object_id); body=None
        try:
            response=self.client.get_object(Bucket=self.bucket,Key=key)
            body=response.get('Body')
            length=response.get('ContentLength')
            if type(length) is not int or not 0<length<=MAX_OBJECT_BYTES:
                raise ValueError()
            if body is None: raise ValueError()
            chunks=[]; total=0
            while total<length:
                chunk=body.read(min(65536,length-total))
                if type(chunk) is not bytes or not chunk: raise ValueError()
                total+=len(chunk)
                if total>length: raise ValueError()
                chunks.append(chunk)
            end = body.read(1)
            if type(end) is not bytes or end != b'': raise ValueError()
            return b''.join(chunks)
        except Exception:
            raise ObjectStoreError('Encrypted backup download or framing verification failed') from None
        finally:
            if body is not None:
                try:
                    body.close()
                except Exception:
                    raise ObjectStoreError('Encrypted backup stream close failed') from None

    def _bounded(self,method,*args):
        # A Python deadline covers cooperative SDK headers/reads/stream close.
        # Native C/DNS stalls additionally require the admitted worker OS deadline.
        # Fail before any SDK call outside the dedicated Linux worker main thread;
        # never leave an uncancellable background upload after a reported timeout.
        from operations_alerting import wall_deadline,ObserverDeadlineExceeded
        try:
            with wall_deadline(self.transfer_timeout):return method(*args)
        except ObserverDeadlineExceeded:
            raise ObjectStoreError('Backup transfer deadline exceeded; outcome requires reconciliation') from None
        except ValueError:
            raise ObjectStoreError('Bounded backup worker context unavailable') from None

    def put(self,object_id,ciphertext):
        self._key(object_id)
        if type(ciphertext) is not bytes or not 0<len(ciphertext)<=MAX_OBJECT_BYTES:raise ValueError('Invalid encrypted backup object')
        return self._bounded(self._put,object_id,ciphertext)
    def get(self,object_id):
        self._key(object_id)
        return self._bounded(self._get,object_id)


def configured_s3_store(config, credential_provider):
    """Construct only after an operator authorizes a real provider. No network yet."""
    if type(config) is not S3BackupConfig or not callable(credential_provider):
        raise ValueError('Explicit trusted configuration and credentials required')
    config.validate()
    try:
        credentials=credential_provider()
    except Exception:
        raise ObjectStoreError('Object-store credentials unavailable') from None
    if (type(credentials) is not tuple or len(credentials) not in (2,3)
            or any(type(value) is not str or not value for value in credentials)):
        raise ValueError('Explicit object-store credentials required')
    import boto3
    from botocore.config import Config
    client=boto3.client('s3',endpoint_url=config.endpoint_url,region_name=config.region,
        aws_access_key_id=credentials[0],aws_secret_access_key=credentials[1],
        aws_session_token=credentials[2] if len(credentials)==3 else None,
        config=Config(connect_timeout=5,read_timeout=10,retries={'total_max_attempts':1},
                      signature_version='s3v4',s3={'addressing_style':'path'}))
    return S3ObjectStore(client,config.bucket)


def _worker_credentials(provider):
    try:
        value=provider()
    except Exception:
        raise ObjectStoreError('Object-store credentials unavailable') from None
    if (type(value) is not tuple or len(value) not in (2,3)
            or any(type(v) is not str or not v.strip() or len(v)>4096 for v in value)):
        raise ValueError('Explicit bounded object-store credentials required')
    return value


def _send_backup_frame(channel,data,deadline):
    import struct,time
    remaining=deadline-time.monotonic()
    if remaining<=0:raise TimeoutError()
    channel.settimeout(remaining)
    channel.sendall(struct.pack('!I',len(data)))
    remaining=deadline-time.monotonic()
    if remaining<=0:raise TimeoutError()
    channel.settimeout(remaining)
    channel.sendall(data)


def _receive_backup_frame(channel,limit,deadline):
    import struct,time
    def exact(size):
        chunks=[]
        while size:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError()
            channel.settimeout(remaining)
            part=channel.recv(min(size,65536))
            if not part:raise EOFError()
            chunks.append(part);size-=len(part)
        return b''.join(chunks)
    length=struct.unpack('!I',exact(4))[0]
    if length>limit:raise ValueError('Backup IPC size exceeded')
    return exact(length)


def _backup_worker_main(descriptor,timeout,parent_pid,*,client_factory=None):
    """Fixed child entrypoint; optional client factory is trusted test code only.

    No commands, module names, callbacks or credential paths come from the wire.
    SIGALRM uses the OS default action, not a Python exception: it also ends a
    native SDK/DNS stall. Linux parent-death SIGKILL prevents orphan transfers.
    """
    import ctypes,json,math,os,resource,signal,socket,time
    signal.signal(signal.SIGALRM,signal.SIG_DFL)
    signal.setitimer(signal.ITIMER_REAL,timeout)
    libc=ctypes.CDLL(None,use_errno=True)
    if os.getppid()!=parent_pid or libc.prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=parent_pid:
        os._exit(2)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_AS,(512*1024*1024,512*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU,(math.ceil(timeout)+1,math.ceil(timeout)+1))
    resource.setrlimit(resource.RLIMIT_NOFILE,(64,64))
    deadline=time.monotonic()+timeout
    with socket.socket(fileno=descriptor) as channel:
        try:
            request=json.loads(_receive_backup_frame(channel,32768,deadline))
            if (type(request) is not dict or set(request)!={'operation','key','config','credentials'}
                    or request['operation'] not in ('put','get') or type(request['config']) is not dict
                    or set(request['config'])!={'endpoint_url','bucket','region'}
                    or type(request['credentials']) is not list):raise ValueError()
            config=S3BackupConfig(**request['config']).validate()
            credentials=_worker_credentials(lambda:tuple(request['credentials']))
            key=S3ObjectStore._key(request['key'])
            payload=_receive_backup_frame(channel,MAX_OBJECT_BYTES,deadline)
            if request['operation']=='get' and payload:raise ValueError()
            if client_factory is None:
                store=configured_s3_store(config,lambda:credentials)
            else:
                store=S3ObjectStore(client_factory(config,credentials),config.bucket)
            # Do not enter the cooperative Python alarm wrapper here: the OS
            # watchdog must remain armed with its default terminating action.
            if request['operation']=='put':
                store._put(key,payload);result=b''
            else:result=store._get(key)
            _send_backup_frame(channel,b'{"status":"ok"}',deadline)
            _send_backup_frame(channel,result,deadline)
        except Exception:
            try:_send_backup_frame(channel,b'{"status":"failed"}',deadline)
            except Exception:pass
            os._exit(2)


class ProcessS3ObjectStore:
    """Existing S3 transport in a fresh bounded process, including from UI threads.

    One live transfer per application process; no retry or late background work.
    Ciphertext and explicit credentials cross a private inherited Unix socket,
    never argv/environment/files/stdout. This is not a multi-host repair queue.
    """
    import threading as _threading
    _slots=_threading.BoundedSemaphore(1)

    def __init__(self,config,credential_provider,*,transfer_timeout=30):
        import math,sys
        if (sys.platform!='linux' or type(config) is not S3BackupConfig
                or not callable(credential_provider)):
            raise ValueError('Explicit Linux backup worker configuration required')
        config.validate()
        if (type(transfer_timeout) not in (int,float) or not math.isfinite(transfer_timeout)
                or not 0<transfer_timeout<=30):raise ValueError('Bounded backup worker deadline required')
        self.config,self.credentials,self.transfer_timeout=config,credential_provider,transfer_timeout
        self.bucket=config.bucket

    @staticmethod
    def _spawn(descriptor,timeout):
        import importlib.util,os,subprocess,sys
        from pathlib import Path
        roots=[str(Path(__file__).resolve().parent)]
        spec=importlib.util.find_spec('boto3')
        if spec is not None and spec.origin:roots.append(str(Path(spec.origin).resolve().parents[1]))
        bootstrap=('import sys;sys.path[:0]='+repr(roots)+';'
                   'from external_backup_store import _backup_worker_main;'
                   '_backup_worker_main(int(sys.argv[1]),float(sys.argv[2]),int(sys.argv[3]))')
        env={'PATH':os.defpath,'LANG':'C.UTF-8','AWS_CONFIG_FILE':'/dev/null',
             'AWS_SHARED_CREDENTIALS_FILE':'/dev/null','AWS_EC2_METADATA_DISABLED':'true'}
        for name in ('AWS_CA_BUNDLE','SSL_CERT_FILE','SSL_CERT_DIR'):
            if name in os.environ:env[name]=os.environ[name]
        return subprocess.Popen([sys.executable,'-I','-c',bootstrap,str(descriptor),str(timeout),str(os.getpid())],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            pass_fds=(descriptor,),close_fds=True,start_new_session=True,env=env)

    def _transfer(self,operation,key,payload=b''):
        import json,os,signal,socket,time
        from dataclasses import asdict
        S3ObjectStore._key(key)
        if operation=='put' and (type(payload) is not bytes or not 0<len(payload)<=MAX_OBJECT_BYTES):
            raise ValueError('Invalid encrypted backup object')
        if not self._slots.acquire(blocking=False):
            raise ObjectStoreError('Backup worker busy; transfer not started')
        process=None;parent=None;child=None
        try:
            credentials=_worker_credentials(self.credentials)
            header=json.dumps({'operation':operation,'key':key,'config':asdict(self.config),
                               'credentials':credentials},separators=(',',':')).encode()
            if len(header)>32768:raise ValueError('Bounded backup worker request required')
            deadline=time.monotonic()+self.transfer_timeout
            parent,child=socket.socketpair()
            process=self._spawn(child.fileno(),self.transfer_timeout)
            child.close();child=None
            _send_backup_frame(parent,header,deadline)
            _send_backup_frame(parent,payload,deadline)
            status=_receive_backup_frame(parent,128,deadline)
            if status!=b'{"status":"ok"}':raise ObjectStoreError()
            data=_receive_backup_frame(parent,MAX_OBJECT_BYTES,deadline)
            if (operation=='put' and data) or (operation=='get' and not data):raise ValueError()
            remaining=deadline-time.monotonic()
            if remaining<=0 or process.wait(timeout=remaining)!=0:raise ObjectStoreError()
            return data if operation=='get' else None
        except Exception:
            raise ObjectStoreError('Backup worker failed or deadline exceeded; outcome requires reconciliation') from None
        finally:
            if parent is not None:parent.close()
            if child is not None:child.close()
            if process is not None:
                # Kill the whole group even after a normal leader exit, so no
                # child can continue an uncertain transfer in the background.
                try:os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                process.wait(timeout=2)
            self._slots.release()

    def put(self,object_id,ciphertext):return self._transfer('put',object_id,ciphertext)
    def get(self,object_id):return self._transfer('get',object_id)


def configured_s3_worker_store(config,credential_provider):
    """Configured UI/recovery path; construction never contacts a provider."""
    return ProcessS3ObjectStore(config,credential_provider)


class ScopedObjectStore:
    """A separate namespace for each customer/site; IDs come from trusted storage."""
    def __init__(self, store, customer_id, site_id):
        if any(type(value) is not str or not re.fullmatch('[0-9a-f]{32}',value) for value in (customer_id,site_id)):
            raise ValueError('Invalid customer/site namespace')
        self.store=store
        self.prefix=f'customers/{customer_id}/sites/{site_id}/'

    def _key(self, object_id):
        if type(object_id) is not str or not re.fullmatch('filip-guard-content-[0-9a-f]{32}\\.aesgcm',object_id):
            raise ValueError('Invalid encrypted archive identifier')
        return self.prefix+object_id

    def put(self,object_id,ciphertext): self.store.put(self._key(object_id),ciphertext)
    def get(self,object_id): return self.store.get(self._key(object_id))
