"""One-off encrypted operator configuration over existing pinned SSH only.

No web listener, product feature, inference, SMTP or synthetic Healthchecks ping.
GitHub environment secrets enter stdin; persistent new URL storage is ciphertext.
"""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

BASE=Path('/opt/filip-guard-operations')
CONFIG=Path('/etc/filip-guard/healthchecks.json')
CIPHER=Path('/etc/filip-guard/ai-model-checks.cred')
UNIT=Path('/etc/systemd/system/filip-guard-operator-monitor.service')
OPS=Path('/srv/filip-guard/operations')
MONITOR='filip-guard-operator-monitor.service'
TIMER='filip-guard-operator-monitor.timer'
CREDENTIAL='ai-model-checks'
PHASE='authorization'
NATIVE_FAILURE='not-entered'
CREDENTIAL_LAYOUT={}
NATIVE_EXIT=None
NATIVE_SERVICE_REASON='unknown'
FLAGS=('expected_ui','expected_worker','expected_ai','expected_backup','recover_worker')
APP=('filip-guard-ui.service','filip-guard-worker.service','filip-guard-state-backup.service','filip-guard-state-backup.timer')


def call(args,*,data=None,timeout=30):
    global NATIVE_FAILURE,CREDENTIAL_LAYOUT,NATIVE_EXIT,NATIVE_SERVICE_REASON
    native=args[0]=='systemd-run' and PHASE=='native-credential-mount'
    try:result=subprocess.run(args,input=data,capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired:
        if native:NATIVE_FAILURE='deadline'
        raise ValueError('Encrypted operator operation deadline') from None
    if native:
        NATIVE_EXIT=result.returncode
        for line in result.stdout.splitlines():
            try:record=json.loads(line)
            except (ValueError,UnicodeError):continue
            layout=record.get('credential_layout') if type(record) is dict else None
            if (type(layout) is dict and set(layout)=={'root_owned','regular','private','links','read_only'}
                    and all(type(layout[k]) is bool for k in ('root_owned','regular','private','read_only'))
                    and type(layout['links']) is int and 0<=layout['links']<=16):CREDENTIAL_LAYOUT=layout
        if result.returncode:
            NATIVE_FAILURE='credential-setup' if result.returncode==243 else 'unknown'
            unit=next((x.split('=',1)[1] for x in args if x.startswith('--unit=fg-encrypted-ai-proof-')),None)
            if unit is not None:
                journal=subprocess.run(['journalctl','--unit='+unit,'--no-pager','--lines=30','--output=cat'],capture_output=True,timeout=5)
                detail=journal.stdout.decode('utf-8','replace')
                for signature,reason in (('Permission denied','permission'),('Operation not permitted','operation-denied'),('No such file or directory','missing-file'),('not supported','unsupported'),('Read-only file system','read-only'),('Bad message','bad-message'),('Failed to decrypt','decrypt'),('Failed to load credential','load'),('insecure','insecure'),('No space left','space')):
                    if signature in detail:NATIVE_SERVICE_REASON=reason;break
            text=result.stderr.decode('utf-8','replace')
            for signature,code in (('KeyError','credential-environment'),('FileNotFoundError','credential-file-missing'),('NameError','python-name'),('ImportError','dependency'),('ValueError','python-value'),('Invalid argument','invalid-argument'),('Failed to set up mount namespacing','namespace'),('Failed at step NAMESPACE','namespace'),('Failed at step EXEC','exec'),('unrecognized option','unsupported-option'),('Failed to connect to bus','systemd-bus'),('Failed to start transient service','transient-start'),('Unknown assignment','systemd-property'),('Unknown property','systemd-property'),
                    ('Failed to load credential','credential-load'),('Failed to decrypt credential','credential-load'),
                    ('Root-controlled private configuration required','credential-file-layout'),
                    ('ModuleNotFoundError','dependency'),('PermissionError','permission'),
                    ('MemoryError','memory'),('Cannot allocate memory','memory'),('AssertionError','assertion'),
                    ('SyntaxError','syntax'),('TypeError','type')):
                if signature in text:NATIVE_FAILURE=code;break
    if result.returncode:raise ValueError('Encrypted operator operation held')
    return result.stdout


def private_read(path,limit=131072):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_nlink!=1
                or info.st_mode&0o022 or info.st_size>limit):raise ValueError('Reviewed root file required')
        return stream.read(limit+1)


