"""Approved controls for the independent observer only. No app activation."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

BASE=Path('/opt/filip-guard-operations')
APP=('filip-guard-ui.service','filip-guard-worker.service','filip-guard-state-backup.service','filip-guard-state-backup.timer')
MONITOR='filip-guard-operator-monitor.service'
TIMER='filip-guard-operator-monitor.timer'


def command(args):return subprocess.run(args,capture_output=True,text=True,timeout=65)


def app_states():return [command(['systemctl','is-active',name]).stdout.strip() for name in APP]


def validate_upgrade(data):
    fields={'action','files','hashes','accepted_installed_hashes','unit','accepted_unit_hashes'}
    names={'operations_alerting.py','operations_observer.py','operations_common_observer.py','operations_healthchecks.py','operations_journal.py','operations_confirm_recovery.py','operations_healthchecks_entry.py'}
    if set(data)!=fields or data['action']!='upgrade-isolated' or set(data['files'])!=names or set(data['hashes'])!=names or set(data['accepted_installed_hashes'])!=names:
        raise ValueError('Fixed reviewed monitor upgrade required')
    for name,text in data['files'].items():
        if type(text) is not str or len(text.encode())>131072 or hashlib.sha256(text.encode()).hexdigest()!=data['hashes'][name]:raise ValueError('Upgrade source digest mismatch')
        compile(text,name,'exec')
        values=data['accepted_installed_hashes'][name]
        if type(values) is not list or not 1<=len(values)<=12 or any(not __import__('re').fullmatch('[0-9a-f]{64}',v) for v in values):raise ValueError('Approved predecessor required')
    unit=data['unit']
    for text in ('ExecStart=/usr/bin/python3 /opt/filip-guard-operations/operations_healthchecks.py --once','ProtectSystem=strict','TimeoutStartSec=45','TimeoutStopSec=5','KillMode=control-group','SendSIGKILL=yes'):
        if text not in unit:raise ValueError('Observer unit protections missing')
    if any(not __import__('re').fullmatch('[0-9a-f]{64}',v) for v in data['accepted_unit_hashes']) or not data['accepted_unit_hashes']:raise ValueError('Reviewed predecessor unit required')


CAPACITY_PROOF_SOURCE = "def observer_capacity_proof(source_directory):\n    # Only disposable 100-customer journals; no existing customer/state/key reads.\n    import tempfile,time,sqlite3,resource\n    sys.path.insert(0,str(source_directory))\n    from operations_alerting import Incidents\n    from operations_observer import collect\n    resource.setrlimit(resource.RLIMIT_CPU,(20,20))\n    with tempfile.TemporaryDirectory(prefix='fg-100-observer-',dir=source_directory) as name:\n        root=Path(name);root.chmod(0o700);state=root/'state';state.mkdir(mode=0o700)\n        ops=root/'ops';ops.mkdir(mode=0o700);journal=Incidents(ops)\n        for n in range(100):\n            directory=state/'sites'/'customers'/format(n,'032x')/'sites'/format(n+1,'032x')\n            directory.mkdir(parents=True,mode=0o700)\n            for parent in directory.parents:\n                if parent==state:break\n                parent.chmod(0o700)\n            path=directory/'repairs.sqlite'\n            with sqlite3.connect(path) as db:\n                db.execute('CREATE TABLE common_repair_plans(plan_id TEXT,actor INTEGER,session_digest TEXT,payload TEXT,expires_at REAL,state TEXT,approval_digest TEXT,approval_metadata TEXT,result TEXT)')\n                db.execute('INSERT INTO common_repair_plans VALUES(?,?,?,?,?,?,?,?,?)',(format(n+1,'032x'),7,'s','{}',100,'outcome_unknown',None,None,None))\n            path.chmod(0o600)\n        started=time.monotonic();result=collect(state,journal,now=1000)\n        elapsed=time.monotonic()-started\n        if result['common_sources_read']!=100 or len(journal.active())!=100 or elapsed>=20:raise ValueError('Bounded native observer capacity not demonstrated')\n        # Also prove five-event incremental delivery using a private synthetic queue.\n        from operations_alerting import emit_model_routes,opaque\n        model=Incidents(root)\n        for n in range(21):model.ai_route('primary' if n%2 else 'reserve',opaque('isolated-upgrade',n),n+1)\n        config=dict(primary_url='https://hc-ping.com/00000000-0000-0000-0000-000000000003',availability_url='https://hc-ping.com/00000000-0000-0000-0000-000000000004',free_plan_confirmed=True,email_channel_confirmed=True,reminders_disabled=True)\n        for remaining in (16,11,6,1,0):\n            if not emit_model_routes(model,config,send=lambda *_:True):raise ValueError('Synthetic route delivery failed')\n            with model.db() as db:\n                if db.execute('SELECT count(*) FROM ai_route_events WHERE delivered=0').fetchone()[0]!=remaining:raise ValueError('Queue failed to progress')\n        # ru_maxrss can retain the parent's pre-exec high-water mark. VmHWM\n        # belongs to this program's current address space after exec.\n        status=Path('/proc/self/status').read_text()\n        peak_rss=int(next(line.split()[1] for line in status.splitlines() if line.startswith('VmHWM:')))\n        if peak_rss>128*1024:raise ValueError('Bounded native observer capacity memory exceeded')\n        return {'architecture':__import__('platform').machine(),'logical_cpus':os.cpu_count(),\n                'memory_mib':os.sysconf('SC_PAGE_SIZE')*os.sysconf('SC_PHYS_PAGES')//1024**2,'customers':100,'incidents_detected':100,'observer_seconds':round(elapsed,4),\n                'peak_rss_kib':peak_rss,\n                'synthetic_alert_transitions':21,'real_ai_calls':0,'smtp_messages':0,'b2_calls':0,\n                'evidence_scope':'native-observer-only-not-full-application-capacity'}\n"
exec(CAPACITY_PROOF_SOURCE,globals())


def upgrade(data):
    global UPGRADE_PHASE
    UPGRADE_PHASE='authorization-and-predecessors'
    import tempfile,shutil
    if os.geteuid()!=0:raise ValueError('Root operator upgrade required')
    validate_upgrade(data);before=app_states()
    if any(value!='inactive' for value in before):raise ValueError('All production app units must remain inactive')
    if BASE.is_symlink() or BASE.stat().st_uid!=0 or BASE.stat().st_mode&0o077:raise ValueError('Existing private observer directory required')
    if shutil.disk_usage('/var/tmp').free<5*1024**3:raise ValueError('Private pilot scratch capacity held')
    saved={}
    for name in data['files']:
        path=BASE/name
        if path.is_symlink():raise ValueError('Observer source link rejected')
        if not path.exists() and name=='operations_common_observer.py':saved[name]=None;continue
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_nlink!=1 or info.st_mode&0o077 or info.st_size>131072:raise ValueError('Private observer file required')
        content=path.read_bytes()
        if hashlib.sha256(content).hexdigest() not in data['accepted_installed_hashes'][name]:raise ValueError('Installed observer is not an approved predecessor')
        saved[name]=content
    unit_path=Path('/etc/systemd/system')/MONITOR
    unit_info=unit_path.lstat();old_unit=unit_path.read_bytes()
    if not stat.S_ISREG(unit_info.st_mode) or unit_info.st_uid!=0 or unit_info.st_mode&0o022 or hashlib.sha256(old_unit).hexdigest() not in data['accepted_unit_hashes']:raise ValueError('Installed observer unit differs')
    UPGRADE_PHASE='isolated-native-capacity'
    with tempfile.TemporaryDirectory(prefix='fg-observer-stage-') as name:
        stage=Path(name);stage.chmod(0o700)
        for filename,text in data['files'].items():(stage/filename).write_text(text)
        # Separate interpreter guarantees the staged modules, not cached imports.
        proof_source=CAPACITY_PROOF_SOURCE
        proof='import sys,json,time,os\nfrom pathlib import Path\n'+proof_source+'\nprint(json.dumps(observer_capacity_proof(Path(sys.argv[1]))))'
        global CAPACITY_FAILURE,MISSING_DEPENDENCY,MISSING_DEPENDENCY_HASH
        CAPACITY_FAILURE='unknown';MISSING_DEPENDENCY='none';MISSING_DEPENDENCY_HASH='none'
        try:
            # Limit physical cgroup memory, not address space. Native ARM64
            # libraries can reserve virtual mappings without consuming that RAM.
            unit='filip-guard-observer-audit-'+hashlib.sha256(str(stage).encode()).hexdigest()[:16]
            checked=subprocess.run(['systemd-run','--quiet','--wait','--pipe','--collect','--unit='+unit,
                '--property=MemoryMax=128M','--property=RuntimeMaxSec=45','--property=TimeoutStopSec=5',
                '--property=NoNewPrivileges=yes','--property=PrivateNetwork=yes',
                '--property=RestrictAddressFamilies=AF_UNIX','--property=ProtectSystem=strict',
                '--property=ProtectHome=yes','--property=ReadWritePaths='+str(stage),
                '--property=InaccessiblePaths=-/etc/filip-guard/secrets -/srv/filip-guard/state',
                '/usr/bin/python3','-I','-B','-c',proof,str(stage)],
                capture_output=True,text=True,check=True,timeout=55)
        except subprocess.CalledProcessError as error:
            for signature,code in (('Cannot allocate memory','memory'),('failed to map segment','memory'),('MemoryError','memory'),('ModuleNotFoundError','dependency'),('SyntaxError','syntax'),('sqlite3.OperationalError','sqlite'),('Bounded native observer capacity','capacity-threshold'),('Queue failed to progress','queue-progress')):
                if signature in error.stderr:CAPACITY_FAILURE=code;break
            missing=__import__('re').search(r"ModuleNotFoundError: No module named '([^'\n]{1,128})'",error.stderr)
            if missing:MISSING_DEPENDENCY_HASH=hashlib.sha256(missing[1].encode()).hexdigest()
            if missing and missing[1] in {'resource','_resource','sqlite3','_sqlite3','ssl','_ssl','hashlib','_hashlib','fcntl','signal','threading','selectors','math','json','operations_alerting','operations_observer','operations_common_observer','operations_journal','operations_events','operations_healthchecks','customer_auth','wordpress_execution_gate','wordpress_secure_https'}:
                MISSING_DEPENDENCY=missing[1]
            if error.returncode<0:CAPACITY_FAILURE='signal-'+str(-error.returncode)
            raise ValueError('Isolated capacity proof did not complete') from None
        except subprocess.TimeoutExpired:
            CAPACITY_FAILURE='wall-clock';raise ValueError('Isolated capacity proof timed out') from None
        report=json.loads(checked.stdout)
    UPGRADE_PHASE='private-recovery-copy'
    revision=hashlib.sha256(json.dumps(data['hashes'],sort_keys=True).encode()).hexdigest()
    recovery=Path('/srv/filip-guard/operations/reviewed-recovery')/('observer-'+revision)
    recovery.mkdir(mode=0o700,parents=True,exist_ok=True)
    if any(p.is_symlink() for p in (recovery,*recovery.parents)) or recovery.stat().st_mode&0o077:raise ValueError('Private recovery directory required')
    for name,content in {**saved,MONITOR:old_unit}.items():
        if content is None:continue
        target=recovery/name
        if target.exists():
            if target.is_symlink() or target.read_bytes()!=content:raise ValueError('Retained predecessor backup differs')
        else:
            fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,'wb') as output:output.write(content);output.flush();os.fsync(output.fileno())
    was_active=command(['systemctl','is-active',TIMER]).stdout.strip()=='active'
    def checked_systemctl(*args):subprocess.run(['systemctl',*args],capture_output=True,check=True,timeout=20)
    def replace(path,content,mode):
        fd,tmp=tempfile.mkstemp(prefix='.fg-upgrade-',dir=path.parent)
        try:
            os.fchmod(fd,mode)
            with os.fdopen(fd,'wb') as output:output.write(content);output.flush();os.fsync(output.fileno())
            os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    UPGRADE_PHASE='operator-only-atomic-install'
    checked_systemctl('stop',TIMER);checked_systemctl('stop',MONITOR)
    try:
        for name,text in data['files'].items():replace(BASE/name,text.encode(),0o600)
        replace(unit_path,data['unit'].encode(),0o644)
        subprocess.run(['systemd-analyze','verify',str(unit_path)],capture_output=True,check=True,timeout=15)
        checked_systemctl('daemon-reload')
        if app_states()!=before:raise ValueError('Application state changed unexpectedly')
    except BaseException:
        for name,content in saved.items():
            if content is not None:replace(BASE/name,content,0o600)
        replace(unit_path,old_unit,0o644);checked_systemctl('daemon-reload')
        if was_active:checked_systemctl('start',TIMER)
        raise
    if was_active:checked_systemctl('start',TIMER)
    UPGRADE_PHASE='application-state-confirmation'
    if app_states()!=before:raise ValueError('Application state changed outside operator upgrade')
    return {'status':'operator-upgraded-isolated','production_active':False,'guard_unit_states_unchanged':app_states()==before,
            'config_unchanged':True,'operator_timer_restored':was_active,'installed_manifest_sha256':revision,'capacity':report}


def run(data):
    if data.get('action')=='upgrade-isolated':return upgrade(data)
    if os.geteuid()!=0:raise ValueError('Root operator controller required')
    if set(data)!={'action','hashes','free_plan_confirmed','email_channel_confirmed','external_down_seen'}:raise ValueError('Fixed request required')
    action=data['action']
    if action not in ('inspect','activate','synthetic-failure','synthetic-recovery'):raise ValueError('Unapproved control')
    before=app_states()
    if any(s!='inactive' for s in before):raise ValueError('Application remains held for this phase')
    expected={'operations_alerting.py','operations_observer.py','operations_common_observer.py','operations_healthchecks.py','operations_journal.py','operations_confirm_recovery.py','operations_healthchecks_entry.py'}
    if set(data['hashes'])!=expected or BASE.is_symlink():raise ValueError('Reviewed installed observer required')
    for name,digest in data['hashes'].items():
        path=BASE/name;info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022 or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('Installed observer differs')
    sys.path.insert(0,str(BASE))
    from operations_healthchecks import private_json
    from operations_alerting import endpoint,Incidents,opaque
    config_path=Path('/etc/filip-guard/healthchecks.json')
    present=config_path.exists()
    report=dict(status='operator-inspected',config_present=present,action=action,production_active=False,groq_calls=0,b2_calls=0)
    if action!='inspect':
        if data['free_plan_confirmed'] is not True or data['email_channel_confirmed'] is not True:raise ValueError('Free account and verified email evidence required')
        if not present:return {**report,'status':'operator-held-missing-private-config','guard_unit_states_unchanged':app_states()==before}
        config=private_json(config_path)
        if config.get('authorized') is not True or any(config.get(k) is not False for k in ('expected_ui','expected_worker','expected_ai','expected_backup','recover_worker')):raise ValueError('Application expected-state flags must stay held')
        endpoint(config['host_url']);endpoint(config['incident_url'])
        if config['host_url']==config['incident_url']:raise ValueError('Separate ingestion endpoints required')
        if action=='activate':
            if command(['systemctl','start',MONITOR]).returncode:raise ValueError('Initial observer tick did not succeed')
            if command(['systemctl','enable','--now',TIMER]).returncode:raise ValueError('Observer timer did not start')
        else:
            journal=Incidents('/srv/filip-guard/operations');source=opaque('healthchecks-integration-test-v1')
            if action=='synthetic-failure':journal.fail('observer',source,time.time())
            else:
                if data['external_down_seen'] is not True:raise ValueError('External failure observation required before synthetic recovery')
                if source not in {r[0] for r in journal.active()}:raise ValueError('Existing synthetic incident required')
                journal.confirm(source,opaque('verified-external-synthetic-failure'),time.time())
            if command(['systemctl','start',MONITOR]).returncode:raise ValueError('Observer delivery needs review')
        report['status']='operator-action-completed'
    report['operator_timer_active']=command(['systemctl','is-active',TIMER]).stdout.strip()=='active'
    report['guard_unit_states_unchanged']=app_states()==before
    if not report['guard_unit_states_unchanged']:raise ValueError('Application unit state changed unexpectedly')
    return report


if __name__=='__main__':
    try:
        raw=sys.stdin.buffer.read(512*1024+1)
        if len(raw)>512*1024:raise ValueError('Request size exceeded')
        report=run(json.loads(raw))
    except Exception:report={'status':'operator-control-held-or-failed','production_active':False,'failure_phase':globals().get('UPGRADE_PHASE','control-validation'),'capacity_failure':globals().get('CAPACITY_FAILURE','not-entered'),'missing_dependency':globals().get('MISSING_DEPENDENCY','none'),'missing_dependency_sha256':globals().get('MISSING_DEPENDENCY_HASH','none')}
    print(json.dumps(report,sort_keys=True))
