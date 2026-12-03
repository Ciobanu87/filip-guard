"""JSON function-call execution for JavaScript/PHP in a disposable Linux jail.

This extends the existing source-code laboratory; it is not a hosting or
deployment adapter. Expected results and acceptance decisions stay outside the
candidate process. Missing runtime/isolation fails closed. No credentials, model
provider, client site or external network is used.
"""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile

from isolated_code_adapter import NamespacePythonSandbox, SandboxUnavailable
from code_investigator import investigation_timeout


BOOTSTRAP = r'''
import ctypes, errno, json, os, resource, socket, sys
runtime=sys.argv[1]
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
resource.setrlimit(resource.RLIMIT_CPU,(3,3))
resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3))
resource.setrlimit(resource.RLIMIT_FSIZE,(1024**2,1024**2))
resource.setrlimit(resource.RLIMIT_NOFILE,(64,64))
# Kernel thread counts share a uid outside this namespace. This is an additional
# ceiling, not the primary Worker boundary: Node permissions below deny Workers.
resource.setrlimit(resource.RLIMIT_NPROC,(256,256))
os.umask(0o077)
if int(open('/proc/self/status').read().split('CapEff:')[1].splitlines()[0],16):
 raise RuntimeError('Capabilities not removed')
lib=ctypes.CDLL('libseccomp.so.2')
lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p]
lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint]
lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_release.argtypes=[ctypes.c_void_p]
class Compare(ctypes.Structure):
 _fields_=[('arg',ctypes.c_uint),('op',ctypes.c_uint),('a',ctypes.c_uint64),('b',ctypes.c_uint64)]
lib.seccomp_rule_add_array.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint,ctypes.POINTER(Compare)]
ctx=lib.seccomp_init(0x7fff0000)
if not ctx:raise RuntimeError('Syscall policy unavailable')
try:
 for name in ('socket','socketpair','connect','bind','listen','accept','accept4',
              'fork','vfork','execveat','ptrace','mount','umount2','unshare','setns',
              'pivot_root','open_by_handle_at','bpf','keyctl','setsid','setpgid',
              'process_vm_readv','process_vm_writev','memfd_create','shmget','shmat',
              'msgget','semget','io_uring_setup','io_uring_enter','io_uring_register'):
  n=lib.seccomp_syscall_resolve_name(name.encode())
  if n>=0 and lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,n,0):raise RuntimeError('Syscall rule refused')
 # Node/libuv require real threads. Only CLONE_THREAD may pass; process clones
 # and fork/vfork remain forbidden. ENOSYS makes libc use inspectable clone flags.
 n=lib.seccomp_syscall_resolve_name(b'clone3')
 if n>=0 and lib.seccomp_rule_add(ctx,0x00050000|errno.ENOSYS,n,0):raise RuntimeError('clone3 rule refused')
 n=lib.seccomp_syscall_resolve_name(b'clone')
 compare=Compare(0,7,0x10000,0)
 if n>=0 and lib.seccomp_rule_add_array(ctx,0x00050000|errno.EPERM,n,1,ctypes.byref(compare)):
  raise RuntimeError('Process clone rule refused')
 if lib.seccomp_load(ctx):raise RuntimeError('Syscall policy refused')
finally:lib.seccomp_release(ctx)
# Test the network rule from trusted bootstrap code before executing a candidate.
# A policy that was not actually enforced must hold, even if setup returned zero.
try:
 probe=socket.socket()
except PermissionError:pass
else:
 probe.close();raise RuntimeError('Sandbox network restriction not enforced')
if runtime=='javascript':
 command=['/runtime','--permission','--allow-fs-read=/runner.cjs',
          '--allow-fs-read=/work/site_logic.cjs',
          '--jitless','--single-threaded','--single-threaded-gc',
          '--v8-pool-size=1','--max-old-space-size=48','/runner.cjs']
elif runtime=='php':
 command=['/runtime','-n','-d','memory_limit=64M','-d','display_errors=stderr',
          '-d','log_errors=0','-d','disable_functions=exec,shell_exec,system,passthru,popen,proc_open,pcntl_exec,pcntl_fork',
          '/runner.php']
else:raise RuntimeError('Unknown runtime')
# seccomp restrictions and resource limits survive this final runtime exec.
os.execv(command[0],command)
'''

JS_RUNNER = r'''
'use strict';
const fs = require('fs');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
(async () => {
const keepAlive = setInterval(() => {}, 1000);
try {
  const exported = require('/work/site_logic.cjs');
  const fn = exported[input.function];
  if (typeof fn !== 'function') throw new TypeError('Function unavailable');
  const value = await fn(...input.args);
  if (typeof value === 'undefined') throw new TypeError('JSON return required');
  process.stdout.write(JSON.stringify({returned:value}));
} catch (error) {
  process.stdout.write(JSON.stringify({error_type:error && error.name || 'Error'}));
} finally { clearInterval(keepAlive); }
})();
'''

