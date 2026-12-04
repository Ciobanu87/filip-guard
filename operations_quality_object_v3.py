"""Pinned v3 launcher/operator; installed grant remains OFF. No import side effects."""
import inspect
import json
import os
from pathlib import Path
import shlex
from hashlib import sha256
import time
from advisor_provider import strict_json
from advisor_groq_object_profile import canonical
from code_investigator import InvestigationRequest,SourceFile,Evidence
from operations_quality_exam import v2_components
from operations_oracle_groq_presence import COMPARISON_MODULES,COMPARISON_JOURNAL,load_comparison_bundle,dispatch_comparison
from quality_object_diagnostic import prepare_diagnostic,CASE,MODEL,TURN,digest
from quality_object_v3_runtime import validate_proof

ROOT=Path(__file__).resolve().parent
REQUEST=ROOT/'deployment/quality-009-v3-request.json'
ADDONS=('advisor_groq_object_profile','quality_object_diagnostic','quality_object_v3_transport','quality_object_v3_runtime')


def source_files():
    return sorted(set(path for name,path in COMPARISON_MODULES)|{name+'.py' for name in ADDONS}|
        {'operations_quality_object_v3.py','.github/workflows/quality-009-v3.yml','.github/workflows/tests.yml',
         'test_quality_object_v3.py','test_groq_object_profile.py','test_object_diagnostic_binding.py'})


def components():
    parts=v2_components();raw=parts['config']['cases'][CASE]['envelope']['request']
    request=InvestigationRequest(CASE,tuple(SourceFile(s['path'],s['content']) for s in raw['sources']),
        tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in raw['observations']),raw['available_probes'])
    plan=prepare_diagnostic(request)
    addons=[{'name':name,'source':(ROOT/(name+'.py')).read_text()} for name in ADDONS]
    for a in addons:a['sha256']=sha256(a['source'].encode()).hexdigest()
    bundle_sha=digest({'base_sha256':parts['bundle_sha256'],'addons':addons})
    context={'request':raw,'contract':plan['contract'],'scope_sha256':plan['scope_sha256'],'code_bundle_sha256':bundle_sha}
    return {'base':parts['bundle'],'base_sha256':parts['bundle_sha256'],'addons':addons,'context':context,'plan':plan}


def prepare_dispatch(parts,action,proof):
    context=parts['context'];validate_proof(proof,context['contract'],context['scope_sha256'],context['code_bundle_sha256'],time.time(),action)
    pin={'base':parts['base_sha256'],'addons':digest(parts['addons']),'context':context}
    body=canonical({'base':parts['base'],'addons':parts['addons'],'action':action,'proof':proof}).encode()
    if len(body)>3*1024*1024:raise ValueError('Bounded native input required')
    source='import json,os,pwd,re,resource,signal,stat,sys,time,types\n'
    source+='COMPARISON_MODULES='+repr(COMPARISON_MODULES)+'\nPIN='+repr(pin)+'\nJOURNAL='+repr(COMPARISON_JOURNAL)+'\n'
    source+=inspect.getsource(load_comparison_bundle)+'\n'+inspect.getsource(validate_proof)+'\n'
    source+=r'''
def main():
    from hashlib import sha256
    signal.alarm(85);resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077)
    if os.geteuid()!=0:raise ValueError('Private fixed native launcher required')
    def strict_pairs(pairs):
        out={}
        for k,v in pairs:
            if k in out:raise ValueError('Duplicate input')
            out[k]=v
        return out
    raw=sys.stdin.buffer.read(3*1024*1024+1)
    if len(raw)>3*1024*1024:raise ValueError('Input bound')
    b=json.loads(raw,object_pairs_hook=strict_pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError()))
    if type(b) is not dict or set(b)!={'base','addons','action','proof'}:raise ValueError('Input contract')
    def cd(v):return sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if sha256(json.dumps(b['base'],sort_keys=True,separators=(',',':')).encode()).hexdigest()!=PIN['base'] or cd(b['addons'])!=PIN['addons']:
        raise ValueError('Source binding')
    c=PIN['context']
    validate_proof(b['proof'],c['contract'],c['scope_sha256'],c['code_bundle_sha256'],time.time(),b['action'])
    user=pwd.getpwnam('filipguard')
    if user.pw_uid<=0 or user.pw_gid<=0:raise ValueError('Nonroot identity')
    fd=None
    try:
        if b['action']=='execute':
            for path in ('/etc/filip-guard','/etc/filip-guard/secrets'):
                info=os.lstat(path)
                if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o022:raise ValueError('Credential parent')
            fd=os.open('/etc/filip-guard/secrets/groq-api-key',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=user.pw_uid or info.st_mode & 0o077 or info.st_nlink!=1 or not 20<=info.st_size<=256:
                raise ValueError('Credential descriptor')
        os.setgroups([]);os.setgid(user.pw_gid);os.setuid(user.pw_uid)
        runtime=load_comparison_bundle(b['base'],expected_sha256=PIN['base'],trusted_source_approved=True)
        for a in b['addons']:
            if set(a)!={'name','source','sha256'} or sha256(a['source'].encode()).hexdigest()!=a['sha256']:raise ValueError('Addon source')
            module=types.ModuleType(a['name']);module.__file__='<v3-runtime/'+a['name']+'.py>'
            sys.modules[a['name']]=module;exec(compile(a['source'],module.__file__,'exec'),module.__dict__)
        def key():
            if fd is None:raise ValueError('No credential authority')
            data=os.read(fd,257).decode('ascii')
            if not re.fullmatch(r'gsk_[A-Za-z0-9_-]{20,200}',data):raise ValueError('Installed credential rejected')
            return data
        result=sys.modules['quality_object_v3_runtime'].process(runtime,c,b['action'],b['proof'],journal=JOURNAL,
            key_provider=key,exchange=sys.modules['quality_object_v3_transport'].exchange)
        print(json.dumps(result,sort_keys=True,separators=(',',':')))
    finally:
        if fd is not None:os.close(fd)
try:main()
except Exception:
    print('{"status":"v3-native-held","confirmed_new_attempts":null,"automatic_retry":false,"next_case_authorized":false}')
    raise SystemExit(1)
'''
    compile(source,'<pinned-v3-launcher>','exec')
    return 'sudo -n -- /usr/bin/python3 -I -B -c '+shlex.quote(source),body


