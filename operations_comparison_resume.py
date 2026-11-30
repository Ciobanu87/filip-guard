"""Phone-friendly, persistent keyless controller for two approved qualifications.

Run in Cloud Shell, never on the credential-bearing Oracle VM. The source-only
payload and this file must be externally hash-pinned by the launch command.
No corpus exposure, hidden tests, package installation or paid fallback.
"""
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import types

HOST='92.5.89.125'
PUBLIC_KEY='AAAAC3NzaC1lZDI1NTE5AAAAIKR1FGv3QvjsjXbqFsFD94WBRyahccHMFaBn+8MjPjzq'
FINGERPRINT='SHA256:cBeHzIIExa6a/VUmSPKEnTMgnVtMkygDdh3Ue2qH5iI'
MODULES=('advisor_provider','advisor_diagnostics','advisor_credentials','advisor_quota',
    'wordpress_dns_deadline','wordpress_https_deadline','wordpress_secure_https','code_investigator','advisor_groq','fg_comparison_budget','fg_controlled_batches')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def load_runtime(payload):
    limits=payload['evaluation_plan']['case_call_limits']
    expected={r['id']:2 if r['id']=='configuration-security-6' else 3 for r in payload['manifest']}
    if (limits!=expected or sum(limits.values())!=89
            or payload['evaluation_plan']['evaluation_calls_per_model']!=89
            or payload['authority_journal_reset_allowed'] is not False
            or payload['provider_daily_quota_verified'] is not False or payload['budget_lei']!=0):
        raise ValueError('Frozen fair evaluation and unverified external-quota state required')
    bundle=payload['bundle']
    encoded=json.dumps(bundle,sort_keys=True,separators=(',',':')).encode()
    if hashlib.sha256(encoded).hexdigest()!=payload['bundle_sha256']:
        raise ValueError('Source bundle rejected')
    if [r['name'] for r in bundle['modules']]!=list(MODULES):
        raise ValueError('Fixed source registry required')
    for record in bundle['modules']:
        if hashlib.sha256(record['source'].encode()).hexdigest()!=record['sha256']:
            raise ValueError('Module source rejected')
        compile(record['source'],'<reviewed/'+record['name']+'>','exec')
    for record in bundle['modules']:
        module=types.ModuleType(record['name']);module.__file__='<reviewed/'+record['name']+'.py>'
        sys.modules[record['name']]=module
        exec(compile(record['source'],module.__file__,'exec'),module.__dict__)
    return sys.modules['fg_comparison_budget']


def ssh_exchange(command,body,*,runner=subprocess.run):
    actual='SHA256:'+base64.b64encode(hashlib.sha256(base64.b64decode(PUBLIC_KEY)).digest()).decode().rstrip('=')
    if actual!=FINGERPRINT:raise ValueError('Original Oracle Console key rejected')
    with tempfile.TemporaryDirectory(prefix='fg-console-pinned-') as directory:
        hosts=Path(directory)/'known_hosts'
        hosts.write_text(HOST+' ssh-ed25519 '+PUBLIC_KEY+'\n');hosts.chmod(0o600)
        args=['ssh','-F','/dev/null','-T','-i',os.path.expanduser('~/ssh-key-2026-11-26.key.txt'),
            '-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
            '-o','HostKeyAlgorithms=ssh-ed25519','-o','UserKnownHostsFile='+str(hosts),
            '-o','GlobalKnownHostsFile=/dev/null','-o','UpdateHostKeys=no','-o','ConnectTimeout=15',
            'opc@'+HOST,command]
        result=runner(args,input=body,capture_output=True,timeout=100,check=False)
    if result.returncode!=0 or len(result.stdout)>262144:
        raise ValueError('SSH held; never retry inference')
    from advisor_provider import strict_json
    result=strict_json(result.stdout.decode())
    if type(result) is not dict or result.get('key_exported') is True:
        raise ValueError('Private authority response rejected')
    return result


def qualification_proof(runtime,manifest_hash,model,case,*,now,final_stage=False):
    return {'model':model,'manifest_sha256':manifest_hash,'expires_at':now+120,
        'approval_scope':runtime.FINAL_APPROVAL_SCOPE if case==runtime.FINAL_QUALIFICATION_CASE else runtime.RECOVERY_APPROVAL_SCOPE if case==runtime.REQUALIFICATION_CASE else 'gpt-oss-two-qualification-calls-within-182',
        'qualification_only_approved':True,'free_plan_confirmed':True,
        'model_permissions_confirmed':False,'remaining_quotas_confirmed':False,
        'oracle_inference_approved':True,'synthetic_only':True,'tokenizer_verified':True,
        'oracle_context_verified':True,'reservation_accounting_approved':True,
        'accounting_policy_sha256':runtime.RESERVATION_POLICY_SHA256,
        'exact_environment_preflight_required':final_stage}


