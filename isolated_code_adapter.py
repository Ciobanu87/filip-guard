"""Disposable single-file code adapter and namespace sandbox, never deployment.

No shell commands or test programs supplied by the model are accepted. Candidate
Python executes with no host workspace, no credentials, no network namespace
route, no capabilities, and additional syscall/resource restrictions. Verification
inputs and expected outputs remain in the trusted parent process.
"""
from contextlib import contextmanager
from hashlib import sha256
import fcntl
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import sqlite3
import stat
import subprocess
import tempfile

from common_autofix import Snapshot
from code_investigator import investigation_timeout
from wordpress_revision_guard import RevisionMismatchError


def digest(text):
    return sha256(text.encode('utf-8')).hexdigest()


class SandboxUnavailable(RuntimeError):
    pass


# Trusted runner is mounted read-only. It receives only function inputs, never
# independent assertions or expected outputs. Candidate output is untrusted JSON.
RUNNER = r'''
import ctypes, ctypes.util, errno, json, os, resource, sqlite3, sys
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
resource.setrlimit(resource.RLIMIT_CPU,(2,2))
resource.setrlimit(resource.RLIMIT_AS,(256*1024**2,256*1024**2))
resource.setrlimit(resource.RLIMIT_FSIZE,(1024**2,1024**2))
resource.setrlimit(resource.RLIMIT_NOFILE,(32,32))
os.umask(0o077)
if int(open('/proc/self/status').read().split('CapEff:')[1].splitlines()[0],16):
    raise RuntimeError('Sandbox capabilities not removed')
lib=ctypes.CDLL('libseccomp.so.2')
lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p]
lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint]
lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_release.argtypes=[ctypes.c_void_p]
ctx=lib.seccomp_init(0x7fff0000)
if not ctx:raise RuntimeError('Sandbox syscall policy unavailable')
try:
 for name in ('socket','socketpair','connect','bind','listen','accept','accept4',
              'clone','clone3','fork','vfork','execve','execveat','ptrace','mount',
              'umount2','unshare','setns','pivot_root','open_by_handle_at','bpf',
              'keyctl','setsid','setpgid','process_vm_readv','process_vm_writev',
              'memfd_create','shmget','shmat','msgget','semget','io_uring_setup',
              'io_uring_enter','io_uring_register'):
  number=lib.seccomp_syscall_resolve_name(name.encode())
  if number>=0 and lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,number,0):
   raise RuntimeError('Sandbox syscall rule refused')
 if lib.seccomp_load(ctx):raise RuntimeError('Sandbox syscall policy refused')
finally:lib.seccomp_release(ctx)
request=json.loads(sys.stdin.read(32769))
databases=[]
def decode(value):
 if type(value) is dict and set(value)=={'__fg_sqlite_dump__'}:
  import sqlite3
  db=sqlite3.connect(':memory:');db.executescript(value['__fg_sqlite_dump__'])
  databases.append((db,'\n'.join(db.iterdump())))
  return db
 return value
args=[decode(value) for value in request['args']]
namespace={'__name__':'site_logic','__file__':'/work/site_logic.py'}
try:
 source=open('/work/site_logic.py',encoding='utf-8').read()
 exec(compile(source,'/work/site_logic.py','exec'),namespace)
 result=namespace[request['function']](*args,**request['kwargs'])
 if any(db.in_transaction for db,before in databases):
  raise RuntimeError('Request left an open database transaction')
 if any('\n'.join(db.iterdump())!=before for db,before in databases):
  raise RuntimeError('Database modified by read-only code')
 # Echo post-call inputs so trusted verification can detect mutation even though
 # candidate execution is in a separate process.
 actual_args=[{'__fg_sqlite_dump__':'\n'.join(value.iterdump())} if isinstance(value,sqlite3.Connection) else value for value in args]
 print(json.dumps({'returned':result,'args_after':actual_args,'kwargs_after':request['kwargs']},allow_nan=False,separators=(',',':')))
except BaseException as error:
 print(json.dumps({'error_type':type(error).__name__},separators=(',',':')))
'''


