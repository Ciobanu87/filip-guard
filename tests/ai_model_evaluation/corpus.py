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

    The trusted counter must account for the exact model's chat template AND
    strict response schema. No heuristic/default counter is accepted. A test
    callback proves boundaries only, not that live token accounting is solved.
    """
    from code_investigator import SYSTEM,SCHEMA
    if model not in ('openai/gpt-oss-120b','openai/gpt-oss-20b') or not callable(count_tokens):
        raise ValueError('Approved candidate and trusted token counter required')
    envelope=investigator_envelope(case_id)
    payload={'model':model,'messages':[{'role':'system','content':SYSTEM},
        {'role':'user','content':json.dumps(envelope['request'],sort_keys=True,ensure_ascii=False,separators=(',',':'))}],
        'stream':False,'temperature':0,'reasoning_effort':'high','reasoning_format':'hidden',
        'max_completion_tokens':4096,'response_format':{'type':'json_schema','json_schema':{
            'name':'filip_guard_code_investigation','strict':True,'schema':copy.deepcopy(SCHEMA)}}}
    encoded=json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
    if len(encoded)>32768:raise ValueError('Bounded packet required')
    tokens=count_tokens(copy.deepcopy(payload))
    if type(tokens) is not int or not 0<tokens<=3000:raise ValueError('Counted full input exceeds fixed budget')
    return {'body':encoded,'request_sha256':sha256(encoded).hexdigest(),
        'investigation_sha256':envelope['request_sha256'],'input_tokens':tokens,
        'reserved_tokens':7096,'network_authority':False}


if __name__=='__main__':
    result=verify_baselines(require_all_runtimes='--require-all-runtimes' in sys.argv)
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(0 if result['valid'] else 1)