def write(path,data,mode=0o600):
    fd,name=tempfile.mkstemp(prefix='.fg-ai-credential-',dir=path.parent)
    try:
        os.fchmod(fd,mode)
        with os.fdopen(fd,'wb') as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(name,path)
        directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(directory)
        finally:os.close(directory)
    finally:
        if os.path.exists(name):os.unlink(name)


def inactive():
    for unit in APP:
        result=subprocess.run(['systemctl','is-active',unit],capture_output=True,timeout=5)
        if result.stdout.strip()!=b'inactive':raise ValueError('Production must remain inactive')


def encrypt(value):
    return call(['systemd-creds','--with-key=host','--name='+CREDENTIAL,'encrypt','-','-'],data=value)


def decrypt(value):
    return call(['systemd-creds','--name='+CREDENTIAL,'decrypt','-','-'],data=value)


def native_proof(source):
    global PHASE
    # Synthetic fixture only; the candidate's credential reader is executed in
    # the actual native systemd credential sandbox, not merely mocked.
    payload={'primary_url':'https://hc-ping.com/00000000-0000-0000-0000-000000000003',
             'availability_url':'https://hc-ping.com/00000000-0000-0000-0000-000000000004',
             'free_plan_confirmed':True,'email_channel_confirmed':True,'reminders_disabled':True}
    raw=json.dumps(payload,sort_keys=True).encode()
    PHASE='native-encrypt';cipher=encrypt(raw)
    PHASE='native-decrypt'
    if raw in cipher or decrypt(cipher)!=raw:raise ValueError('Encrypted roundtrip not proved')
    with tempfile.TemporaryDirectory(prefix='fg-ai-credential-proof-',dir='/run') as name:
        path=Path(name)/'ai-model-checks';write(path,cipher)
        # Source is public. No original configuration or actual customer state read.
        code=('import sys,json\nsys.path.insert(0,'+repr(str(BASE))+')\n'
              'from pathlib import Path\nnamespace={"__name__":"offline_credential_reader"}\nexec('+repr(source)+',namespace)\n'
              'config={"host_url":"https://hc-ping.com/00000000-0000-0000-0000-000000000001",'
              '"incident_url":"https://hc-ping.com/00000000-0000-0000-0000-000000000002"}\n'
              'received=namespace["with_model_credentials"](config,{},encrypted_path=Path('+repr(str(path))+'))\n'
              'assert received["ai_model_checks"]=='+repr(payload)+'\n'
              'print(json.dumps({"credential_read":True,"memory_backed":True,"real_ai_calls":0}))\n')
        script=Path(name)/'proof.py';write(script,code.encode())
        PHASE='native-credential-mount'
        result=call(['systemd-run','--quiet','--wait','--pipe','--collect',
                     '--unit=fg-encrypted-ai-proof-'+os.urandom(5).hex(),
                     '--property=PrivateNetwork=yes','--property=RestrictAddressFamilies=AF_UNIX',
                     '--property=NoNewPrivileges=yes','--property=ProtectSystem=strict',
                     '--property=ProtectHome=yes','--property=PrivateTmp=yes',
                     '--property=ProtectKernelTunables=yes','--property=ProtectKernelModules=yes',
                     '--property=ProtectControlGroups=yes','--property=RestrictSUIDSGID=yes',
                     '--property=CapabilityBoundingSet=CAP_DAC_READ_SEARCH','--property=MemoryMax=128M',
                     '--property=RuntimeMaxSec=20','--property=TimeoutStopSec=5',
                     '--property=InaccessiblePaths=-/etc/filip-guard/secrets -/srv/filip-guard/state',
                     '/usr/bin/python3','-I','-B',str(script)],timeout=35)
        proof=json.loads(result.splitlines()[-1])
        if proof!={'credential_read':True,'memory_backed':True,'real_ai_calls':0}:raise ValueError('Native credential proof failed')
    return proof