class NamespacePythonSandbox:
    """Linux-only trusted runner; absent isolation always holds, never falls back."""
    def __init__(self, *, seconds=6):
        if type(seconds) is not int or not 1<=seconds<=10:
            raise ValueError('Bounded sandbox deadline required')
        self.seconds=seconds

    def call(self, source, function, args=(), kwargs=None):
        investigation_timeout(self.seconds)
        if (type(source) is not str or len(source.encode())>64000
                or type(function) is not str or not re.fullmatch('[a-z][a-z0-9_]{0,63}',function)
                or not isinstance(args,(list,tuple)) or (kwargs is not None and type(kwargs) is not dict)):
            raise ValueError('Bounded code invocation required')
        encoded_args=[]
        for value in args:
            if isinstance(value,sqlite3.Connection):
                value={'__fg_sqlite_dump__':'\n'.join(value.iterdump())}
            encoded_args.append(value)
        request=json.dumps({'function':function,'args':encoded_args,'kwargs':kwargs or {}},allow_nan=False)
        if len(request.encode())>32000:raise ValueError('Sandbox inputs too large')
        unshare=shutil.which('unshare');bwrap=shutil.which('bwrap')
        if not unshare or not bwrap or not Path('/usr/bin/python3').is_file():
            raise SandboxUnavailable('Required namespace sandbox not installed')
        with tempfile.TemporaryDirectory(prefix='fg-code-sandbox-') as directory:
            root=Path(directory)
            code=root/'site_logic.py';code.write_text(source);code.chmod(0o400)
            runner=root/'runner.py';runner.write_text(RUNNER);runner.chmod(0o400)
            command=[unshare,'--user','--map-root-user','--net','--mount','--pid','--ipc','--uts','--fork','--kill-child',
                bwrap,'--die-with-parent','--new-session','--clearenv',
                '--ro-bind','/usr','/usr']
            for path in ('/lib','/lib64'):
                if Path(path).exists():command+=['--ro-bind',path,path]
            command+=['--proc','/proc','--dev','/dev','--size',str(16*1024**2),'--tmpfs','/tmp','--dir','/work',
                '--ro-bind',str(code),'/work/site_logic.py','--ro-bind',str(runner),'/runner.py',
                '--remount-ro','/dev','--remount-ro','/proc','--remount-ro','/',
                '--chdir','/tmp','--cap-drop','ALL','/usr/bin/python3','-I','-S','/runner.py']
            env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'}
            with tempfile.TemporaryFile() as output,tempfile.TemporaryFile() as errors:
                investigation_timeout(self.seconds)
                process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=output,stderr=errors,
                    env=env,start_new_session=True,close_fds=True)
                try:
                    process.communicate(request.encode(),timeout=investigation_timeout(self.seconds))
                except (subprocess.TimeoutExpired, TimeoutError):
                    os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=3)
                    return {'sandbox_status':'timeout'}
                finally:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    process.wait(timeout=3)
                output.seek(0);raw=output.read(65537)
                if process.returncode!=0:
                    raise SandboxUnavailable('Sandbox execution or admission failed')
                if len(raw)>65536:raise ValueError('Sandbox output too large')
                try:result=json.loads(raw)
                except (ValueError,UnicodeError):raise ValueError('Candidate returned invalid output') from None
                if type(result) is not dict or set(result) not in ({'returned','args_after','kwargs_after'},{'error_type'}):
                    raise ValueError('Candidate output contract rejected')
                return {'sandbox_status':'completed',**result}


class IsolatedCodeAdapter:
    """Atomic updates to a disposable file only. No runtime/hosting connection."""
    name='isolated-python-file-v1'
    def __init__(self, root, *, origin='https://code-lab.filip-guard.test',
                 resource_name='site_logic.py', resource_kind='python-source'):
        from wordpress_execution_gate import _origin
        self.origin='https://'+_origin(origin)
        if not self.origin.endswith('.test'):raise ValueError('Disposable test origin required')
        self.root=Path(root).absolute()
        if any(p.is_symlink() for p in (self.root,*self.root.parents)):
            raise ValueError('Symlinked lab root rejected')
        if not self.root.is_dir() or self.root.stat().st_mode&0o077:
            raise ValueError('Existing private disposable root required')
        allowed={'python-source':'.py','javascript-source':'.js','php-source':'.php',
                 'json-config':'.json','html-source':'.html','css-source':'.css'}
        if (resource_kind not in allowed or type(resource_name) is not str
                or not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}'+re.escape(allowed[resource_kind]),resource_name)):
            raise ValueError('Reviewed single-file laboratory type required')
        self.resource_name,self.resource_kind=resource_name,resource_kind
        if resource_kind!='python-source' or resource_name!='site_logic.py':
            self.name='isolated-'+resource_kind+'-file-v1'
        self.path=self.root/resource_name
        self.lock=self.root/'adapter.lock'

    @property
    def target(self):
        return {'origin':self.origin,'kind':self.resource_kind,'resource':self.resource_name}

    def _target(self,target):
        if target!=self.target:raise PermissionError('Resource outside disposable lab')

    @contextmanager
    def _locked(self):
        fd=os.open(self.lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_mode&0o077:
                raise PermissionError('Private lock required')
            fcntl.flock(fd,fcntl.LOCK_EX)
            yield
        finally:os.close(fd)

    def _read(self):
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,'rb') as stream:
            info=os.fstat(stream.fileno());raw=stream.read(64001)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_mode&0o077
                or len(raw)>64000):raise PermissionError('Bounded private source required')
        content=raw.decode('utf-8')
        revision=sha256(raw+str((info.st_ino,info.st_mtime_ns,info.st_ctime_ns)).encode()).hexdigest()
        return Snapshot(self.origin,self.resource_kind,self.resource_name,content,revision)

    def read(self,target):
        self._target(target)
        with self._locked():return self._read()

    def compare_and_swap(self,expected,content,*,operation_id):
        self._target({'origin':expected.origin,'kind':expected.kind,'resource':expected.resource})
        if type(content) is not str or len(content.encode())>64000:
            raise ValueError('Bounded source required')
        with self._locked():
            if self._read()!=expected:raise RevisionMismatchError('Concurrent source edit preserved')
            # Only this private fixture's adapter is a writer; the shared lock
            # serializes its writers. This is not a CAS guarantee for arbitrary
            # deployment files edited by unrelated external tools.
            fd,temp=tempfile.mkstemp(prefix='staged-',dir=self.root)
            try:
                with os.fdopen(fd,'w') as stream:
                    stream.write(content);stream.flush();os.fsync(stream.fileno())
                os.replace(temp,self.path)
                directory=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
                try:os.fsync(directory)
                finally:os.close(directory)
            finally:
                if os.path.exists(temp):os.unlink(temp)
            return self._read()