def run_qualifications(payload,state,*,exchange=ssh_exchange,clock=time.time,pause=time.sleep):
    runtime=load_runtime(payload)
    manifest=payload['manifest'];envelopes=payload['initial_envelopes'];manifest_hash=digest(manifest)
    if manifest_hash!=payload['manifest_sha256'] or digest(envelopes)!=payload['envelopes_sha256']:
        raise ValueError('Frozen original corpus required')
    state=Path(state);journal=state/'controller.sqlite'
    stage=payload.get('qualification_stage')
    final_stage=stage==runtime.FINAL_RECOVERY_POLICY
    if stage is not None and not final_stage:raise ValueError('Unknown qualification stage')
    if final_stage and not journal.exists():raise ValueError('Existing controller history is indispensable; never recreate it')
    counter=runtime.ConservativeInputReservation(owner_approved=True)
    active_case=runtime.FINAL_QUALIFICATION_CASE if final_stage else runtime.REQUALIFICATION_CASE
    proof=lambda model:qualification_proof(runtime,manifest_hash,model,active_case,now=clock(),final_stage=final_stage)
    def remote(data):
        admission=qualification_proof(runtime,manifest_hash,data.get('model',runtime.MODELS[0]),
            data.get('case_id',active_case),now=clock(),final_stage=final_stage)
        body=json.dumps({'bundle':payload['bundle'],'request':data,'admission':admission},
            sort_keys=True,separators=(',',':'),allow_nan=False).encode()
        return exchange(payload['remote_command'],body)
    if journal.exists():
        ledger=runtime.ComparisonLedger(journal,manifest_sha256=manifest_hash)
        expected=ledger.summary()['reserved_calls']
    else:
        ledger=None;expected=1
    data={'protocol':'filip-guard-comparison-dispatch-v1','action':'authorize-final-qualification' if final_stage else 'authorize-requalification',
          'expected_reserved_calls':expected,'manifest':manifest,'initial_envelopes':envelopes}
    if final_stage:
        checked=remote({**data,'action':'offline-preflight'})
        if (checked.get('status')!='comparison-offline-preflight-passed'
                or any(type(checked.get(k)) is not int or checked[k]!=0 for k in ('real_network_calls','real_ai_calls','real_key_reads','inference_calls_this_operation'))
                or checked.get('authority_journal_accessed') is not False
                or checked.get('transport_patches_restored') is not True
                or checked.get('architecture')!='aarch64' or checked.get('os')!='Linux'
                or checked.get('mock_qualified_models')!=list(runtime.MODELS)):
            raise ValueError('Exact Oracle environment offline preflight did not pass')
        print(json.dumps({'status':'oracle-offline-preflight-passed','real_ai_calls':0,'real_key_reads':0,
            'architecture':checked['architecture'],'python_version':checked['python_version'],
            'openssl_version':checked['openssl_version']}),flush=True)
    observed=remote(data)
    expected_status='final-qualification-policy-bound' if final_stage else 'requalification-policy-bound'
    if observed.get('status')!=expected_status or observed.get('inference_calls_this_operation')!=0:
        raise ValueError('Explicit authority bootstrap rejected')
    if ledger is None:
        # Import is transactionally checked and never overwrites an existing file.
        if len(observed['snapshot']['calls'])!=1:
            raise ValueError('Lost controller history; private recovery required')
        ledger=runtime.ComparisonLedger(journal,manifest_sha256=manifest_hash,initialize=True)
        ledger.import_reconciled_authority(observed['snapshot'])
    if final_stage:ledger.import_final_authorization(observed['snapshot'])
    if ledger.terminal_failures()!=(2 if final_stage else 1):
        raise ValueError('Original failure reconciliation missing')
    controller=runtime.ComparisonController(ledger,manifest=manifest,initial_envelopes=envelopes,
        counter=counter,remote=remote,authorize=proof,clock=clock,pause=pause)
    for model,case in ((runtime.MODELS[0],runtime.FINAL_QUALIFICATION_CASE if final_stage else runtime.REQUALIFICATION_CASE),(runtime.MODELS[1],'calibration')):
        active_case=case
        packet=controller.inspector.calibration_packet(model,requalification=case==runtime.REQUALIFICATION_CASE,
            final_qualification=case==runtime.FINAL_QUALIFICATION_CASE)
        with ledger._connection() as db:
            row=db.execute('SELECT state,digest FROM calls WHERE model=? AND case_id=? AND turn=1',(model,case)).fetchone()
        try:
            if row is None:
                report=controller.execute(packet,model=model,case=case,turn=1)
            elif row[1]!=packet['request_sha256']:
                raise ValueError('Stored controller request mismatch')
            elif row[0] in ('reserved','received'):
                report=controller.recover(packet,model=model,case=case,turn=1)
            elif row[0]=='complete':
                report=ledger.recover_response(model,case,1)
            else:
                raise ValueError('New failed qualification stays held')
            if report.get('candidate',{}).get('status')!='abstain':
                raise ValueError('Valid read-only qualification required')
        except Exception:
            # A diagnostic fetch is read-only, never another completion request.
            try:
                result=remote({**controller._base('diagnostic'),'model':model,'case_id':case,'turn':1})
                if result.get('status')=='comparison-private-failure-diagnostic':
                    print(json.dumps({'status':'qualification-held','model':model,
                        'diagnostic':result['diagnostic'],'automatic_retries':0,
                        'controller_attempts_consumed':ledger.summary()['reserved_calls']}),flush=True)
            except Exception:pass
            raise ValueError('Qualification held; no automatic replay') from None
        print(json.dumps({'status':'qualification-validated','model':model,
            'attempts_consumed':ledger.summary()['reserved_calls'],'automatic_retries':0}),flush=True)
    return {'status':'both-qualified-account-quota-evidence-required',
        'attempts_consumed':ledger.summary()['reserved_calls'],'maximum_attempts':182,
        'evaluation_calls_per_model':89,'contest_started':False,
        'remaining_daily_quota_verified':False,'key_exported':False}


def main():
    os.umask(0o077)
    root=Path.home()/'filip-guard-comparison-20261130'
    try:root.mkdir(mode=0o700)
    except FileExistsError:pass
    info=root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise ValueError('Private persistent controller directory required')
    fd=os.open(root/'controller.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        payload=json.loads(Path(sys.argv[1]).read_text())
        print(json.dumps(run_qualifications(payload,root)),flush=True)
    finally:os.close(fd)


if __name__=='__main__':
    try:main()
    except Exception:
        print('{"status":"qualification-resume-held","automatic_retries":0,"key_exported":false}',flush=True)
        raise SystemExit(1)
