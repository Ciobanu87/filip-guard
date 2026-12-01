"""Free CI evaluator + persistent Oracle broker; no phone or paid fallback.

Only synthetic, validated evidence and receipt commitments reach development.
Private quota headers and credentials never enter the public checkpoint.
"""
import base64
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parent
REPO='Ciobanu87/filip-guard'
BRANCH='filip-guard-development'
PROGRESS='reports/ai-comparison-live-progress.json'
MARKER='deployment/controlled-contest-request.json'

CONTROLLER_ENV=('PATH','LD_LIBRARY_PATH','GITHUB_REPOSITORY','GITHUB_REF','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT',
    'FG_OCI_COMPARISON_AUTHORIZED','FG_COMPARISON_CONTROLLED_BATCHES_AUTHORIZED',
    'FG_OCI_HOST','FG_OCI_HOST_ED25519_SHA256','FG_OCI_SSH_PRIVATE_KEY','GITHUB_TOKEN')
PRIVILEGED_BOOTSTRAP='''import json,os,sys
environment=json.load(sys.stdin)
allowed='''+repr(CONTROLLER_ENV)+'''
if type(environment) is not dict or set(environment)-set(allowed) or any(type(v) is not str for v in environment.values()):
    raise SystemExit("Controller environment rejected")
os.execve(sys.executable,[sys.executable,sys.argv[1]],environment)
'''


def privileged_controller_launch(*,environment=None,runner=None):
    """Explicit whitelist via stdin; no sudo -E or secrets in command arguments."""
    source=os.environ if environment is None else environment
    selected={name:source[name] for name in CONTROLLER_ENV if name in source}
    required=set(CONTROLLER_ENV)-{'LD_LIBRARY_PATH'}
    if required-set(selected) or any(not selected[k] for k in required):
        raise ValueError('Complete controller environment required before privilege transition')
    if (selected['GITHUB_REPOSITORY']!=REPO or selected['GITHUB_REF']!='refs/heads/'+BRANCH
            or selected['GITHUB_RUN_ATTEMPT']!='1'
            or selected['FG_OCI_COMPARISON_AUTHORIZED']!='1'
            or selected['FG_COMPARISON_CONTROLLED_BATCHES_AUTHORIZED']!='1'):
        raise ValueError('Approved development controller environment required')
    execute=subprocess.run if runner is None else runner
    result=execute(['sudo','-n',sys.executable,'-c',PRIVILEGED_BOOTSTRAP,str(ROOT/'operations_controlled_comparison.py')],
        input=json.dumps(selected),text=True)
    return result.returncode


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def public_incident_diagnostic(value):
    """Fixed enums/status only; never export private quota or provider text."""
    from advisor_diagnostics import AdvisorFailure
    raw=value if type(value) is dict else {}
    safe=AdvisorFailure(raw.get('code'),raw.get('stage'),http_status=raw.get('http_status'),
        provider_code=raw.get('provider_code'),provider_type=raw.get('provider_type')).diagnostic
    return {k:safe[k] for k in ('code','stage','http_status','provider_code','provider_type') if k in safe}


