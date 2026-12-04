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


def rate_headers(response):
    allowed={}
    for header,field in (
        ('x-ratelimit-limit-requests','requests_per_day_limit'),
        ('x-ratelimit-remaining-requests','requests_per_day_remaining'),
        ('x-ratelimit-limit-tokens','tokens_per_minute_limit'),
        ('x-ratelimit-remaining-tokens','tokens_per_minute_remaining')):
        values=[v for k,v in response.getheaders() if k.lower()==header]
        if len(values)==1 and re.fullmatch(r'\d{1,10}',values[0]):allowed[field]=int(values[0])
    return allowed


def fetch_catalogue(key,*,capture_status=False):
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
        if response.status!=200:
            if not capture_status:raise ValueError('Metadata request not accepted')
            # Never emit error bodies/messages, which can reflect credentials.
            return {'status':'groq-catalogue-http-observed','http_status':response.status,
                'catalogue_visible':{model:None for model in MODELS},
                'rate_limit_metadata':rate_headers(response),
                'quota_scope':'metadata-endpoint-only-not-model-admission','inference_calls':0,
                'effective_permissions_verified':False,'free_plan_verified':False,
                'tokens_per_day_remaining_verified':False,'metadata_requests':1,'key_exported':False}
        if response.getheader('Content-Type','').split(';')[0].strip().lower()!='application/json':
            raise ValueError('Metadata response type rejected')
        body=response.read(65537)
        if len(body)>65536:raise ValueError('Metadata response too large')
        payload=json.loads(body.decode('utf-8'))
        if type(payload) is not dict or type(payload.get('data')) is not list:
            raise ValueError('Catalogue shape rejected')
        ids={entry.get('id') for entry in payload['data']
             if type(entry) is dict and type(entry.get('id')) is str}
        allowed=rate_headers(response)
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
    if sys.argv[1:] in (['--comparison-catalogue'],['--comparison-catalogue-http']):
        if os.environ.get('FG_OCI_GROQ_METADATA_AUTHORIZED')!='1':
            raise ValueError('Separate Oracle credential metadata approval required')
        capture=sys.argv[1:]==['--comparison-catalogue-http']
        source=REMOTE_CATALOGUE.replace('report=fetch_catalogue(key)','report=fetch_catalogue(key,capture_status=True)') if capture else REMOTE_CATALOGUE
        report=json.loads(run_pinned_command('sudo -n -- /usr/bin/python3 -I -B -c '+shlex.quote(source)))
        permitted=('groq-catalogue-read-only-observed','groq-catalogue-http-observed') if capture else ('groq-catalogue-read-only-observed',)
        if report.get('status') not in permitted:raise ValueError('Catalogue not verified')
        print(json.dumps(report,sort_keys=True));return
    if sys.argv[1:]:raise ValueError('Unreviewed metadata operation')
    report=json.loads(run_pinned_command('sudo -n -- /usr/bin/python3 -c '+shlex.quote(REMOTE)))
    if report.get('status')!='groq-presence-read-only-verified':raise ValueError('Presence not verified')
    report['github_standard_groq_secret_available']=any(bool(os.environ.get(k)) for k in ('FG_GROQ_API_KEY','GROQ_API_KEY'))
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception:
        if sys.argv[1:]==['--comparison-catalogue-http']:
            print('{"status":"groq-catalogue-held","metadata_requests":null,"inference_calls":0,"key_exported":false,"automatic_retry_allowed":false}')
        else:print('{"status":"groq-presence-unverified","groq_api_calls":0}')
        raise SystemExit(1)


