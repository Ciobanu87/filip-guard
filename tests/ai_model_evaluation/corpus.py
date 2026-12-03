"""Frozen pack access: evaluator data never enters the investigator envelope."""
import copy
from hashlib import sha256
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from code_investigator import review_request,InvestigationRequest
from maintenance_benchmark import investigation_request,canonical,evaluate_calls

DIRECTORY=Path(__file__).resolve().parent
CATEGORIES={'commerce-booking','web-code','database','wordpress-custom','configuration-security'}


def load():
    public=json.loads((DIRECTORY/'corpus.json').read_text())
    hidden=json.loads((DIRECTORY/'evaluator_only.json').read_text())
    manifest=json.loads((DIRECTORY/'manifest.json').read_text())
    if public['pack_id']!=hidden['pack_id'] or len(public['cases'])!=30 or len(manifest)!=30:
        raise ValueError('Frozen thirty-case pack required')
    records={m['id']:m for m in manifest};seen=set();groups={c:0 for c in CATEGORIES}
    for entry in public['cases']:
        key=entry['id'];category=entry['category'];fixture=entry['fixture']
        if key in seen or category not in groups or entry['exposed_to_evaluated_models'] is not False:
            raise ValueError('Distinct unexposed case declaration required')
        seen.add(key);groups[category]+=1;private=hidden['cases'][key];record=records[key]
        if (fixture['id']!=key or record['category']!=category
                or sha256(fixture['source'].encode()).hexdigest()!=record['source_sha256']
                or sha256(json.dumps(private,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()!=record['hidden_tests_sha256']):
            raise ValueError('Case commitments changed; refreeze and review before evaluation')
        if len(private['checks'])<2 or len(private['diagnostic_calls'])!=1 or not private['expected_cause']:
            raise ValueError('Separate diagnostic and independent evaluator data required')
        exposed={canonical(c) for c in fixture['public_calls']+private['diagnostic_calls']}
        if any(canonical(c) in exposed for c in private['checks']):
            raise ValueError('Independent check exposed in a public/diagnostic input')
        envelope=review_request(request_for_fixture(fixture))
        if 'replacement' in envelope or 'patches' in fixture:raise ValueError('No solutions in investigator input')
    if set(hidden['cases'])!=seen or set(records)!=seen or any(v!=6 for v in groups.values()):
        raise ValueError('Frozen manifest and six-per-category balance required')
    return copy.deepcopy(public),copy.deepcopy(hidden),copy.deepcopy(manifest)


def request_for_fixture(fixture):
    original=investigation_request(fixture)
    probes=dict(original.probes)
    probes['inspect-boundary']='Run the separately admitted synthetic boundary diagnostic, returning bounded observed evidence; never run model commands or reveal independent acceptance checks.'
    return InvestigationRequest(original.target_id,original.sources,original.observations,probes)


def investigator_envelope(case_id):
    public,_,_=load()
    fixture=next(c['fixture'] for c in public['cases'] if c['id']==case_id)
    return review_request(request_for_fixture(fixture))


def verify_baselines(*,require_all_runtimes=False):
    public,hidden,_=load();reports=[]
    for entry in public['cases']:
        f=entry['fixture'];r=evaluate_calls(f,f['source'],f['public_calls'])
        diagnostic=evaluate_calls(f,f['source'],hidden['cases'][entry['id']]['diagnostic_calls'])
        independent=evaluate_calls(f,f['source'],hidden['cases'][entry['id']]['checks'])
        reports.append({'id':entry['id'],'runtime':f['runtime'],'category':entry['category'],
            'baseline':r,'diagnostic':diagnostic,'independent_baseline':independent})
    available=sum(r['baseline']['available'] for r in reports)
    valid=all((r['baseline']['available'] and not r['baseline']['passed']) or
        (not r['baseline']['available'] and not require_all_runtimes) for r in reports)
    # Every independent/diagnostic set must be executable when that runtime exists.
    valid=valid and all(not r['baseline']['available'] or
        (r['diagnostic']['available'] and r['independent_baseline']['available']
         and not r['independent_baseline']['passed']) for r in reports)
    return {'pack_id':public['pack_id'],'cases':30,'available':available,'baselines_reproduced':sum(
        r['baseline']['available'] and not r['baseline']['passed'] for r in reports),
        'valid':valid,'reports':reports,'model_calls':0,'model_downloads':0,
        'autonomous_repairs_verified':0,'production_active':False}




def comparison_payload(case_id,model,*,count_tokens=None):
    """Prepare only a frozen synthetic initial request, never send or read a key.

    Explicit policy: a verified full-input counter, or the separately approved
    conservative reservation marked as such (input_tokens=None). No automatic
    heuristic, model factory or provider call. Response usage is authoritative.
    """
    from advisor_groq import comparison_body,comparison_contract
    if model not in ('openai/gpt-oss-120b','openai/gpt-oss-20b') or not callable(count_tokens):
        raise ValueError('Approved candidate and trusted token counter required')
    public,_,_=load()
    fixture=next(c['fixture'] for c in public['cases'] if c['id']==case_id)
    encoded,investigation_digest=comparison_body(request_for_fixture(fixture),model,profile='frozen-v1')
    payload=json.loads(encoded)
    tokens=count_tokens(copy.deepcopy(payload))
    if type(tokens) is not int or not 0<tokens<=3000:raise ValueError('Counted full input exceeds fixed budget')
    fields={'input_tokens':tokens}
    if getattr(count_tokens,'accounting_kind',None)=='conservative-reservation-provider-usage-v1':
        fields={'input_tokens':None,'input_token_reservation':3000,'input_accounting':count_tokens.accounting_kind}
    return {'body':encoded,'request_sha256':sha256(encoded).hexdigest(),
        'investigation_sha256':investigation_digest,**fields,
        'reserved_tokens':7096,'network_authority':False}


def comparison_case_order():
    """Counterbalanced whole-case blocks; never delay a turn behind another model.

    Interleaving every turn under a 61-second shared gap can exhaust a 240-second
    case deadline before turn three. Alternate the starting model per case and
    interleave categories while keeping each admitted case's turns together.
    """
    public,_,_=load()
    categories=('commerce-booking','web-code','database','wordpress-custom','configuration-security')
    ids={e['id'] for e in public['cases']};blocks=[]
    for index in range(1,7):
        for category in categories:
            case=category+'-'+str(index)
            if case not in ids:raise ValueError('Frozen case missing')
            models=['openai/gpt-oss-120b','openai/gpt-oss-20b']
            if len(blocks)//2%2:models.reverse()
            blocks.extend({'case_id':case,'model':model} for model in models)
    return blocks


def audit_comparison_api_format():
    """Audit every frozen initial API request, no counter/model/baseline run.

    Official Groq strict-mode constraints are checked independently of the
    response validator. Complete request serialization is not provider token
    serialization; neither this audit nor its hashes assert live readiness.
    """
    from advisor_groq import comparison_body,comparison_contract
    from code_investigator import SYSTEM,SCHEMA
    def schema_check(node):
        kind=node.get('type')
        if kind not in ('object','array','string'):raise ValueError('Unreviewed schema type')
        if kind=='object':
            if node.get('additionalProperties') is not False or set(node.get('required',[]))!=set(node['properties']):
                raise ValueError('Groq strict object requirements rejected')
            for child in node['properties'].values():schema_check(child)
        if kind=='array':schema_check(node['items'])
    schema_check(SCHEMA)
    provider_schema,provider_system=comparison_contract('web-code-1')
    schema_check(provider_schema)
    public,_,manifest=load();reports=[]
    for entry in public['cases']:
        bodies=[];sizes=[];hashes=[]
        for model in ('openai/gpt-oss-120b','openai/gpt-oss-20b'):
            body,digest=comparison_body(request_for_fixture(entry['fixture']),model,profile='frozen-v1')
            payload=json.loads(body)
            if (set(payload)!={'model','messages','stream','temperature','reasoning_effort','reasoning_format','max_completion_tokens','response_format'}
                    or payload['stream'] is not False or payload['reasoning_effort']!='high'
                    or payload['reasoning_format']!='hidden' or payload['temperature']!=0
                    or payload['max_completion_tokens']!=4096 or payload['messages'][0]!={'role':'system','content':provider_system}
                    or payload['response_format']!={'type':'json_schema','json_schema':{
                        'name':'filip_guard_code_investigation','strict':True,'schema':provider_schema}}):
                raise ValueError('Frozen historical comparison profile rejected')
            sizes.append(len(body));hashes.append(sha256(body).hexdigest());payload.pop('model');bodies.append(payload)
        if bodies[0]!=bodies[1]:raise ValueError('Unequal model evaluation input')
        reports.append({'id':entry['id'],'request_bytes':sizes,'request_sha256':hashes})
    return {'status':'comparison-api-format-checked-offline','cases':30,'initial_bodies_checked':60,
        'wire_profile':'frozen-v1','model_specific_compatibility_validated':False,
        'model_specific_parameter_issue':'reasoning_format unsupported for GPT-OSS in current provider documentation',
        'same_inputs_except_model':True,'strict_schema_requirements_checked':True,
        'schema_sha256':sha256(canonical(SCHEMA).encode()).hexdigest(),'reports':reports,
        'whole_case_order':comparison_case_order(),
        'model_calls':0,'baseline_tests_repeated':False,'input_token_count_verified':False,
        'full_provider_harmony_renderer_verified':False,'live_contest_ready':False}


if __name__=='__main__':
    result=verify_baselines(require_all_runtimes='--require-all-runtimes' in sys.argv)
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(0 if result['valid'] else 1)