def reconcile_eighth_intent(progress,authority,*,packet_sha256,failed_job_completed_at,inspection_started_at):
    """Append-only reconciliation evidence, never authority to resend or reset."""
    import datetime,re
    def timestamp(value):
        parsed=datetime.datetime.fromisoformat(value.replace('Z','+00:00'))
        if parsed.tzinfo is None:raise ValueError('Timezone-bound evidence required')
        return parsed.timestamp()
    control=progress['control'];data=progress['data']
    if (control.get('status')!='incident' or control.get('attempts_consumed')!=7
            or str(control.get('github_run_id'))!='46596449627' or control.get('last_started_sequence')!=1
            or data.get('attempts_consumed')!=7 or data.get('attempts_consumed_upper_bound')!=8
            or authority.get('status')!='existing-journal-read-only' or authority.get('attempts')!=7
            or authority.get('reserved_eighth_state')!='absent' or authority.get('diagnostic_present') is not False
            or authority.get('real_ai_calls')!=0 or authority.get('key_reads')!=0
            or type(packet_sha256) is not str or not re.fullmatch('[a-f0-9]{64}',packet_sha256)
            or timestamp(inspection_started_at)-timestamp(failed_job_completed_at)<120):
        raise ValueError('Quiescent authenticated authority absence evidence required')
    cases=data.get('cases',[]);historical=data.get('historical_v1_cases',[])
    if (len(cases)!=1 or cases[0].get('model')!='openai/gpt-oss-20b'
            or cases[0].get('case_id')!='web-code-1' or cases[0].get('independent_repair_verified') is not True
            or len(historical)!=1 or historical[0].get('model')!='openai/gpt-oss-120b'):
        raise ValueError('Both saved evaluations must remain present')
    return {'intent_ordinal':8,'model':'openai/gpt-oss-120b','case_id':'web-code-1','turn':1,
        'packet_sha256':packet_sha256,'status':'not-reserved-on-authority-after-quiescence',
        'packet_digest_origin':'reconstructed-from-saved-peer-first-turn-and-frozen-builder',
        'original_intent_digest_independently_retained':False,
        'authority_attempts':7,'original_local_upper_bound':8,'original_intent_preserved':True,
        'failed_job_completed_at':failed_job_completed_at,'inspection_started_at':inspection_started_at,
        'inference_repeated':False,'automatic_retry_authorized':False,'history_reset':False,
        'resume_requires_separate_controlled_lease_recovery':True}


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