def dispatch(data):
    global PHASE
    PHASE='authorization'
    if os.geteuid()!=0:raise ValueError('Root operator required')
    modes=('prepare-encrypted-ai-entry','install-encrypted-ai-checks','resume-encrypted-ai-checks')
    fields={'action','monitor_source','expected_monitor_sha256','expected_unit_sha256'}
    mode=data.get('action')
    if mode not in modes or set(data)!=(fields|{'checks'} if mode==modes[1] else fields):raise ValueError('Fixed one-off operator request required')
    inactive();PHASE='private-config-reader'
    sys.path.insert(0,str(BASE))
    from operations_healthchecks import private_json
    from operations_alerting import model_check_config
    PHASE='private-config-read';config=private_json(CONFIG)
    required={'schema','authorized','host_url','incident_url',*FLAGS}
    PHASE='private-config-schema'
    if set(config) not in (required,required|{'ai_model_checks'}) or config['schema']!=1:
        raise ValueError('Existing operator configuration schema required')
    PHASE='private-config-authorization'
    if config['authorized'] is not True:raise ValueError('Existing operator authorization required')
    PHASE='private-config-expected-state'
    if any(config[k] is not False for k in FLAGS):raise ValueError('Application expected-state flags must stay held')
    if mode==modes[2]:
        # Recover only a fully saved owner entry; no secret leaves the server.
        checks=config.get('ai_model_checks')
        if checks is None and (CIPHER.exists() or CIPHER.is_symlink()):
            checks=json.loads(decrypt(private_read(CIPHER)))
        if checks is None:
            draft=CONFIG.with_name('healthchecks.ai-entry.pending.json')
            values={}
            if draft.exists() or draft.is_symlink():
                saved=private_json(draft)
                if (set(saved)!={'schema','base_sha256','values'} or saved['schema']!=1
                        or saved['base_sha256']!=hashlib.sha256(private_read(CONFIG)).hexdigest()
                        or type(saved['values']) is not dict
                        or not set(saved['values'])<={'primary_url','availability_url'}):
                    raise ValueError('Existing private draft binding differs')
                values=saved['values']
            missing=[name for name in ('primary_url','availability_url') if name not in values]
            if missing:return {'status':'encrypted-ai-entry-awaiting-private-input','missing_fields':missing,
                               'real_ai_calls':0,'production_active':False}
            checks={**values,'free_plan_confirmed':True,'email_channel_confirmed':True,'reminders_disabled':True}
        return dispatch({**data,'action':modes[1],'checks':checks})
    candidate=data['monitor_source'].encode()
    compile(candidate,'reviewed_monitor','exec')
    PHASE='reviewed-predecessor';old=private_read(BASE/'operations_healthchecks.py')
    old_unit=private_read(UNIT)
    candidate_sha=hashlib.sha256(candidate).hexdigest()
    unit_sha=hashlib.sha256(old_unit).hexdigest()
    binding={'candidate_sha256':candidate_sha,'predecessor_sha256':data['expected_monitor_sha256'],
             'predecessor_unit_sha256':data['expected_unit_sha256']}
    credential_line=b''
    if (mode==modes[1] and CIPHER.exists() and old==candidate
            and hashlib.sha256(old_unit).hexdigest()==data['expected_unit_sha256']):
        model_check_config(data['checks'],other_urls=(config['host_url'],config['incident_url']))
        if json.loads(decrypt(private_read(CIPHER)))!=data['checks']:raise ValueError('Existing encrypted checks differ')
        return {'status':'encrypted-ai-checks-already-installed-not-live-validated','real_ai_calls':0,'production_active':False}
    if hashlib.sha256(old).hexdigest()!=data['expected_monitor_sha256'] or unit_sha!=data['expected_unit_sha256']:
        raise ValueError('Installed predecessor differs')
    if b'LoadCredentialEncrypted=' in old_unit:raise ValueError('Unexpected existing credential directive')
    receipt=OPS/'encrypted-ai-entry-ready.json'
    if mode==modes[0]:
        proof=native_proof(data['monitor_source'])
        PHASE='proof-receipt'
        write(receipt,json.dumps(binding,sort_keys=True).encode())
        return {'status':'encrypted-ai-entry-preflight-passed','proof':proof,'real_ai_calls':0,
                'production_active':False,'public_listeners_created':0,'config_unchanged':True}
    if json.loads(private_read(receipt))!=binding:raise ValueError('Matching native proof required before private input')
    checks=data['checks'];model_check_config(checks,other_urls=(config['host_url'],config['incident_url']))
    if 'ai_model_checks' in config and config['ai_model_checks']!=checks:raise ValueError('Existing checks differ')
    # Preserve any old partial entry; never silently overwrite its saved value.
    draft=CONFIG.with_name('healthchecks.ai-entry.pending.json')
    if draft.exists() or draft.is_symlink():
        saved=private_json(draft)
        if saved.get('base_sha256')!=hashlib.sha256(private_read(CONFIG)).hexdigest():raise ValueError('Existing private draft binding differs')
        if any(checks.get(k)!=v for k,v in saved.get('values',{}).items()):raise ValueError('Existing private draft differs')
    raw=json.dumps(checks,sort_keys=True).encode()
    if CIPHER.exists() or CIPHER.is_symlink():
        cipher=private_read(CIPHER)
        if json.loads(decrypt(cipher))!=checks:raise ValueError('Existing encrypted input differs')
    else:
        cipher=encrypt(raw)
        if decrypt(cipher)!=raw:raise ValueError('Cipher readback mismatch')
        write(CIPHER,cipher)
    # Backup only public sources/unit. Original private config is not copied or rewritten.
    recovery=OPS/('encrypted-ai-entry-'+candidate_sha)
    recovery.mkdir(mode=0o700,exist_ok=True)
    for filename,content in (('operations_healthchecks.py',old),('operator-monitor.service',old_unit)):
        target=recovery/filename
        if target.exists():
            if private_read(target)!=content:raise ValueError('Public-source recovery differs')
        else:write(target,content)
    was_active=subprocess.run(['systemctl','is-active',TIMER],capture_output=True,timeout=5).stdout.strip()==b'active'
    call(['systemctl','stop',TIMER])
    try:
        call(['systemctl','stop',MONITOR])
        inactive()
        if private_read(BASE/'operations_healthchecks.py')!=old or private_read(UNIT)!=old_unit:raise ValueError('Concurrent operator change')
        write(BASE/'operations_healthchecks.py',candidate)
        write(UNIT,old_unit,0o644)
        call(['systemctl','daemon-reload'])
        inactive()
    except BaseException:
        write(BASE/'operations_healthchecks.py',old);write(UNIT,old_unit,0o644)
        call(['systemctl','daemon-reload'])
        if was_active:call(['systemctl','start',TIMER])
        raise
    if was_active:call(['systemctl','start',TIMER])
    return {'status':'encrypted-ai-checks-installed-not-live-validated','real_ai_calls':0,
            'production_active':False,'private_config_unchanged':True,'persistent_url_storage':'encrypted','credential_transport':'bounded-decryptor-pipe',
            'operator_timer_restored':was_active,'public_listeners_created':0}