PHP_RUNNER = r'''<?php
$input=json_decode(file_get_contents('php://stdin'),true,512,JSON_THROW_ON_ERROR);
try {
 require '/work/site_logic.php';
 $fn=$input['function'];
 if (!function_exists($fn)) { throw new TypeError('Function unavailable'); }
 $result=call_user_func_array($fn,$input['args']);
 echo json_encode(array('returned'=>$result),JSON_THROW_ON_ERROR);
} catch (Throwable $error) {
 echo json_encode(array('error_type'=>get_class($error)),JSON_THROW_ON_ERROR);
}
'''


class PolyglotSandbox:
    """Bounded sync JSON functions only, with no host execution fallback."""
    def __init__(self, *, seconds=7, runtimes=None):
        if type(seconds) is not int or not 1<=seconds<=10:
            raise ValueError('Bounded sandbox deadline required')
        self.seconds=seconds
        self.runtimes=dict(runtimes or {})

    def runtime_path(self, runtime):
        if runtime not in ('javascript','php'):raise ValueError('Unsupported runtime')
        configured=self.runtimes.get(runtime)
        path=configured or shutil.which('node' if runtime=='javascript' else 'php')
        if not path or not Path(path).is_file():raise SandboxUnavailable('Required language runtime not installed')
        return str(Path(path).resolve())

    def runtime_availability(self):
        """Report missing runtimes explicitly; this never downloads or substitutes."""
        available={}
        for runtime in ('javascript','php'):
            try:self.runtime_path(runtime);available[runtime]=True
            except SandboxUnavailable:available[runtime]=False
        return available

    def call(self, runtime, source, function, args=(), kwargs=None):
        investigation_timeout(self.seconds)
        if runtime=='python':return NamespacePythonSandbox(seconds=min(self.seconds,10)).call(source,function,args,kwargs)
        executable=self.runtime_path(runtime)
        if (type(source) is not str or len(source.encode())>64000
                or type(function) is not str or not re.fullmatch('[a-z][a-zA-Z0-9_]{0,63}',function)
                or not isinstance(args,(list,tuple)) or kwargs not in (None,{})):
            raise ValueError('Bounded positional JSON invocation required')
        request=json.dumps({'function':function,'args':args},allow_nan=False)
        if len(request.encode())>32000:raise ValueError('Sandbox inputs too large')
        unshare=shutil.which('unshare');bwrap=shutil.which('bwrap')
        if not unshare or not bwrap or not Path('/usr/bin/python3').is_file():
            raise SandboxUnavailable('Namespace sandbox not installed')
        with tempfile.TemporaryDirectory(prefix='fg-polyglot-') as directory:
            root=Path(directory)
            ext='cjs' if runtime=='javascript' else 'php'
            code=root/('site_logic.'+ext);code.write_text(source);code.chmod(0o400)
            bootstrap=root/'bootstrap.py';bootstrap.write_text(BOOTSTRAP);bootstrap.chmod(0o400)
            runner=root/('runner.'+ext);runner.write_text(JS_RUNNER if runtime=='javascript' else PHP_RUNNER);runner.chmod(0o400)
            command=[unshare,'--user','--map-root-user','--net','--mount','--pid','--ipc','--uts','--fork','--kill-child',
                     bwrap,'--die-with-parent','--new-session','--clearenv','--ro-bind','/usr/lib','/usr/lib',
                     '--ro-bind',str(Path('/usr/bin/python3').resolve()),str(Path('/usr/bin/python3').resolve()),
                     '--ro-bind',executable,'/runtime']
            for path in ('/lib','/lib64'):
                if Path(path).exists():command+=['--ro-bind',path,path]
            command+=['--proc','/proc','--dev','/dev','--size',str(16*1024**2),'--tmpfs','/tmp','--dir','/work',
                      '--ro-bind',str(code),'/work/site_logic.'+ext,'--ro-bind',str(bootstrap),'/bootstrap.py',
                      '--ro-bind',str(runner),'/runner.'+ext,'--remount-ro','/dev','--remount-ro','/proc',
                      '--remount-ro','/','--chdir','/tmp','--cap-drop','ALL',
                      str(Path('/usr/bin/python3').resolve()),'-I','-S','/bootstrap.py',runtime]
            with tempfile.TemporaryFile() as output,tempfile.TemporaryFile() as errors:
                investigation_timeout(self.seconds)
                process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=output,stderr=errors,
                    env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},start_new_session=True,close_fds=True)
                try:process.communicate(request.encode(),timeout=investigation_timeout(self.seconds))
                except (subprocess.TimeoutExpired, TimeoutError):
                    os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=3)
                    return {'sandbox_status':'timeout'}
                finally:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    process.wait(timeout=3)
                output.seek(0);raw=output.read(65537)
                if process.returncode!=0:raise SandboxUnavailable('Language runtime execution or sandbox admission failed')
                if len(raw)>65536:raise ValueError('Candidate output too large')
                try:result=json.loads(raw)
                except (ValueError,UnicodeError):raise ValueError('Candidate output is not one JSON object') from None
                if type(result) is not dict or set(result) not in ({'returned'},{'error_type'}):
                    raise ValueError('Candidate output contract rejected')
                return {'sandbox_status':'completed',**result}
