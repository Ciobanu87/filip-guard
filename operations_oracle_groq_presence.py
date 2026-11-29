"""Gated Oracle metadata operations; no network or credential read on import.

Legacy presence reads no key. The separately approved catalogue mode may use
the installed key only on Oracle for one non-inference official metadata GET.
"""
import json
import os
from pathlib import Path
import shlex
import sys
from operations_oracle_ssh_probe import run_pinned_command

REMOTE = r'''
import json,os,pwd,stat,subprocess
from pathlib import Path
settings={}
config=Path('/etc/filip-guard/runtime.env')
if config.is_file():
    for line in config.read_text().splitlines():
        if line and not line.startswith('#') and '=' in line:
            name,value=line.split('=',1);settings[name]=value.strip().strip('"').strip("'")
key_path=settings.get('FG_GROQ_API_KEY_FILE')
candidates=[]
if key_path:candidates.append(Path(key_path))
secret_root=Path('/etc/filip-guard/secrets')
if secret_root.is_dir():
    for path in secret_root.rglob('*'):
        if len(path.relative_to(secret_root).parts)<=3 and 'groq' in path.name.lower():candidates.append(path)
for value in ('/run/credentials/filip-guard/groq-key','/etc/filip-guard/secrets/groq-key','/etc/filip-guard/secrets/groq.key','/etc/filip-guard/secrets/groq-api-key'):
    candidates.append(Path(value))
present=private=readable=False
for path in set(candidates):
    try:info=path.lstat()
    except FileNotFoundError:continue
    if not stat.S_ISREG(info.st_mode) or info.st_size==0:continue
    present=True
    safe=not bool(info.st_mode & 0o077) and info.st_nlink==1
    private=private or safe
    result=subprocess.run(['/usr/sbin/runuser','-u','filipguard','--','/usr/bin/python3','-c',
        'import os,sys;sys.exit(0 if os.access(sys.argv[1],os.R_OK) else 1)',str(path)],capture_output=True,timeout=10)
    readable=readable or (safe and result.returncode==0)
units={}
for name in ('filip-guard-ui.service','filip-guard-worker.service','filip-guard-state-backup.timer'):
    result=subprocess.run(['/usr/bin/systemctl','is-active',name],capture_output=True,text=True,timeout=10)
    units[name]=result.stdout.strip()=='inactive'
print(json.dumps({'status':'groq-presence-read-only-verified','configured_key_file_reference':bool(key_path),
 'groq_named_nonempty_file_found':present,'private_key_file_found':private,'private_key_file_readable_by_app':readable,
 'inline_groq_secret_configured':any(bool(settings.get(k)) for k in ('GROQ_API_KEY','FG_GROQ_API_KEY')),
 'free_provider_configured':settings.get('FG_AI_PROVIDER')=='groq-free',
 'free_plan_confirmation_configured':settings.get('FG_AI_FREE_PLAN_CONFIRMED')=='1',
 'ai_authorization_off':settings.get('FG_AI_AUTHORIZED')=='0',
 'services_remain_inactive':all(units.values()),'groq_api_calls':0,'key_file_contents_read':False}))
'''