# Pure preparation helpers. No CLI mode or workflow invokes a comparison.
COMPARISON_MODULES=(
    ('advisor_provider','advisor_provider.py'),
    ('advisor_diagnostics','advisor_diagnostics.py'),
    ('advisor_credentials','advisor_credentials.py'),
    ('advisor_quota','advisor_quota.py'),
    ('wordpress_dns_deadline','wordpress_dns_deadline.py'),
    ('wordpress_https_deadline','wordpress_https_deadline.py'),
    ('wordpress_secure_https','wordpress_secure_https.py'),
    ('code_investigator','code_investigator.py'),
    ('advisor_groq','advisor_groq.py'),
    ('quality_exam_admission','quality_exam_admission.py'),
    ('fg_comparison_budget','tests/ai_model_evaluation/budget.py'),
    ('fg_controlled_batches','comparison_controlled_batches.py'),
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


COMPARISON_JOURNAL='/srv/filip-guard/state/ai-comparison-20261129.sqlite'


def persisted_json_rejection(ledger,error,model,case,turn,request_digest):
    """Classify only a committed, exact-slot HTTP rejection, never exception text."""
    if getattr(error,'diagnostic_persisted',False) is not True:return False
    try:
        with ledger._connection() as db:
            row=db.execute('SELECT digest,state FROM calls WHERE model=? AND case_id=? AND turn=?',
                (model,case,turn)).fetchone()
        if row is None or tuple(row)!=(request_digest,'failed'):return False
        diagnostic=ledger.failure_diagnostic(model,case,turn)
        return (type(diagnostic) is dict and diagnostic.get('stage')=='http'
            and diagnostic.get('code')=='http_error' and diagnostic.get('http_status')==400
            and diagnostic.get('provider_code')=='json_validate_failed')
    except Exception:return False  # Missing/corrupt storage stays uncertain.


def process_comparison_request(runtime,data,*,expected_manifest_sha256,expected_envelopes_sha256,
        expected_renderer_sha256,journal_path,key_provider,exchange,authorize,clock,expected_reservation_policy_sha256=None):
    """Trusted one-operation authority handler; testable with network denied.

    No shell/model commands or arbitrary paths. Initialization is exclusive;
    resume never creates or migrates missing history. Recovery/ACK do not infer.
    """
    import copy
    from hashlib import sha256
    from advisor_provider import strict_json
    if type(data) is not dict or data.get('protocol')!='filip-guard-comparison-dispatch-v1':
        raise ValueError('Comparison dispatch contract rejected')
    common={'protocol','action','expected_reserved_calls','manifest','initial_envelopes'}
    action=data.get('action')
    extras={'initialize':set(),'status':set(),'offline-preflight':set(),'authorize-requalification':set(),
        'exam-enroll':{'exam_config'},'exam-status':set(),
        'exam-v2-enroll':{'exam_config'},'exam-v2-status':set(),
        'exam-v2-verdict':{'case_id','turn','candidate_sha256','receipt_sha256','oracle_sha256','evaluator_sha256','accepted'},
        'exam-verdict':{'case_id','candidate_sha256','oracle_sha256','evaluator_sha256','accepted'},
        'controlled-authorize':set(),'controlled-snapshot':set(),
        'controlled-resume-unsubmitted':{'case_id','model','turn','nonce','packet_sha256','evidence_sha256','peer_evidence_sha256'},'controlled-claim':{'nonce'},
        'controlled-finish-model':{'case_id','nonce','model','result'},'controlled-halt':{'nonce'},
        'authorize-final-qualification':set(),'execute':{'packet','model','case_id','turn','token_receipt'},
        'recover':{'model','case_id','turn'},'diagnostic':{'model','case_id','turn'},'ack':{'model','case_id','turn','response_sha256'}}
    from quality_exam_admission import is_case
    if action=='execute' and is_case(data.get('case_id')):extras['execute']=extras['execute']|{'exam_config'}
    if (action not in extras or set(data)!=common|extras[action]
            or type(data['expected_reserved_calls']) is not int or not 0<=data['expected_reserved_calls']<=182):
        raise ValueError('Exact authority operation and history anchor required')
    def digest(value):return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if digest(data['manifest'])!=expected_manifest_sha256 or digest(data['initial_envelopes'])!=expected_envelopes_sha256:
        raise ValueError('Frozen manifest or original context rejected')
    if action=='offline-preflight':
        result=runtime.offline_runtime_preflight(data['manifest'],data['initial_envelopes'])
        return {**result,'inference_calls_this_operation':0,'key_exported':False}
    if action=='execute' and (data.get('case_id') in runtime.QUALIFICATION_CASES
            or (type(authorize(data.get('model'))) is dict and authorize(data.get('model')).get('exact_environment_preflight_required') is True)):
        # The fresh credential-bearing interpreter repeats its own keyless,
        # socket-denied preflight before real history access/reservation/key read.
        runtime.offline_runtime_preflight(data['manifest'],data['initial_envelopes'])
    if action=='initialize' and data['expected_reserved_calls']!=0:raise ValueError('Exclusive fresh history required')
    ledger=runtime.ComparisonLedger(journal_path,manifest_sha256=expected_manifest_sha256,initialize=action=='initialize')
    if ledger.summary()['reserved_calls']!=data['expected_reserved_calls']:
        raise ValueError('Authority history differs from controller anchor; stop')
    if action in ('exam-v2-enroll','exam-v2-status','exam-v2-verdict'):
        from quality_exam_admission import V2_SCOPE, V2_CONFIG_SHA256, enroll_v2, read_v2_scope, record_v2_verdict, permission_evidence
        proof=authorize(None)
        if (type(proof) is not dict or proof.get('approval_scope')!=V2_SCOPE
                or proof.get('scope_sha256')!=V2_CONFIG_SHA256
                or proof.get('four_total_attempts_approved') is not True
                or proof.get('owner_inference_approved') is not True
                or type(proof.get('expires_at')) not in (int,float)
                or not clock()<=proof['expires_at']<=clock()+300):
            raise ValueError('Purpose-bound v2 owner approval required')
        if action=='exam-v2-enroll':return enroll_v2(ledger,data['exam_config'],owner_approved=True)
        with ledger._connection() as db:config,baseline=read_v2_scope(db)
        if action=='exam-v2-verdict':
            if proof.get('trusted_evaluator_channel') is not True:
                raise ValueError('Authenticated independent v2 evaluator required')
            record_v2_verdict(ledger,**{k:data[k] for k in extras[action]},trusted_evaluator_channel=True)
        return {'scope_sha256':config['sha256'],'baseline_sha256':baseline,
            'first_case_permission_evidence':permission_evidence(ledger),'ledger':ledger.summary(),
            'inference_authorized':False,'new_calls':0}
    if action in ('exam-enroll','exam-status','exam-verdict'):
        from quality_exam_admission import enroll, read_scope, record_verdict, SCOPE
        if action=='exam-enroll':return enroll(ledger,data['exam_config'])
        with ledger._connection() as db:config,anchor=read_scope(db)
        if action=='exam-verdict':
            proof=authorize(None)
            if (type(proof) is not dict or proof.get('approval_scope')!=SCOPE
                    or proof.get('scope_sha256')!=config['sha256']
                    or proof.get('trusted_evaluator_channel') is not True):
                raise ValueError('Reviewed independent evaluator channel required')
            fields={k:data[k] for k in extras[action] if k!='case_id'}
            record_verdict(ledger,case=data['case_id'],**fields,trusted_evaluator_channel=True)
        permission = None
        if action == 'exam-status':
            from quality_exam_admission import permission_evidence
            try: permission = permission_evidence(ledger)
            except ValueError: pass  # Unknown/failed is never converted to permission.
        return {'scope_sha256':config['sha256'],'historical_calls_sha256':anchor,
                'first_case_permission_evidence':permission,
                'ledger':ledger.summary(),'inference_authorized':False,'new_calls':0}
    if action.startswith('controlled-'):
        import fg_controlled_batches as controlled
        proof=authorize(None)
        gates=('controlled_batches_approved','unknown_daily_balance_approved','free_plan_confirmed','synthetic_only','oracle_inference_approved')
        if (type(proof) is not dict or proof.get('approval_scope')!=controlled.SCOPE
                or proof.get('controlled_policy_sha256')!=controlled.POLICY_SHA256
                or any(proof.get(k) is not True for k in gates)
                or type(proof.get('expires_at')) not in (int,float)
                or not clock()<=proof['expires_at']<=clock()+300):raise ValueError('Explicit controlled batch authorization required')
        if action=='controlled-authorize':
            if proof.get('owner_schema_v2_approved') is True and proof.get('comparison_protocol')=='schema-v2':
                controlled.authorize_v2(ledger,owner_approved=True)
            else:controlled.authorize(ledger,owner_approved=True)
        if action in ('controlled-authorize','controlled-snapshot'):
            return {'status':'controlled-authority-snapshot','snapshot':controlled.snapshot(ledger),
                'inference_calls_this_operation':0,'key_exported':False}
        if action=='controlled-resume-unsubmitted':
            if (proof.get('owner_controller_recovery_approved') is not True
                    or proof.get('intent_resolution_sha256')!=data['evidence_sha256']):
                raise ValueError('Explicit current recovery evidence required')
            return {**controlled.resume_unsubmitted(ledger,data['case_id'],data['model'],data['turn'],data['nonce'],
                data['packet_sha256'],data['evidence_sha256'],data['peer_evidence_sha256'],owner_approved=True),
                'key_exported':False,'inference_calls_this_operation':0}
        if action=='controlled-claim':return {**controlled.claim(ledger,data['nonce'],now=clock()),'key_exported':False}
        if action=='controlled-finish-model':
            controlled.finish_model(ledger,data['case_id'],data['nonce'],data['model'],data['result'])
            return {'status':'controlled-model-recorded','ledger':ledger.summary(),'key_exported':False}
        if action=='controlled-halt':
            controlled.halt(ledger,data['nonce'])
            return {'status':'controlled-incident-held','key_exported':False}
    if action in ('authorize-requalification','authorize-final-qualification'):
        proof=authorize(runtime.MODELS[0])
        scope=runtime.FINAL_APPROVAL_SCOPE if action=='authorize-final-qualification' else runtime.RECOVERY_APPROVAL_SCOPE
        if (type(proof) is not dict or proof.get('approval_scope')!=scope
                or proof.get('qualification_only_approved') is not True
                or proof.get('manifest_sha256')!=expected_manifest_sha256
                or type(proof.get('expires_at')) not in (int,float)
                or not clock()<=proof['expires_at']<=clock()+300):
            raise ValueError('Explicit fresh recovery authorization required')
        if action=='authorize-final-qualification':ledger.authorize_final_qualification(owner_approved=True)
        else:ledger.authorize_requalification(owner_approved=True)
        return {'status':('final-qualification-policy-bound' if action=='authorize-final-qualification' else 'requalification-policy-bound'),
            'snapshot':ledger.recovery_snapshot(),
            'ledger':ledger.summary(),'inference_calls_this_operation':0,'key_exported':False}
    if action in ('initialize','status'):
        return {'status':'comparison-authority-'+('initialized' if action=='initialize' else 'observed'),
            'ledger':ledger.summary(),'inference_calls_this_operation':0,'key_exported':False}
    model,case,turn=data['model'],data['case_id'],data['turn']
    if model not in runtime.MODELS or not ledger._slot(case,turn):raise ValueError('Approved comparison slot required')
    if action=='diagnostic':
        return {'status':'comparison-private-failure-diagnostic',
            'diagnostic':ledger.failure_diagnostic(model,case,turn),
            'inference_calls_this_operation':0,'key_exported':False}
    if action in ('recover','ack'):
        report=ledger.recover_response(model,case,turn)
        if action=='ack':
            if data['response_sha256']!=report['response_sha256']:raise ValueError('Bound retained response ACK required')
            ledger.acknowledge(model,case,turn,data['response_sha256'])
            return {'status':'comparison-response-acknowledged','ledger':ledger.summary(),
                'inference_calls_this_operation':0,'key_exported':False}
        return report
    import base64
    packet=copy.deepcopy(data['packet'])
    if type(packet) is not dict or type(packet.get('body')) is not str or len(packet['body'])>44000:
        raise ValueError('Bound base64 packet required')
    packet['body']=base64.b64decode(packet['body'],validate=True)
    payload=strict_json(packet['body'].decode('utf-8'))
    if type(data['token_receipt']) is dict and data['token_receipt'].get('accounting_kind')==runtime.RESERVATION_ACCOUNTING:
        if expected_reservation_policy_sha256!=runtime.RESERVATION_POLICY_SHA256:
            raise ValueError('Owner-reviewed reservation policy commitment required')
        counter=runtime.ConservativeInputReservation(owner_approved=True,receipt=data['token_receipt'],trusted_channel=True)
    else:
        counter=runtime.AttestedInputTokenCounter(data['token_receipt'],
            expected_tokenizer_sha256=runtime.O200K_RANKS_SHA256,
            expected_renderer_sha256=expected_renderer_sha256,trusted_channel=True)
    counter(payload)  # Bind the exact message/schema packet before key access.
    broker=runtime.ComparisonBroker(ledger,manifest=data['manifest'],initial_envelopes=data['initial_envelopes'],
        counter=counter,key_provider=key_provider,exchange=exchange,authorize=authorize,clock=clock)
    if is_case(case):broker.attach_exam(data['exam_config'])
    try:report=broker.execute(packet,model=model,case=case,turn=turn)
    except Exception as error:
        if persisted_json_rejection(ledger,error,model,case,turn,packet['request_sha256']):
            raise ValueError('Durable reserved JSON rejection; no retry') from None
        raise
    ledger.retain_response(report)  # Commit before stdout/SSH can lose the reply.
    return report


def prepare_comparison_dispatch(bundle,data,*,expected_bundle_sha256,expected_manifest_sha256,
        expected_envelopes_sha256,admission,expected_renderer_sha256=None,expected_reservation_policy_sha256=None):
    """Prepare memory-only launcher/stdin; never contact Oracle or read a key.

    Hashes/admission are operator inputs, never model-controlled. No caller can
    select another credential/journal path or supply a transport implementation.
    Select exactly one externally pinned policy: verified full renderer OR the
    owner-approved reservation/reconciliation policy. A reservation does not
    claim renderer provenance. Account/quota/owner gates remain mandatory.
    """
    import inspect,re
    from hashlib import sha256
    for value in (expected_bundle_sha256,expected_manifest_sha256,expected_envelopes_sha256):
        if type(value) is not str or not re.fullmatch('[a-f0-9]{64}',value):raise ValueError('Pinned source/profile commitments required')
    active_profiles=[x for x in (expected_renderer_sha256,expected_reservation_policy_sha256) if x is not None]
    if len(active_profiles)!=1 or not re.fullmatch('[a-f0-9]{64}',active_profiles[0]):
        raise ValueError('One exact-renderer or approved reservation-policy commitment required')
    encoded=json.dumps(bundle,sort_keys=True,separators=(',',':')).encode()
    if sha256(encoded).hexdigest()!=expected_bundle_sha256:raise ValueError('Runtime source commitment rejected')
    profile={'bundle':expected_bundle_sha256,'manifest':expected_manifest_sha256,
        'envelopes':expected_envelopes_sha256,'renderer':expected_renderer_sha256,
        'reservation_policy':expected_reservation_policy_sha256}
    payload=json.dumps({'bundle':bundle,'request':data,'admission':admission},sort_keys=True,
        separators=(',',':'),allow_nan=False).encode()
    if len(payload)>3*1024*1024:raise ValueError('Bounded authority input required')
    # Source is trusted and pinned before its non-root in-memory load. The root
    # launcher opens only a validated descriptor, never reads the secret. Actual
    # read occurs via key_provider AFTER broker admission and committed reserve.
    source='import json,os,pwd,re,resource,signal,stat,sys,time\n'
    source+='COMPARISON_MODULES='+repr(COMPARISON_MODULES)+'\n'
    source+='COMPARISON_JOURNAL='+repr(COMPARISON_JOURNAL)+'\nPROFILE='+repr(profile)+'\n'
    source+=inspect.getsource(load_comparison_bundle)+'\n'+inspect.getsource(persisted_json_rejection)+'\n'+inspect.getsource(process_comparison_request)+'\n'
    source+=r'''
def main():
    from hashlib import sha256
    signal.alarm(85);resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077)
    if os.geteuid()!=0:raise ValueError('Private fixed launcher required')
    raw=sys.stdin.buffer.read(3*1024*1024+1)
    if len(raw)>3*1024*1024:raise ValueError('Input too large')
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError('Duplicate input rejected')
            result[k]=v
        return result
    body=json.loads(raw,object_pairs_hook=unique)
    if type(body) is not dict or set(body)!={'bundle','request','admission'}:raise ValueError('Input contract rejected')
    actual=sha256(json.dumps(body['bundle'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if actual!=PROFILE['bundle']:raise ValueError('Source rejected')
    user=pwd.getpwnam('filipguard')
    if user.pw_uid<=0 or user.pw_gid<=0:raise ValueError('Non-root identity required')
    fd=None
    try:
        if body['request'].get('action')=='execute':
            proof=body['admission']
            gates=('free_plan_confirmed','model_permissions_confirmed','remaining_quotas_confirmed',
                'oracle_inference_approved','synthetic_only','tokenizer_verified','oracle_context_verified')
            qualification=(type(proof) is dict and proof.get('qualification_only_approved') is True
                and proof.get('approval_scope')=='gpt-oss-two-qualification-calls-within-182'
                and body['request'].get('case_id')=='calibration' and body['request'].get('turn')==1
                and body['request'].get('model') in ('openai/gpt-oss-120b','openai/gpt-oss-20b')
                and proof.get('model_permissions_confirmed') is False
                and proof.get('remaining_quotas_confirmed') is False
                and all(proof.get(g) is True for g in ('free_plan_confirmed','oracle_inference_approved',
                    'synthetic_only','tokenizer_verified','oracle_context_verified')))
            requalification=(type(proof) is dict and proof.get('qualification_only_approved') is True
                and proof.get('approval_scope')=='gpt-oss-one-120b-requalification-within-182'
                and body['request'].get('case_id')=='calibration-requalification'
                and body['request'].get('turn')==1 and body['request'].get('model')=='openai/gpt-oss-120b'
                and proof.get('model_permissions_confirmed') is False
                and proof.get('remaining_quotas_confirmed') is False
                and all(proof.get(g) is True for g in ('free_plan_confirmed','oracle_inference_approved',
                    'synthetic_only','tokenizer_verified','oracle_context_verified')))
            final_qualification=(type(proof) is dict and proof.get('qualification_only_approved') is True
                and proof.get('approval_scope')=='gpt-oss-final-single-120b-qualification-within-182'
                and body['request'].get('case_id')=='calibration-final-qualification'
                and body['request'].get('turn')==1 and body['request'].get('model')=='openai/gpt-oss-120b'
                and proof.get('exact_environment_preflight_required') is True
                and proof.get('model_permissions_confirmed') is False
                and proof.get('remaining_quotas_confirmed') is False
                and all(proof.get(g) is True for g in ('free_plan_confirmed','oracle_inference_approved',
                    'synthetic_only','tokenizer_verified','oracle_context_verified')))
            controlled=(type(proof) is dict and proof.get('approval_scope')=='gpt-oss-controlled-batches-182-unknown-daily-balance'
                and proof.get('controlled_batches_approved') is True and proof.get('unknown_daily_balance_approved') is True
                and proof.get('remaining_quotas_confirmed') is False
                and body['request'].get('case_id') not in ('calibration','calibration-requalification','calibration-final-qualification')
                and all(proof.get(g) is True for g in ('free_plan_confirmed','oracle_inference_approved','synthetic_only',
                    'tokenizer_verified','oracle_context_verified')))
            normal=(type(proof) is dict and all(proof.get(g) is True for g in gates)
                and proof.get('approval_scope')=='gpt-oss-comparison-182-synthetic-only')
            exam_quota=(type(proof) is dict and (proof.get('remaining_quotas_confirmed') is True or (
                proof.get('remaining_quotas_confirmed') is False
                and proof.get('quota_admission_policy')=='owner-approved-unknown-balance-v1'
                and proof.get('unknown_balance_owner_approved') is True)))
            exam_permission=(type(proof) is dict and (
                (proof.get('permission_admission_policy','verified')=='verified' and proof.get('model_permissions_confirmed') is True)
                or (proof.get('permission_admission_policy')=='first-case-authority-receipt-v1'
                    and proof.get('first_case_permission_discovery_approved') is True
                    and proof.get('evaluator_channel_verified') is True
                    and proof.get('model_permissions_confirmed') is False)))
            exam=(type(proof) is dict and exam_quota and exam_permission and proof.get('approval_scope')=='quality-009-three-independent-cases-v1'
                and proof.get('source_bundle_sha256')==PROFILE['bundle']
                and proof.get('scope_sha256')=='0b249baeabc5227ea8a8765a310b1520007ddcdebe405c573e9d0610587dd4d0'
                and body['request'].get('case_id') in ('q009-editorial-queue-v1','q009-exhibit-cues-v1','q009-thumbnail-crop-v1')
                and body['request'].get('model')=='openai/gpt-oss-120b' and body['request'].get('turn')==1
                and all(proof.get(g) is True for g in tuple(g for g in gates if g not in ('remaining_quotas_confirmed','model_permissions_confirmed'))+('owner_inference_approved','custody_independently_reviewed','no_billing_enabled')))
            exam_v2=(type(proof) is dict and exam_quota
                and proof.get('approval_scope')=='quality-009-two-case-v2-supplement-four-total'
                and proof.get('scope_sha256')=='dbc0e37b32c73f528359bfa9eb95e045e4b4ce28a33b938bd414a93dbebf1ae9'
                and proof.get('source_bundle_sha256')==PROFILE['bundle']
                and body['request'].get('model')=='openai/gpt-oss-120b'
                and type(body['request'].get('turn')) is int
                and (body['request'].get('case_id'),body['request']['turn']) in
                    (('q009-exhibit-cues-v1',2),('q009-thumbnail-crop-v1',1))
                and type(proof.get('maximum_exam_calls')) is int and proof['maximum_exam_calls']==4
                and type(proof.get('automatic_retries')) is int and proof['automatic_retries']==0
                and proof.get('automatic_fallback') is False
                and all(proof.get(g) is True for g in
                    ('owner_inference_approved','four_total_attempts_approved',
                     'single_case2_v2_attempt_approved','resume_after_stop_approved',
                     'custody_independently_reviewed','v2_custody_confirmed','free_plan_confirmed',
                     'no_billing_enabled','oracle_inference_approved','synthetic_only','tokenizer_verified',
                     'oracle_context_verified','reservation_accounting_approved','evaluator_channel_verified')))
            if (not (qualification or requalification or final_qualification or controlled or normal or exam or exam_v2) or proof.get('manifest_sha256')!=PROFILE['manifest']):
                raise ValueError('Live admission held before credential descriptor')
            for path in ('/etc/filip-guard','/etc/filip-guard/secrets'):
                info=os.lstat(path)
                if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o022:
                    raise ValueError('Unsafe credential parent')
            fd=os.open('/etc/filip-guard/secrets/groq-api-key',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            info=os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=user.pw_uid or info.st_mode & 0o077
                    or info.st_nlink!=1 or not 20<=info.st_size<=256):raise ValueError('Unsafe credential descriptor')
        os.setgroups([]);os.setgid(user.pw_gid);os.setuid(user.pw_uid)
        runtime=load_comparison_bundle(body['bundle'],expected_sha256=PROFILE['bundle'],trusted_source_approved=True)
        def key_provider():
            if fd is None:raise ValueError('No credential authority')
            key=os.read(fd,257).decode('ascii')
            if not re.fullmatch(r'gsk_[A-Za-z0-9_-]{20,200}',key):raise ValueError('Invalid installed key')
            return key
        import advisor_groq
        result=process_comparison_request(runtime,body['request'],expected_manifest_sha256=PROFILE['manifest'],
            expected_envelopes_sha256=PROFILE['envelopes'],expected_renderer_sha256=PROFILE['renderer'],
            journal_path=COMPARISON_JOURNAL,key_provider=key_provider,exchange=advisor_groq.comparison_exchange,
            authorize=lambda model:body['admission'],clock=time.time,
            expected_reservation_policy_sha256=PROFILE['reservation_policy'])
        print(json.dumps(result,sort_keys=True,separators=(',',':')))
    finally:
        if fd is not None:os.close(fd)
try:main()
except Exception as error:
    # Fixed admission messages or a verified committed failure; never serialize exceptions.
    failures={'Global pacing or clock regression hold':'authority_pacing_hold',
        'Authority history differs from controller anchor; stop':'authority_history_mismatch',
        'Uncertain or failed attempt requires reconciliation':'authority_history_held',
        'Fixed safe comparison profile required':'authority_packet_rejected'}
    durable_json=str(error)=='Durable reserved JSON rejection; no retry'
    code='authority_json_rejection' if durable_json else failures.get(str(error),'authority_unknown_hold')
    print(json.dumps({'status':'comparison-held','automatic_retry_allowed':False,'key_exported':False,
        'failure_code':code,'dispatch_state':'reserved_failed' if durable_json else ('unknown' if code=='authority_unknown_hold' else 'not_reserved')}))
    raise SystemExit(1)
'''
    compile(source,'<reviewed-comparison-launcher>','exec')
    return 'sudo -n -- /usr/bin/python3 -I -B -c '+shlex.quote(source),payload


def dispatch_comparison(command,payload,*,env=None,runner=None):
    """No retry; the new SSH scope requires explicit owner/account gates."""
    result=run_pinned_command(command,env=env,runner=runner,operation='comparison-lab',input_data=payload,timeout=100)
    from advisor_provider import strict_json
    report=strict_json(result)
    if type(report) is not dict or report.get('key_exported') is True:raise ValueError('Safe authority response required')
    return report