class GitHubCheckpoint:
    """Independent persistent receipt before ACK; fixed development path only."""
    def __init__(self,token):
        if not token:raise ValueError('Ephemeral repository token required before inference')
        self.token=token;self.sha=None;self.data=None

    def request(self,method,body=None):
        connection=http.client.HTTPSConnection('api.github.com',timeout=30,context=ssl.create_default_context())
        path='/repos/'+REPO+'/contents/'+PROGRESS
        if method=='GET':path+='?ref='+BRANCH
        data=None if body is None else json.dumps(body,separators=(',',':')).encode()
        try:
            connection.request(method,path,body=data,headers={'Authorization':'Bearer '+self.token,
                'Accept':'application/vnd.github+json','User-Agent':'filip-guard-controlled-comparison',
                'Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28'})
            response=connection.getresponse();raw=response.read(2*1024*1024+1)
            if method=='GET' and response.status==404:return None
            if response.status not in (200,201) or len(raw)>2*1024*1024:
                raise ValueError('Independent checkpoint API held')
            return json.loads(raw)
        finally:connection.close()

    def read(self):
        result=self.request('GET')
        if result is not None:
            if result.get('encoding')!='base64':raise ValueError('Checkpoint encoding rejected')
            frame=json.loads(base64.b64decode(result['content']))
            if set(frame)!={'control','data'}:raise ValueError('Complete persistent checkpoint frame required')
            self.data=frame['data']
            if frame['control']!=self.control():raise ValueError('Checkpoint control metadata differs from evidence')
            self.sha=result['sha']
        return self.data

    def control(self):
        return {k:self.data.get(k) for k in ('status','attempts_consumed','eligible_after','last_started_sequence',
            'github_run_id','controlled_policy_sha256')} | {'evaluated_model_cases':len(self.data.get('cases',[]))}

    def commit(self):
        grouped={}
        for item in self.data.get('cases',[]):
            grouped.setdefault(item['case_id'],{})[item['model']]=item.get('independent_repair_verified') is True
        counts={'both_repair':0,'120b_only':0,'20b_only':0,'neither_repairs':0}
        for models in grouped.values():
            if set(models)!={'openai/gpt-oss-120b','openai/gpt-oss-20b'}:continue
            left,right=models['openai/gpt-oss-120b'],models['openai/gpt-oss-20b']
            counts['both_repair' if left and right else '120b_only' if left else '20b_only' if right else 'neither_repairs']+=1
        self.data['complementary_analysis']={**counts,'matched_pairs':sum(counts.values()),
            'union_is_observed_upper_bound_only':True,'routing_or_joint_pipeline_validated':False,'architecture_changed':False}
        # Reject provider account metadata and reusable credentials by construction.
        # One small first line lets the continuation task read control state
        # without loading transcripts or consuming Work on repeated analysis.
        text=('{"control":'+json.dumps(self.control(),separators=(',',':'),allow_nan=False)
            +',"data":'+json.dumps(self.data,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=2)+'}\n')
        if len(text.encode())>1024*1024 or any(x in text for x in ('gsk_','PRIVATE KEY-----','quota_metadata','Authorization: Bearer')):
            raise ValueError('Public checkpoint contains unreviewed secret-like data')
        body={'message':'docs: retain controlled comparison checkpoint [skip ci]',
            'branch':BRANCH,'content':base64.b64encode(text.encode()).decode()}
        if self.sha is not None:body['sha']=self.sha
        result=self.request('PUT',body)
        if not result.get('content',{}).get('sha') or not result.get('commit',{}).get('sha'):
            raise ValueError('Independent checkpoint persistence unconfirmed')
        self.sha=result['content']['sha']
        return result['commit']['sha']

    def retain(self,report,ledger):
        key=(report['model'],report['case_id'],report['turn'])
        value={'model':key[0],'case_id':key[1],'turn':key[2],
            'response_sha256':report['response_sha256'],'receipt_body_sha256':digest(report)}
        existing=[r for r in self.data['receipts'] if (r['model'],r['case_id'],r['turn'])==key]
        if existing and existing!=[value]:raise ValueError('Independent receipt commitment changed')
        if not existing:self.data['receipts'].append(value)
        self.data['attempts_consumed']=ledger.summary()['reserved_calls']
        self.commit()  # GitHub confirms a durable commit before any Oracle ACK.
        print(json.dumps({'status':'controlled-response-checkpointed','model':key[0],'case_id':key[1],
            'turn':key[2],'attempts_consumed':self.data['attempts_consumed']}),flush=True)
        return report['response_sha256']

    def retain_intent(self,intent,ledger):
        expected={'model','case_id','turn','packet_sha256','investigation_sha256','authority_anchor_calls','local_intent_ordinal'}
        if set(intent)!=expected or intent['local_intent_ordinal']!=ledger.summary()['reserved_calls']:
            raise ValueError('Exact independent intent commitment required')
        records=self.data.setdefault('controller_intents',[])
        if any(r['local_intent_ordinal']==intent['local_intent_ordinal'] for r in records):
            raise ValueError('Never replace or reuse an earlier committed intent')
        records.append(dict(intent))
        self.data['attempts_consumed_upper_bound']=intent['local_intent_ordinal']
        self.commit()  # A failed write holds the local intent before any dispatch.
        return intent['packet_sha256']


def sandbox_preflight():
    from polyglot_code_lab import PolyglotSandbox
    sandbox=PolyglotSandbox()
    sources={'python':'def healthy(value):\n    return value\n',
        'javascript':'exports.healthy=(value)=>value;','php':'<?php function healthy($value) { return $value; }'}
    for runtime,source in sources.items():
        result=sandbox.call(runtime,source,'healthy',[17])
        if result.get('sandbox_status')!='completed' or result.get('returned')!=17:
            raise ValueError('Isolated execution unavailable; no credential or inference admission')
    return sandbox