# Separately gated read-only metadata operation. This source is sent in memory
# through pinned SSH; it is NOT installed, scheduled or executed on import.
REMOTE_CATALOGUE = r'''
import http.client,ipaddress,json,os,pwd,re,resource,signal,socket,ssl,stat

KEY_PATH='/etc/filip-guard/secrets/groq-api-key'
HOST='api.groq.com'
MODELS=('openai/gpt-oss-120b','openai/gpt-oss-20b')


def read_private_key(path,expected_uid):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=expected_uid
                or info.st_mode & 0o077 or info.st_nlink!=1 or not 20<=info.st_size<=256):
            raise ValueError('Private installed credential required')
        value=os.read(fd,257).decode('ascii')
        if not re.fullmatch(r'gsk_[A-Za-z0-9_-]{20,240}',value):
            raise ValueError('Invalid installed credential')
        return value
    finally:os.close(fd)


def fetch_catalogue(key):
    # DNS resolution is checked before opening exactly one pinned public TLS
    # connection. Never follow redirects or use environment proxy settings.
    addresses={r[4][0] for r in socket.getaddrinfo(HOST,443,type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
        raise ValueError('Public fixed provider address required')
    raw=secure=None
    try:
        raw=socket.create_connection((sorted(addresses)[0],443),timeout=10)
        secure=ssl.create_default_context().wrap_socket(raw,server_hostname=HOST)
        secure.settimeout(15)
        request=('GET /openai/v1/models HTTP/1.1\r\nHost: '+HOST+
            '\r\nAuthorization: Bearer '+key+'\r\nAccept: application/json'+
            '\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n')
        secure.sendall(request.encode('ascii'))
        response=http.client.HTTPResponse(secure);response.begin()
        if response.status!=200:raise ValueError('Metadata request not accepted')
        if response.getheader('Content-Type','').split(';')[0].strip().lower()!='application/json':
            raise ValueError('Metadata response type rejected')
        body=response.read(65537)
        if len(body)>65536:raise ValueError('Metadata response too large')
        payload=json.loads(body.decode('utf-8'))
        if type(payload) is not dict or type(payload.get('data')) is not list:
            raise ValueError('Catalogue shape rejected')
        ids={entry.get('id') for entry in payload['data']
             if type(entry) is dict and type(entry.get('id')) is str}
        allowed={}
        for header,field in (
            ('x-ratelimit-limit-requests','requests_per_day_limit'),
            ('x-ratelimit-remaining-requests','requests_per_day_remaining'),
            ('x-ratelimit-limit-tokens','tokens_per_minute_limit'),
            ('x-ratelimit-remaining-tokens','tokens_per_minute_remaining')):
            values=[v for k,v in response.getheaders() if k.lower()==header]
            if len(values)==1 and re.fullmatch(r'\d{1,10}',values[0]):allowed[field]=int(values[0])
        return {'status':'groq-catalogue-read-only-observed','http_status':200,
            'catalogue_visible':{model:model in ids for model in MODELS},
            'rate_limit_metadata':allowed,'quota_scope':'metadata-endpoint-only-not-model-admission','inference_calls':0,
            'effective_permissions_verified':False,'free_plan_verified':False,
            'tokens_per_day_remaining_verified':False,'metadata_requests':1,'key_exported':False}
    finally:
        key=None
        if secure is not None:secure.close()
        elif raw is not None:raw.close()


def main():
    if os.geteuid()!=0:raise ValueError('Fixed private credential launcher required')
    signal.alarm(25);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    os.umask(0o077)
    for path in ('/etc/filip-guard','/etc/filip-guard/secrets'):
        info=os.lstat(path)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o022:
            raise ValueError('Unsafe credential parent')
    user=pwd.getpwnam('filipguard')
    if user.pw_uid<=0 or user.pw_gid<=0:raise ValueError('Non-root service identity required')
    key=read_private_key(KEY_PATH,user.pw_uid)
    try:
        os.setgroups([]);os.setgid(user.pw_gid);os.setuid(user.pw_uid)
        report=fetch_catalogue(key)
    finally:key=None
    print(json.dumps(report,sort_keys=True))

if __name__=='__main__':
    try:main()
    except Exception:
        print('{"status":"groq-catalogue-unverified","inference_calls":0,"key_exported":false}')
        raise SystemExit(1)
'''