def interactive_entry(data,prompt):
    """Hidden owner entry; each accepted slot survives a disconnected TTY encrypted."""
    import fcntl
    sys.path.insert(0,str(BASE))
    from operations_alerting import endpoint,model_check_config
    # Resume or finish an already saved full entry without asking again.
    result=dispatch({**data,'action':'resume-encrypted-ai-checks'})
    if result['status']!='encrypted-ai-entry-awaiting-private-input':return result
    fd=os.open(CONFIG.with_name('healthchecks.ai-entry.lock'),os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_nlink!=1 or info.st_mode&0o077:
            raise ValueError('Private entry lock required')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        original=private_read(CONFIG);config=json.loads(original)
        binding={'candidate_sha256':hashlib.sha256(data['monitor_source'].encode()).hexdigest(),
                 'predecessor_sha256':data['expected_monitor_sha256'],
                 'predecessor_unit_sha256':data['expected_unit_sha256']}
        if json.loads(private_read(OPS/'encrypted-ai-entry-ready.json'))!=binding:
            raise ValueError('Existing native proof required before private input')
        def unchanged():
            inactive()
            if (private_read(CONFIG)!=original
                    or hashlib.sha256(private_read(BASE/'operations_healthchecks.py')).hexdigest()!=binding['predecessor_sha256']
                    or hashlib.sha256(private_read(UNIT)).hexdigest()!=binding['predecessor_unit_sha256']):
                raise ValueError('Private entry predecessor changed')
        unchanged()
        base={'schema':1,'config_sha256':hashlib.sha256(original).hexdigest(),'binding':binding}
        pending=CONFIG.with_name('ai-model-checks.pending.cred');values={}
        if pending.exists() or pending.is_symlink():
            saved=json.loads(decrypt(private_read(pending)))
            if (type(saved) is not dict or set(saved)!=set(base)|{'values'}
                    or any(saved[k]!=v for k,v in base.items()) or type(saved['values']) is not dict
                    or not set(saved['values'])<={'primary_url','availability_url'}):
                raise ValueError('Encrypted entry binding differs')
            values=saved['values']
        draft=CONFIG.with_name('healthchecks.ai-entry.pending.json')
        if draft.exists() or draft.is_symlink():
            saved=json.loads(private_read(draft))
            if (set(saved)!={'schema','base_sha256','values'} or saved['schema']!=1
                    or saved['base_sha256']!=base['config_sha256'] or type(saved['values']) is not dict
                    or not set(saved['values'])<={'primary_url','availability_url'}):
                raise ValueError('Legacy draft binding differs')
            for k,v in saved['values'].items():
                if k in values and values[k]!=v:raise ValueError('Saved private entries differ')
                values[k]=v
        others=(config['host_url'],config['incident_url'])
        def validate():
            for v in values.values():
                endpoint(v)
                if v in others:raise ValueError('Separate model lanes required')
            if len(set(values.values()))!=len(values):raise ValueError('Separate model lanes required')
        validate()
        for slot in ('primary_url','availability_url'):
            if slot in values:continue
            values[slot]=endpoint(prompt(slot));validate();unchanged()
            raw=json.dumps({**base,'values':values},sort_keys=True).encode()
            cipher=encrypt(raw)
            if raw in cipher or decrypt(cipher)!=raw:raise ValueError('Encrypted slot readback failed')
            write(pending,cipher)
        checks={**values,'free_plan_confirmed':True,'email_channel_confirmed':True,'reminders_disabled':True}
        model_check_config(checks,other_urls=others);unchanged()
        return dispatch({**data,'action':'install-encrypted-ai-checks','checks':checks})
    finally:os.close(fd)


if __name__=='__main__':
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        raw=sys.stdin.buffer.read(262145)
        if len(raw)>262144:raise ValueError('Bounded request required')
        report=dispatch(json.loads(raw))
    except Exception:
        report={'status':'encrypted-ai-entry-held','phase':PHASE,'native_failure':NATIVE_FAILURE,
                'credential_layout':CREDENTIAL_LAYOUT,'native_exit_status':NATIVE_EXIT,'native_service_reason':NATIVE_SERVICE_REASON,'real_ai_calls':0,'production_active':False}
    print(json.dumps(report,sort_keys=True))