def run_case(controller,corpus,fixture,hidden,model,case,limit,sandbox):
    from code_investigator import InvestigationRequest,SourceFile,Evidence
    from maintenance_benchmark import evaluate_calls,execute_fixture
    from repair_investigation_loop import Evaluation,InvestigationLoop
    request=corpus.request_for_fixture(fixture)
    # Do not charge the preceding model's global pacing wait to this case's
    # identical 240-second investigation budget. Authority timing starts at send.
    controller._pace(model,case,limit)
    def evaluated(source,calls):
        value=evaluate_calls(fixture,source,calls,sandbox=sandbox)
        if not value['available']:raise RuntimeError('Isolation/runtime incident')
        return Evaluation(value['passed'],value['tests'],tuple(value['failed_checks']))
    turn=[0]
    dispatch_failure=[None]
    def exchange(current):
        from operations_oracle_ssh_probe import ComparisonDispatchHeld
        turn[0]+=1
        try:
            report=controller.execute(controller.inspector.reviewed_packet(current,model),model=model,case=case,turn=turn[0])
        except ComparisonDispatchHeld as error:
            dispatch_failure[0]=error
            raise
        if report.get('candidate') is None:raise RuntimeError('Response protocol incident')
        return {'request_sha256':report['candidate']['request_sha256'],
            'response':{k:report['candidate'][k] for k in ('status','hypotheses','requested_probes','patches')}}
    began=time.monotonic()
    loop=InvestigationLoop(None,reviewed_exchange=exchange,
        reproduce=lambda req:evaluated(fixture['source'],fixture['public_calls']),
        probes={'reproduce':lambda req:evaluated(fixture['source'],fixture['public_calls']),
            'inspect-boundary':lambda req:evaluated(fixture['source'],hidden['diagnostic_calls'])},
        evaluate_candidate=lambda req,patches:evaluated(patches[0]['replacement'],fixture['public_calls']),
        independent_acceptance=lambda req,patches:evaluated(patches[0]['replacement'],hidden['checks']),
        authorize=lambda req:True,max_model_calls=limit,max_probe_calls=2,max_seconds=240)
    report=loop.run(request)
    if dispatch_failure[0] is not None:raise dispatch_failure[0]
    if report['status']=='held' and report['reason'] not in ('independent-acceptance-failed','probe-returned-no-new-evidence'):
        raise RuntimeError('Investigation/transport incident; do not retry')
    if report['reason']=='time-budget':raise RuntimeError('Case deadline incident')
    evidence={'loop':report,'apply':None,'rollback':None}
    repaired=False
    if report['status']=='accepted-proposal':
        raw=report['reviewed_request']
        reviewed=InvestigationRequest(raw['target_id'],tuple(SourceFile(s['path'],s['content']) for s in raw['sources']),
            tuple(Evidence(e['evidence_id'],e['kind'],e['text']) for e in raw['observations']),raw['available_probes'])
        envelope={'request_sha256':report['proposal']['request_sha256'],
            'response':{k:report['proposal'][k] for k in ('status','hypotheses','requested_probes','patches')}}
        applied=execute_fixture(fixture,hidden['checks'],envelope,approve_disposable=True,sandbox=sandbox,reviewed_request=reviewed)
        rollback=execute_fixture(fixture,hidden['checks'],envelope,approve_disposable=True,force_rollback=True,sandbox=sandbox,reviewed_request=reviewed)
        evidence.update(apply=applied,rollback=rollback)
        repaired=(applied['status']=='applied' and applied.get('encrypted_backup_verified') is True
            and applied.get('followup_checks',{}).get('passed') is True
            and rollback['status']=='rolled_back' and rollback.get('final_source_matches_original') is True
            and rollback.get('encrypted_backup_verified') is True)
        if not repaired:raise RuntimeError('Backup/application/independent verification/rollback incident')
    if time.monotonic()-began>=240:raise RuntimeError('Case execution deadline incident')
    return {'model':model,'case_id':case,'outcome':'repaired' if repaired else 'abstained' if report['status']=='abstained' else 'failed',
        'independent_repair_verified':repaired,'seconds':round(time.monotonic()-began,6),
        'model_calls':report['model_calls'],'probe_calls':report['probe_calls'],
        'fresh_provider_response_verified':True,'changes_applied_in_disposable_lab':repaired,
        'qualitative_review_pending':True,'evidence':evidence}