def validate_review_artifact(context,proof,review):
    if (type(review) is not dict or review.get('schema')!='quality-009-dot-v3-route-review-v1'
            or review.get('reviewed_scope_sha256')!=context['scope_sha256']
            or review.get('reviewed_code_bundle_sha256')!=context['code_bundle_sha256']
            or review.get('reviewed_ci_source_commit')!=proof.get('ci_source_commit')
            or review.get('approved_for_single_diagnostic') is not True
            or review.get('inference_authorized') is not False
            or type(review.get('exam_attempts_consumed')) is not int or review['exam_attempts_consumed']!=3
            or type(review.get('maximum_exam_attempts')) is not int or review['maximum_exam_attempts']!=4
            or type(review.get('blocking_findings')) is not list or review['blocking_findings']!=[]):
        raise ValueError('Exact independent final Dot route review required')


def validate_returned_receipt(context,report,baseline):
    import re
    from quality_object_v3_runtime import packet_for
    from code_investigator import validate_response
    if (type(report) is not dict or set(report)!={'status','receipt','receipt_sha256','confirmed_new_attempts','exam_attempts_consumed','next_case_authorized','writes_authorized'}
            or report['status']!='v3-receipt-retained' or type(report['confirmed_new_attempts']) is not int
            or report['confirmed_new_attempts']!=1 or type(report['exam_attempts_consumed']) is not int or report['exam_attempts_consumed']!=4
            or report['next_case_authorized'] is not False or report['writes_authorized'] is not False):
        raise ValueError('Exact retained diagnostic outcome required')
    receipt=report['receipt']
    if (type(receipt) is not dict or set(receipt)!={'status','model','case_id','turn','origin','candidate','usage','response_sha256','writes_authorized'}
            or receipt['status']!='received-awaiting-client-ack' or (receipt['model'],receipt['case_id'],receipt['turn'])!=(MODEL,CASE,TURN)
            or type(receipt['turn']) is not int or receipt['writes_authorized'] is not False):raise ValueError('Exact authority slot required')
    origin=receipt['origin'];c=context['contract']
    pins={k:c[k] for k in ('profile','profile_sha256','body_sha256','request_sha256','model','case_id','turn')}
    pins.update(scope_sha256=context['scope_sha256'],authority_before_sha256=baseline)
    if (type(origin) is not dict or set(origin)!=set(pins)|{'raw_response_sha256','exchange_nonce'}
            or any(origin.get(k)!=v for k,v in pins.items()) or type(origin.get('turn')) is not int):raise ValueError('Exact origin binding required')
    for field in ('raw_response_sha256','exchange_nonce'):
        if type(origin[field]) is not str or not re.fullmatch('[a-f0-9]{64}',origin[field]):raise ValueError('Authority exchange binding required')
    usage=receipt['usage']
    if (type(usage) is not dict or set(usage)!={'prompt_tokens','completion_tokens','total_tokens'}
            or any(type(v) is not int for v in usage.values()) or not 0<usage['prompt_tokens']<=3000
            or not 0<usage['completion_tokens']<=4096 or usage['total_tokens']!=usage['prompt_tokens']+usage['completion_tokens']):raise ValueError('Bounded coherent usage required')
    request,packet=packet_for(context)
    validate_response(request,receipt['candidate'],request_sha256=packet.request_sha256)
    if (report['receipt_sha256']!=sha256(canonical(receipt).encode()).hexdigest()
            or receipt['response_sha256']!=digest({k:receipt[k] for k in ('origin','candidate','usage')})):
        raise ValueError('Exact authority receipt digest required')
    return receipt