def main():
    if os.environ.get('GITHUB_REF')!='refs/heads/filip-guard-development' or os.environ.get('GITHUB_REPOSITORY')!='Ciobanu87/filip-guard':
        raise ValueError('Development branch only')
    if sys.argv[1:]==['--comparison-catalogue']:
        if os.environ.get('FG_OCI_GROQ_METADATA_AUTHORIZED')!='1':
            raise ValueError('Separate Oracle credential metadata approval required')
        report=json.loads(run_pinned_command('sudo -n -- /usr/bin/python3 -I -B -c '+shlex.quote(REMOTE_CATALOGUE)))
        if report.get('status')!='groq-catalogue-read-only-observed':raise ValueError('Catalogue not verified')
        print(json.dumps(report,sort_keys=True));return
    if sys.argv[1:]:raise ValueError('Unreviewed metadata operation')
    report=json.loads(run_pinned_command('sudo -n -- /usr/bin/python3 -c '+shlex.quote(REMOTE)))
    if report.get('status')!='groq-presence-read-only-verified':raise ValueError('Presence not verified')
    report['github_standard_groq_secret_available']=any(bool(os.environ.get(k)) for k in ('FG_GROQ_API_KEY','GROQ_API_KEY'))
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception:
        print('{"status":"groq-presence-unverified","groq_api_calls":0}');raise SystemExit(1)


# Pure preparation helpers. No CLI mode or workflow invokes a comparison.
COMPARISON_MODULES=(
    ('advisor_provider','advisor_provider.py'),
    ('advisor_diagnostics','advisor_diagnostics.py'),
    ('advisor_credentials','advisor_credentials.py'),
    ('advisor_quota','advisor_quota.py'),
    ('wordpress_dns_deadline','wordpress_dns_deadline.py'),
    ('wordpress_secure_https','wordpress_secure_https.py'),
    ('code_investigator','code_investigator.py'),
    ('advisor_groq','advisor_groq.py'),
    ('fg_comparison_budget','tests/ai_model_evaluation/budget.py'),
)


def comparison_source_bundle(root):
    """Freeze only reviewed source for a future memory-only Oracle process.

    No key, environment, customer data, hidden evaluator or generated patch is
    read. Producing this bundle is not deployment or execution authorization.
    """
    from hashlib import sha256
    root=Path(root)
    entries=[]
    for name,path in COMPARISON_MODULES:
        source=(root/path).read_text()
        entries.append({'name':name,'source':source,'sha256':sha256(source.encode()).hexdigest()})
    bundle={'protocol':'filip-guard-comparison-runtime-v1','modules':entries}
    encoded=json.dumps(bundle,sort_keys=True,separators=(',',':')).encode()
    if len(encoded)>2*1024*1024:raise ValueError('Bounded trusted source bundle required')
    return bundle,sha256(encoded).hexdigest()


def load_comparison_bundle(bundle,*,expected_sha256,trusted_source_approved=False):
    """Load reviewed source in a dedicated interpreter; never execute candidates.

    expected_sha256 must come from the trusted owner-approved source commitment,
    not from a model or the same untrusted delivery. No network or file writes.
    Call only in a dedicated subprocess because it registers module names.
    """
    from hashlib import sha256
    import types
    if trusted_source_approved is not True:raise ValueError('Reviewed source approval required')
    encoded=json.dumps(bundle,sort_keys=True,separators=(',',':')).encode()
    if len(encoded)>2*1024*1024 or sha256(encoded).hexdigest()!=expected_sha256:
        raise ValueError('Trusted runtime commitment rejected')
    if (type(bundle) is not dict or set(bundle)!={'protocol','modules'}
            or bundle['protocol']!='filip-guard-comparison-runtime-v1' or type(bundle['modules']) is not list
            or [m.get('name') for m in bundle['modules']]!=[name for name,path in COMPARISON_MODULES]):
        raise ValueError('Fixed reviewed module registry required')
    # Validate EVERY source before loading any of it.
    for record in bundle['modules']:
        if (set(record)!={'name','source','sha256'} or type(record['source']) is not str
                or sha256(record['source'].encode()).hexdigest()!=record['sha256']):
            raise ValueError('Source commitment rejected')
        compile(record['source'],'<reviewed-runtime/'+record['name']+'>','exec')
    loaded={}
    for record in bundle['modules']:
        module=types.ModuleType(record['name']);module.__file__='<reviewed-runtime/'+record['name']+'.py>'
        sys.modules[record['name']]=module
        exec(compile(record['source'],module.__file__,'exec'),module.__dict__)
        loaded[record['name']]=module
    return loaded['fg_comparison_budget']
