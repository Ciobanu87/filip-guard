"""Explicit local-only synthetic repair evaluation; never installs/pulls a model.

Requires an existing shared ledger, measured matching lab profile and separate
explicit disposable-write approval. It creates no cloud provider, production
factory or case-specific repair. Independent inputs stay outside model context.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from advisor_provider import OllamaProvider, strict_json
from code_investigator import InvestigationHeld,LocalInvestigationAdmission,lab_profile_digest
from common_autofix import CommonAutoFix
from isolated_code_adapter import IsolatedCodeAdapter
from maintenance_benchmark import canonical,evaluate_calls,investigation_request
from repair_investigation_loop import Evaluation,InvestigationLoop
from verified_external_backups import VerifiedExternalBackups


def measured_profile(settings_sha256):
    return lab_profile_digest(runtime='python',version=sys.version.split()[0],
        components={'sqlite':sqlite3.sqlite_version},settings_sha256=settings_sha256)


def run_case(fixture,independent_calls,ledger,*,local_inference_authorized=False,
             approve_disposable_repair=False,model='qwen3:0.6b',force_postcheck_failure=False):
    if local_inference_authorized is not True:
        return {'status':'held','reason':'local-inference-not-authorized','fresh_inference_performed':False,
                'changes_applied':False,'external_model_calls':0,'production_active':False}
    encoded_fixture=canonical(fixture);encoded_checks=canonical(independent_calls)
    if len(encoded_fixture.encode())>64000 or len(encoded_checks.encode())>64000:
        raise InvestigationHeld('Bounded detached synthetic evaluation required')
    fixture=strict_json(encoded_fixture);independent_calls=strict_json(encoded_checks)
    if (type(fixture) is not dict or fixture.get('runtime')!='python'
            or fixture.get('source_path')!='site_logic.py'
            or type(independent_calls) is not list or not 1<=len(independent_calls)<=30):
        raise InvestigationHeld('Explicit bounded synthetic Python fixture required')
    expected=fixture.get('required_lab_profile')
    actual=measured_profile(fixture.get('settings_sha256'))
    if type(expected) is not str or expected!=actual:
        return {'status':'held','reason':'lab-profile-mismatch','fresh_inference_performed':False,
                'changes_applied':False,'external_model_calls':0,'production_active':False}
    request=investigation_request(fixture)
    provider=OllamaProvider(model)
    scope_hash=sha256(('synthetic-local-evaluation:'+fixture['id']+fixture['source']).encode()).hexdigest()
    scope=scope_hash[:32]+':'+scope_hash[32:]
    admission=LocalInvestigationAdmission(ledger,provider=provider,scope=lambda:scope,
        authorize=lambda:local_inference_authorized is True,daily_calls=8)

    def evaluation(source,calls):
        report=evaluate_calls(fixture,source,calls)
        if not report['available'] or not report['tests']:
            raise InvestigationHeld('Isolated reproduction or test execution unavailable')
        return Evaluation(report['passed'],report['tests'],tuple(report['failed_checks']))
    def candidate(patches):
        if len(patches)!=1 or patches[0]['path']!='site_logic.py':
            raise InvestigationHeld('Single exact reviewed resource required')
        return patches[0]['replacement']
    loop=InvestigationLoop(provider,local_inference_authorized=True,call_admission=admission,
        lab_profile=lambda req:measured_profile(fixture['settings_sha256'])
            if measured_profile(fixture['settings_sha256'])==expected else False,
        reproduce=lambda req:evaluation(fixture['source'],fixture['public_calls']),
        probes={'reproduce':lambda req:evaluation(fixture['source'],fixture['public_calls'])},
        evaluate_candidate=lambda req,patches:evaluation(candidate(patches),fixture['public_calls']),
        independent_acceptance=lambda req,patches:evaluation(candidate(patches),independent_calls),
        authorize=lambda req:local_inference_authorized is True,
        max_model_calls=3,max_probe_calls=2,max_seconds=90)
    investigation=loop.run(request)
    public={key:investigation[key] for key in ('status','reason','model_calls','probe_calls',
        'candidate_evaluations','fresh_inference_performed','root_cause_verified')}
    if 'contract_failure_code' in investigation:
        public['contract_failure_code']=investigation['contract_failure_code']
    public.update(changes_applied=False,external_model_calls=0,production_active=False,
        inference_mode='authorized-local-model',autonomous_repair_demonstrated=False)
    if investigation['status']!='accepted-proposal':return public
    if approve_disposable_repair is not True:return {**public,'status':'approval-required'}
    replacement=candidate(investigation['proposal']['patches'])
    with tempfile.TemporaryDirectory(prefix='fg-real-local-inference-') as directory:
        root=Path(directory);path=root/'site_logic.py';path.write_text(fixture['source']);path.chmod(0o600)
        adapter=IsolatedCodeAdapter(root)
        class Store:
            def __init__(self):self.values={}
            def put(self,k,v):self.values[k]=v
            def get(self,k):return self.values[k]
        key=os.urandom(32)
        backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite',adapter.origin,
            Store(),lambda key_id:key,key_id='ephemeral-local-model-fixture')
        def verify(before,written,phase):
            if phase=='rollback':return written.content==fixture['source']
            return (not force_postcheck_failure
                    and evaluation(written.content,fixture['public_calls']).passed
                    and evaluation(written.content,independent_calls).passed)
        engine=CommonAutoFix(root/'repairs.sqlite',backups,adapter,verify,
            authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
        identity={'actor':7,'session':'s'*43}
        evidence={'request_sha256':investigation['proposal']['request_sha256'],
            'independent_checks_sha256':sha256(canonical(independent_calls).encode()).hexdigest(),
            'lab_profile_sha256':actual,'local_inference_completed':True,'synthetic_only':True}
        plan=engine.propose(adapter.target,replacement,evidence,**identity)
        token=engine.approve(plan['plan_id'],confirmed=True,**identity)
        outcome=engine.apply(plan['plan_id'],token,**identity)
        backup=backups.get_backup(outcome['backup_id'])
        backup_verified=backup['content']==fixture['source']
        followup=outcome['status']=='applied' and evaluation(path.read_text(),independent_calls).passed
        public.update(status=outcome['status'],changes_applied=outcome['changes_applied'],
            source_sha256=sha256(fixture['source'].encode()).hexdigest(),
            candidate_sha256=sha256(replacement.encode()).hexdigest(),
            recovery_validated=bool(outcome['status']=='rolled_back' and path.read_text()==fixture['source']),
            forced_postcheck_failure=force_postcheck_failure,
            encrypted_backup_verified=backup_verified,independent_followup_passed=followup,
            autonomous_repair_demonstrated=bool(followup and backup_verified and public['fresh_inference_performed']))
    return public