def run(request_path=REQUEST,*,output=None,dispatch=dispatch_comparison,clock=time.time):
    if (os.environ.get('FG_QUALITY_EXAM_AUTHORIZED')!='1' or os.environ.get('FG_OCI_COMPARISON_AUTHORIZED')!='1'
            or os.environ.get('GITHUB_REPOSITORY')!='Ciobanu87/filip-guard'
            or os.environ.get('GITHUB_REF')!='refs/heads/filip-guard-development'):raise ValueError('Explicit development-only operator required')
    proof=strict_json(Path(request_path).read_text());parts=components();c=parts['context']
    validate_proof(proof,c['contract'],c['scope_sha256'],c['code_bundle_sha256'],clock(),'status')
    review=Path(proof['dot_review_path']).read_bytes()
    if sha256(review).hexdigest()!=proof['dot_review_sha256']:raise ValueError('Dot review bytes differ')
    validate_review_artifact(c,proof,strict_json(review.decode('utf-8')))
    output=Path(output or ROOT/'reports/quality-009-v3-single-diagnostic-result.json')
    if output.exists():raise ValueError('Operator already recorded; never replay inference')
    result={'status':'v3-preparation','confirmed_new_attempts':0,'previous_exam_attempts':3,'maximum_exam_attempts':4,
        'automatic_retry':False,'automatic_fallback':False,'next_case_authorized':False,'writes_authorized':False}
    def save():
        output.parent.mkdir(parents=True,exist_ok=True);tmp=output.with_suffix('.tmp')
        tmp.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n');tmp.replace(output)
    def operation(action):
        command,data=prepare_dispatch(parts,action,proof);return dispatch(command,data)
    save()
    try:
        state=operation('status')
        if state.get('authority_calls')!=14 or state.get('exam_attempts_consumed')!=3:raise ValueError('Exact stopped authority required')
        proof['authority_before_sha256']=state['authority_before_sha256']
        result['authority_before_sha256']=state['authority_before_sha256']
        proof['permission_admission_policy']='original-accepted-case1-receipt'
        proof['first_case_permission_receipt_sha256']=state['first_case_permission_receipt_sha256']
        result.update(status='v3-dispatch-started',confirmed_new_attempts=None);save()
        report=operation('execute')
        result.update(confirmed_new_attempts=report.get('confirmed_new_attempts'),authority_result=report);save()
        receipt=validate_returned_receipt(c,report,proof['authority_before_sha256'])
        proof['response_sha256']=receipt['response_sha256']
        ack=operation('ack')
        if ack.get('status')!='v3-response-acknowledged':raise ValueError('ACK uncertain; STOP')
        result.update(status=('v3-awaiting-independent-Dot-verdict' if receipt['candidate']['status']=='proposed_patch' else 'v3-stopped-non-candidate'),
            candidate_status=receipt['candidate']['status'],acknowledged=True,exam_attempts_consumed=4);save()
        return result
    except Exception:
        result.update(status='v3-stopped-no-retry');save()
        raise ValueError('V3 diagnostic stopped; no retry or fallback') from None


if __name__=='__main__':
    try:run()
    except Exception:
        print('{"status":"v3-operator-held","automatic_retry":false,"inference_authorized":false}');raise SystemExit(1)
