"""One owner-approved pair of synthetic qualification slots; no contest runner.

Only launched by a frozen one-shot development workflow. Uses the existing
Oracle key in place and the common 182-attempt journal, never a second budget.
"""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
from hashlib import sha256

ROOT=Path(__file__).resolve().parent

def load(name):
    spec=importlib.util.spec_from_file_location('qualification_'+name,ROOT/'tests/ai_model_evaluation'/(name+'.py'))
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result

def digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def run():
    if (os.environ.get('FG_COMPARISON_TWO_QUALIFICATION_AUTHORIZED')!='1'
            or os.environ.get('GITHUB_REPOSITORY')!='Ciobanu87/filip-guard'
            or os.environ.get('GITHUB_REF')!='refs/heads/filip-guard-development'
            or os.environ.get('GITHUB_RUN_ATTEMPT')!='1'):
        raise ValueError('Single approved workflow attempt required')
    from operations_oracle_groq_presence import comparison_source_bundle,prepare_comparison_dispatch,dispatch_comparison
    budget=load('budget');corpus=load('corpus')
    public,_,manifest=corpus.load()
    envelopes={entry['id']:corpus.investigator_envelope(entry['id']) for entry in public['cases']}
    bundle,bundle_hash=comparison_source_bundle(ROOT)
    manifest_hash=digest(manifest);envelopes_hash=digest(envelopes)
    request=json.loads((ROOT/'deployment/groq-two-qualification-request.json').read_text())
    if (request['bundle_sha256']!=bundle_hash or request['manifest_sha256']!=manifest_hash
            or request['max_calls']!=2 or request['total_ceiling']!=182
            or request['automatic_retries']!=0 or request['free_plan_owner_evidence'] is not True):
        raise ValueError('Frozen owner qualification commitment rejected')
    for path,expected in request['source_sha256'].items():
        if sha256((ROOT/path).read_bytes()).hexdigest()!=expected:raise ValueError('Source commitment rejected')
    counter=budget.ConservativeInputReservation(owner_approved=True)
    def proof(model):
        return {'model':model,'manifest_sha256':manifest_hash,'expires_at':time.time()+120,
            'approval_scope':'gpt-oss-two-qualification-calls-within-182',
            'qualification_only_approved':True,'free_plan_confirmed':True,
            'model_permissions_confirmed':False,'remaining_quotas_confirmed':False,
            'oracle_inference_approved':True,'synthetic_only':True,'tokenizer_verified':True,
            'oracle_context_verified':True,'reservation_accounting_approved':True,
            'accounting_policy_sha256':budget.RESERVATION_POLICY_SHA256}
    def remote(data):
        admission=proof(data.get('model'))
        command,payload=prepare_comparison_dispatch(bundle,data,expected_bundle_sha256=bundle_hash,
            expected_manifest_sha256=manifest_hash,expected_envelopes_sha256=envelopes_hash,
            expected_reservation_policy_sha256=budget.RESERVATION_POLICY_SHA256,admission=admission)
        return dispatch_comparison(command,payload)
    with tempfile.TemporaryDirectory(prefix='fg-qualification-') as directory:
        os.chmod(directory,0o700)
        ledger=budget.ComparisonLedger(Path(directory)/'controller.sqlite',manifest_sha256=manifest_hash,initialize=True)
        controller=budget.ComparisonController(ledger,manifest=manifest,initial_envelopes=envelopes,counter=counter,
            remote=remote,authorize=proof,clock=time.time,pause=time.sleep)
        initialized=remote(controller._base('initialize'))
        if initialized.get('status')!='comparison-authority-initialized' or initialized.get('ledger')!=ledger.summary():
            raise ValueError('Exclusive authority initialization rejected; never reset existing history')
        print(json.dumps({'status':'qualification-authority-initialized','bundle_sha256':bundle_hash}),flush=True)
        for model in budget.MODELS:
            packet=controller.inspector.calibration_packet(model)
            try:
                report=controller.execute(packet,model=model,case='calibration',turn=1)
            except Exception:
                print(json.dumps({'status':'qualification-held','model':model,
                    'controller_reserved_attempts':ledger.summary()['reserved_calls'],
                    'actual_sends_not_claimed':True,'automatic_retries':0,
                    'recovery_required_before_any_new_send':True}),flush=True)
                raise ValueError('Qualification held; inspect authoritative journal without inference') from None
            print(json.dumps({'status':'qualification-completed','report':report,
                'ledger':ledger.summary(),'daily_token_remainder_verified':False},sort_keys=True),flush=True)
        print(json.dumps({'status':'both-qualification-calls-validated','reserved_calls':ledger.summary()['reserved_calls'],
            'daily_token_remainder_verified':False,'contest_started':False}),flush=True)

if __name__=='__main__':
    try:run()
    except Exception:
        print('{"status":"qualification-stopped","automatic_retries":0,"key_exported":false}',flush=True)
        raise SystemExit(1)