def run():
    if (os.environ.get('FG_COMPARISON_CONTROLLED_BATCHES_AUTHORIZED')!='1'
            or os.environ.get('GITHUB_REPOSITORY')!=REPO or os.environ.get('GITHUB_REF')!='refs/heads/'+BRANCH
            or os.environ.get('GITHUB_RUN_ATTEMPT')!='1'):
        raise ValueError('Only the owner-approved first-attempt development workflow may run')
    marker=json.loads((ROOT/MARKER).read_text())
    if marker.get('contest_closed') is True:raise ValueError('Owner closed the extended contest; no inference')
    if (marker.get('authorization')!='owner-approved-controlled-batches-unknown-daily-balance'
            or marker.get('maximum_total_attempts')!=182 or marker.get('evaluation_calls_per_model')!=89
            or marker.get('rolling_internal_token_cap')!=160000 or marker.get('budget_lei')!=0
            or marker.get('do_not_repeat_qualifications') is not True
            or marker.get('continue_next_batches_approved') is not True
            or marker.get('comparison_protocol')!='schema-v2' or marker.get('comparable_pairs')!=29
            or marker.get('schema_v2_owner_approved') is not True or marker.get('preserved_migration_attempts')!=6
            or type(marker.get('sequence')) is not int or marker['sequence']<0):
        raise ValueError('Exact owner-controlled tranche bounds required')
    for path,expected in marker['source_sha256'].items():
        if hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=expected:raise ValueError('Frozen executor source changed')
    corpus=load('controlled_corpus','tests/ai_model_evaluation/corpus.py')
    public,hidden,manifest=corpus.load()
    envelopes={e['id']:corpus.review_request(corpus.request_for_fixture(e['fixture'])) for e in public['cases']}
    from operations_oracle_groq_presence import comparison_source_bundle,prepare_comparison_dispatch,dispatch_comparison
    bundle,bundle_hash=comparison_source_bundle(ROOT)
    if bundle_hash!=marker['bundle_sha256'] or digest(manifest)!=marker['manifest_sha256']:
        raise ValueError('Frozen bundle or manifest mismatch')
    # Keep CI's existing evaluator class identities intact. Memory-only module
    # replacement belongs to the separate Oracle interpreter, never this host.
    runtime=load('controlled_budget','tests/ai_model_evaluation/budget.py')
    controlled=load('fg_controlled_batches','comparison_controlled_batches.py')
    sys.modules['fg_controlled_batches']=controlled
    sandbox=sandbox_preflight()  # Before SSH credentials or Groq access.
    print('{"status":"controlled-isolated-laboratory-ready"}',flush=True)
    store=GitHubCheckpoint(os.environ.get('GITHUB_TOKEN'))
    prior=store.read()
    if prior is None:
        if marker['sequence']!=0:raise ValueError('Missing persistent checkpoint; never reset')
        store.data={'protocol':'filip-guard-controlled-comparison-v1','manifest_sha256':digest(manifest),
            'controlled_policy_sha256':controlled.POLICY_SHA256,'attempts_consumed':4,'receipts':[],'cases':[],
            'status':'ready','last_started_sequence':-1,'maximum_attempts':182,'evaluation_calls_per_model':89,
            'external_daily_balance_verified':False,'budget_lei':0,'winner':None,'qualitative_review_pending':True}
    migrating=store.data.get('comparison_protocol')!='schema-v2'
    if migrating:
        if (marker['sequence']!=1 or store.data.get('last_started_sequence')!=0
                or store.data.get('status')!='incident' or store.data.get('attempts_consumed')!=6
                or len(store.data.get('cases',[]))!=1 or len(store.data.get('receipts',[]))!=1):
            raise ValueError('Exact preserved six-call migration checkpoint required')
        historical=store.data['cases'][0]
        if (historical.get('case_id')!='commerce-booking-1' or historical.get('model')!='openai/gpt-oss-120b'
                or historical.get('independent_repair_verified') is not True):
            raise ValueError('Original successful evaluation required')
        store.data['historical_v1_cases']=store.data['cases']
        store.data['historical_v1_incident']={k:store.data.get(k) for k in ('reason','incident_diagnostic','github_run_id','attempts_consumed_upper_bound')}
        store.data['cases']=[]
        for key in ('reason','incident_diagnostic','attempts_consumed_upper_bound'):store.data.pop(key,None)
        store.data.update(status='budget_wait',comparison_protocol='schema-v2',comparable_pairs=29)
    resuming_intent=False
    if store.data.get('status')=='incident':
        resolution=store.data.get('intent_8_resolution')
        if (marker.get('controller_recovery_owner_approved') is not True or marker['sequence']!=2
                or not resolution or digest(resolution)!=marker.get('intent_resolution_sha256')
                or store.data.get('attempts_consumed')!=7 or store.data.get('attempts_consumed_upper_bound')!=8
                or store.data.get('last_started_sequence')!=1):
            raise ValueError('Unreconciled incident forbids execution')
        verified=reconcile_eighth_intent({'control':store.control(),'data':store.data},
            {'status':'existing-journal-read-only','attempts':7,'reserved_eighth_state':'absent',
             'diagnostic_present':False,'real_ai_calls':0,'key_reads':0},
            packet_sha256=resolution['packet_sha256'],failed_job_completed_at=resolution['failed_job_completed_at'],
            inspection_started_at=resolution['inspection_started_at'])
        if any(resolution.get(k)!=v for k,v in verified.items()):raise ValueError('Reconciliation evidence changed')
        store.data.setdefault('execution_recovery_audit',[]).append({
            'failed_run_id':store.data.get('github_run_id'),'reason':store.data.get('reason'),
            'local_upper_bound':8,'resolution_sha256':digest(resolution),
            'history_reset':False,'uncertain_request_repeated':False})
        store.data['status']='budget_wait'
        resuming_intent=True
    if (store.data['manifest_sha256']!=digest(manifest) or store.data['controlled_policy_sha256']!=controlled.POLICY_SHA256
            or store.data['status'] in ('incident','complete') or marker['sequence']!=store.data['last_started_sequence']+1):
        raise ValueError('Persistent checkpoint forbids a new execution')
    if store.data['status'] not in ('ready','budget_wait'):raise ValueError('Previous execution did not finish cleanly')
    store.data.update(status='starting',last_started_sequence=marker['sequence'],github_run_id=os.environ.get('GITHUB_RUN_ID'))
    store.commit()  # Confirm independent write permission before any model call.
    print(json.dumps({'status':'controlled-independent-checkpoint-ready','attempts_consumed':store.data['attempts_consumed']}),flush=True)
    nonce=secrets.token_hex(32);case=None;ledger=None;active_model=None
    def proof(model):
        return {'model':model,'manifest_sha256':digest(manifest),'expires_at':time.time()+120,
            'approval_scope':controlled.SCOPE,'controlled_policy_sha256':controlled.POLICY_SHA256,
            'controlled_batches_approved':True,'unknown_daily_balance_approved':True,
            'free_plan_confirmed':True,'oracle_inference_approved':True,'synthetic_only':True,
            'tokenizer_verified':True,'oracle_context_verified':True,'remaining_quotas_confirmed':False,
            'reservation_accounting_approved':True,'accounting_policy_sha256':runtime.RESERVATION_POLICY_SHA256,
            'batch_nonce':nonce,'comparison_protocol':'schema-v2','owner_schema_v2_approved':True,
            'owner_controller_recovery_approved':marker.get('controller_recovery_owner_approved') is True,
            'intent_resolution_sha256':marker.get('intent_resolution_sha256')}
    def base(action):
        return {'protocol':'filip-guard-comparison-dispatch-v1','action':action,
            'expected_reserved_calls':ledger.summary()['reserved_calls'] if ledger else store.data['attempts_consumed'],
            'manifest':manifest,'initial_envelopes':envelopes}
    def remote(data):
        command,payload=prepare_comparison_dispatch(bundle,data,expected_bundle_sha256=bundle_hash,
            expected_manifest_sha256=digest(manifest),expected_envelopes_sha256=digest(envelopes),
            expected_reservation_policy_sha256=runtime.RESERVATION_POLICY_SHA256,admission=proof(data.get('model')))
        return dispatch_comparison(command,payload)
    began=time.monotonic()
    temporary=tempfile.TemporaryDirectory(prefix='fg-ci-controlled-')
    try:
        observed=remote(base('controlled-authorize'))
        snapshot=observed['snapshot']
        if len(snapshot['calls'])!=store.data['attempts_consumed']:raise ValueError('Authoritative call count differs')
        directory=temporary.name
        os.chmod(directory,0o700)
        ledger=runtime.ComparisonLedger(Path(directory)/'controller.sqlite',manifest_sha256=digest(manifest),initialize=True)
        controlled.import_snapshot(ledger,snapshot)
        print(json.dumps({'status':'controlled-authority-history-loaded','attempts_consumed':ledger.summary()['reserved_calls']}),flush=True)
        for expected in store.data['receipts']:
            report=remote({**base('recover'),'model':expected['model'],'case_id':expected['case_id'],'turn':expected['turn']})
            if digest(report)!=expected['receipt_body_sha256'] or report['response_sha256']!=expected['response_sha256']:
                raise ValueError('Independent receipt history mismatch')
        controller=runtime.ComparisonController(ledger,manifest=manifest,initial_envelopes=envelopes,
            counter=runtime.ConservativeInputReservation(owner_approved=True),remote=remote,authorize=proof,
            clock=time.time,pause=time.sleep,persist_receipt=store.retain,monotonic=time.monotonic,persist_intent=store.retain_intent)
        by_id={e['id']:e['fixture'] for e in public['cases']}
        resumed=None
        if resuming_intent:
            resolution=store.data['intent_8_resolution']
            existing=next(row for row in snapshot['pairs'] if row[0]=='web-code-1')
            nonce=existing[1]
            args={'case_id':'web-code-1','model':'openai/gpt-oss-120b','turn':1,'nonce':nonce,
                'packet_sha256':resolution['packet_sha256'],'evidence_sha256':digest(resolution),
                'peer_evidence_sha256':digest(store.data['cases'][0])}
            resumed=remote({**base('controlled-resume-unsubmitted'),**args})
            local=controlled.resume_unsubmitted(ledger,args['case_id'],args['model'],1,nonce,
                args['packet_sha256'],args['evidence_sha256'],args['peer_evidence_sha256'],owner_approved=True)
            if resumed!={**local,'key_exported':False,'inference_calls_this_operation':0}:
                raise ValueError('Authority reconciliation was not confirmed')
            print('{"status":"controlled-eighth-intent-reconciled-no-call-repeated"}',flush=True)
        while time.monotonic()-began<18000:
            if resumed is not None:
                admitted=resumed;resumed=None
            else:
                nonce=secrets.token_hex(32)
                admitted=remote({**base('controlled-claim'),'nonce':nonce})
            if admitted['status']=='controlled-contest-complete':
                store.data.update(status='complete',attempts_consumed=ledger.summary()['reserved_calls'])
                store.commit();print(json.dumps({'status':'controlled-contest-complete','attempts_consumed':store.data['attempts_consumed']}),flush=True);return
            if admitted['status']=='controlled-budget-wait':
                store.data.update(status='budget_wait',eligible_after=admitted['eligible_after'],attempts_consumed=ledger.summary()['reserved_calls'])
                store.commit();print(json.dumps({'status':'controlled-budget-wait','eligible_after':admitted['eligible_after']}),flush=True);return
            if admitted['status'] not in ('controlled-pair-admitted','controlled-existing-pair-resumed'):raise ValueError('Batch admission rejected')
            case=admitted['case_id']
            print(json.dumps({'status':'controlled-pair-admitted','case_id':case,
                'maximum_new_calls':len(admitted['models'])*admitted['maximum_calls_per_model']}),flush=True)
            # Mirror the authority lease without changing its permanent history.
            with ledger._connection() as db:
                existing=db.execute('SELECT nonce,state FROM controlled_pairs WHERE case_id=?',(case,)).fetchone()
                if existing is None:
                    db.execute('INSERT INTO controlled_pairs VALUES (?,?,?,?,?)',(case,nonce,'running',time.time(),'{}'))
                elif admitted['status']!='controlled-existing-pair-resumed' or existing!=(nonce,'running'):
                    raise ValueError('Never overwrite an existing batch lease')
            store.data.update(status='running',active_case=case);store.commit()
            for model in admitted['models']:
                active_model=model
                result=run_case(controller,corpus,by_id[case],hidden['cases'][case],model,case,admitted['maximum_calls_per_model'],sandbox)
                result['comparison_protocol']='schema-v2'
                store.data['cases'].append(result)
                store.data.update(attempts_consumed=ledger.summary()['reserved_calls'])
                checkpoint=store.commit()
                bound={'model':model,'case_id':case,'evidence_sha256':digest(result),
                    'independent_checkpoint_confirmed':True,'checkpoint_commit':checkpoint,'outcome':result['outcome']}
                remote({**base('controlled-finish-model'),'case_id':case,'nonce':nonce,'model':model,'result':bound})
                controlled.finish_model(ledger,case,nonce,model,bound)
                print(json.dumps({'status':'controlled-model-evaluated','case_id':case,'model':model,
                    'outcome':result['outcome'],'attempts_consumed':ledger.summary()['reserved_calls']}),flush=True)
            case=None
        store.data.update(status='budget_wait',eligible_after=time.time()+3600)
        store.commit()
    except Exception as error:
        from operations_oracle_ssh_probe import ComparisonDispatchHeld
        if type(error) is ComparisonDispatchHeld:
            store.data['execution_failure']={'code':error.failure_code,'dispatch_state':error.dispatch_state}
        if case is not None and ledger is not None and active_model is not None:
            try:
                with ledger._connection() as db:
                    turn=db.execute('SELECT max(turn) FROM calls WHERE model=? AND case_id=?',
                        (active_model,case)).fetchone()[0]
                if turn is not None:
                    retained=remote({**base('diagnostic'),'model':active_model,'case_id':case,'turn':turn})
                    store.data['incident_diagnostic']=public_incident_diagnostic(retained.get('diagnostic'))
            except Exception:
                pass  # Failed read never creates a retry, reset or new admission.
        if case is not None:
            try:
                remote({**base('controlled-halt'),'nonce':nonce})
                store.data['attempts_consumed']=ledger.summary()['reserved_calls']
            except Exception:pass
        store.data.update(status='incident',reason='execution-held-no-automatic-retry',
            attempts_consumed_upper_bound=ledger.summary()['reserved_calls'] if ledger else store.data['attempts_consumed'])
        try:store.commit()
        except Exception:pass
        print('{"status":"controlled-contest-incident-held","automatic_retries":0}',flush=True)
        raise SystemExit(1)
    finally:
        temporary.cleanup()


if __name__=='__main__':
    try:
        if sys.argv[1:]==['--privileged-controller']:
            raise SystemExit(privileged_controller_launch())
        if sys.argv[1:]:raise ValueError('Unknown controller invocation')
        run()
    except Exception:
        print('{"status":"controlled-contest-not-started","automatic_retries":0}',flush=True)
        raise SystemExit(1)
