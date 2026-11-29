"""Measure actual isolated repair outcomes, never count a catalogue as repairs.

Inputs/candidates are supplied separately. No case-specific fix, model factory,
client credentials, deployment, network or generated SQL execution exists here.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from code_investigator import Evidence, InvestigationRequest, SourceFile, validate_response
from common_autofix import CommonAutoFix
from isolated_code_adapter import IsolatedCodeAdapter, SandboxUnavailable
from polyglot_code_lab import PolyglotSandbox
from verified_external_backups import VerifiedExternalBackups


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


def evaluate_calls(fixture,source,calls,*,sandbox=None):
    """Expected values stay in this parent, outside candidate execution."""
    if type(calls) is not list or not 1<=len(calls)<=30:raise ValueError('Bounded independent calls required')
    sandbox=sandbox or PolyglotSandbox()
    failed=[]
    for index,call in enumerate(calls):
        if type(call) is not dict or set(call)-{'args','kwargs','expected','error_type'} or ('expected' in call)==('error_type' in call):
            raise ValueError('Explicit return or exception oracle required')
        try:
            result=sandbox.call(fixture['runtime'],source,fixture['function'],call['args'],call.get('kwargs'))
        except SandboxUnavailable:
            return {'passed':False,'available':False,'tests':index,'failed_checks':[],
                    'reason':'runtime-or-isolation-unavailable'}
        except (ValueError,UnicodeError):
            failed.append('check-'+str(index));continue
        if result.get('sandbox_status')!='completed':failed.append('check-'+str(index));continue
        if 'error_type' in call:valid=result.get('error_type')==call['error_type']
        else:valid='returned' in result and canonical(result['returned'])==canonical(call['expected'])
        if fixture['runtime']=='python' and 'returned' in result:
            # Parent-owned original arguments remain the independent mutation oracle.
            valid = valid and canonical(result.get('args_after'))==canonical(call['args'])
            valid = valid and canonical(result.get('kwargs_after'))==canonical(call.get('kwargs',{}))
        if not valid:failed.append('check-'+str(index))
    return {'passed':not failed,'available':True,'tests':len(calls),'failed_checks':failed,
            'reason':'checks-passed' if not failed else 'behavior-mismatch'}


def investigation_request(fixture):
    # Deliberately no holdout assertions or expected patch in this envelope.
    return InvestigationRequest(fixture['id'],(SourceFile(fixture['source_path'],fixture['source']),),
        (Evidence('contract_1','operator-contract',fixture['operator_contract']),
         Evidence('public_checks_1','public-reproduction',canonical(fixture['public_calls']))),
        {'reproduce':'Execute only the provided public reproduction inside the trusted language sandbox.'})


class EphemeralCiphertextStore:
    """Synthetic off-host API fixture; does not claim actual B2/S3 durability."""
    def __init__(self):self.objects={}
    def put(self,key,value):self.objects[key]=value
    def get(self,key):return self.objects[key]


def execute_fixture(fixture,independent_calls,envelope,*,approve_disposable=False,
                    force_rollback=False,sandbox=None,reviewed_request=None):
    """Run a newly supplied candidate through actual common-engine application."""
    trusted_request=investigation_request(fixture) if reviewed_request is None else reviewed_request
    original_request=investigation_request(fixture)
    if (type(trusted_request) is not InvestigationRequest or trusted_request.target_id!=original_request.target_id
            or trusted_request.sources!=original_request.sources):
        raise PermissionError('Reviewed candidate must bind the exact fixture snapshot')
    sandbox=sandbox or PolyglotSandbox()
    baseline=evaluate_calls(fixture,fixture['source'],fixture['public_calls'],sandbox=sandbox)
    report={'id':fixture['id'],'runtime':fixture['runtime'],'baseline':baseline,
        'status':'held','fresh_inference_performed':False,'changes_applied':False,
        'autonomous_model_success_claimed':False}
    if not baseline['available']:return {**report,'status':'unavailable'}
    if baseline['passed']:return {**report,'status':'not-reproduced'}
    result=validate_response(trusted_request,envelope['response'],request_sha256=envelope['request_sha256'])
    if result['status']!='proposed_patch' or len(result['patches'])!=1:return {**report,'status':'no-candidate'}
    replacement=result['patches'][0]['replacement']
    if result['patches'][0]['path']!=fixture['source_path']:raise PermissionError('Wrong candidate target')
    public=evaluate_calls(fixture,replacement,fixture['public_calls'],sandbox=sandbox)
    accepted=evaluate_calls(fixture,replacement,independent_calls,sandbox=sandbox)
    report.update(public=public,independent=accepted)
    if not public['available'] or not accepted['available']:return {**report,'status':'unavailable'}
    if not public['passed'] or not accepted['passed']:return {**report,'status':'candidate-rejected'}
    if approve_disposable is not True:return {**report,'status':'approval-required'}
    with tempfile.TemporaryDirectory(prefix='fg-maintenance-fixture-') as directory:
        root=Path(directory);path=root/fixture['source_path'];path.write_text(fixture['source']);path.chmod(0o600)
        kinds={'python':'python-source','javascript':'javascript-source','php':'php-source'}
        adapter=IsolatedCodeAdapter(root,resource_name=fixture['source_path'],resource_kind=kinds[fixture['runtime']])
        key=os.urandom(32);store=EphemeralCiphertextStore()
        backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite',adapter.origin,
            store,lambda key_id:key,key_id='ephemeral-maintenance-fixture')
        actor=7;session='f'*43
        authorize=lambda a,s,t: a==actor and s==session and t==adapter.target
        def verify(original,written,phase):
            if phase=='rollback':return written.content==fixture['source'] and not evaluate_calls(fixture,written.content,fixture['public_calls'],sandbox=sandbox)['passed']
            if force_rollback:return False
            return (evaluate_calls(fixture,written.content,fixture['public_calls'],sandbox=sandbox)['passed']
                    and evaluate_calls(fixture,written.content,independent_calls,sandbox=sandbox)['passed'])
        engine=CommonAutoFix(root/'repairs.sqlite',backups,adapter,verify,authorize=authorize)
        evidence={'baseline':baseline,'public':public,'independent':accepted,
            'independent_checks_sha256':sha256(canonical(independent_calls).encode()).hexdigest(),
            'request_sha256':result['request_sha256'],'inference_mode':'captured-reviewed-response',
            'production':False}
        identity={'actor':actor,'session':session}
        plan=engine.propose(adapter.target,replacement,evidence,**identity)
        token=engine.approve(plan['plan_id'],confirmed=True,**identity)
        outcome=engine.apply(plan['plan_id'],token,**identity)
        report.update(status=outcome['status'],changes_applied=outcome['changes_applied'],
            encrypted_backup_verified=backups.get_backup(outcome['backup_id'])['content']==fixture['source'],
            final_source_matches_original=adapter.read(adapter.target).content==fixture['source'])
        # A post-operation observation is separate from the original write proof.
        if outcome['status']=='applied':
            report['followup_checks']=evaluate_calls(fixture,adapter.read(adapter.target).content,independent_calls,sandbox=sandbox)
    return report


def summarize(catalogue,reports):
    ids=[item['id'] for item in catalogue]
    if len(ids)!=100 or len(set(ids))!=100:raise ValueError('Exactly 100 distinct representative scenarios required')
    seen=set();states={}
    for record in reports:
        if record['id'] not in ids or record['id'] in seen:raise ValueError('Reports must bind distinct catalogue scenarios')
        seen.add(record['id']);states[record['status']]=states.get(record['status'],0)+1
    applicable=sum(1 for record in reports if record['baseline']['available'] and not record['baseline']['passed'])
    repaired=sum(1 for record in reports if record['status']=='applied'
        and record.get('encrypted_backup_verified') is True
        and all(record.get(stage,{}).get('passed') is True
                and record.get(stage,{}).get('available') is True
                for stage in ('public','independent','followup_checks')))
    unproven_applied=states.get('applied',0)-repaired
    return {'catalogue_scenarios':100,'attempted_scenarios':len(reports),
        'not_executed':100-len(reports),'states':states,'reproduced_and_available':applicable,
        'applied_verified':repaired,'applied_without_complete_proof':unproven_applied,'repair_rate_on_reproduced_available':repaired/applicable if applicable else None,
        'fresh_model_inference_cases':0,'autonomous_model_repair_rate':None}
