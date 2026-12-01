"""Final existing-results statistics only; no provider/key import or inference."""
import json
import shlex
from operations_oracle_ssh_probe import run_pinned_command

SOURCE=r'''
import json,sqlite3,math,re
db=sqlite3.connect('file:/srv/filip-guard/state/ai-comparison-20261129.sqlite?mode=ro',uri=True)
db.execute('PRAGMA query_only=ON')
rows=db.execute('SELECT model,case_id,turn,state,input_tokens,output_tokens FROM calls').fetchall()
if len(rows)!=11:raise ValueError('Exactly eleven preserved attempts required')
result={'status':'closed-contest-existing-statistics','attempts':11,'real_ai_calls':0,'key_reads':0,'models':{},'responses':[]}
for model in ('openai/gpt-oss-120b','openai/gpt-oss-20b'):
    selected=[r for r in rows if r[0]==model];known=[r for r in selected if type(r[4]) is int and type(r[5]) is int]
    result['models'][model.rsplit('/',1)[1]]={'attempts':len(selected),'known_usage_calls':len(known),
        'unknown_usage_calls':len(selected)-len(known),'prompt_tokens':sum(r[4] for r in known),
        'completion_tokens':sum(r[5] for r in known),'known_total_tokens':sum(r[4]+r[5] for r in known),
        'unknown_conservative_reserved_tokens':7096*(len(selected)-len(known))}
for model,case,turn,body in db.execute('SELECT model,case_id,turn,body FROM response_store ORDER BY case_id,model,turn'):
    data=json.loads(body);usage=data.get('usage',{});metrics=data.get('execution_metrics',{})
    p=usage.get('prompt_tokens');c=usage.get('completion_tokens');total=usage.get('total_tokens')
    if any(type(v) is not int or v<0 for v in (p,c,total)) or total!=p+c:raise ValueError('Stored usage rejected')
    elapsed=metrics.get('transport_round_trip_seconds');reasoning=data.get('reasoning_tokens')
    if type(elapsed) not in (int,float) or not math.isfinite(elapsed) or not 0<=elapsed<=61:elapsed=None
    if type(reasoning) is not int or not 0<=reasoning<=c:reasoning=None
    result['responses'].append([model.rsplit('/',1)[1],case,turn,p,c,total,reasoning,elapsed])
    if (model,case,turn)==('openai/gpt-oss-20b','database-1',1):
        candidate=data.get('candidate') or {};hypotheses=candidate.get('hypotheses',[]);patches=candidate.get('patches',[])
        summaries=' '.join(h.get('summary','') for h in hypotheses).lower()
        code=' '.join(p.get('replacement','') for p in patches)
        status=candidate.get('status')
        result['20b_database_first_turn']={'status':status if status in ('needs_probe','proposed_patch','abstain') else 'unknown',
            'hypotheses_count':len(hypotheses),'patch_count':len(patches),
            'requested_probes':[p for p in candidate.get('requested_probes',[]) if p in ('inspect-boundary','reproduce')],
            'duplicate_join_diagnosis_terms_present':any(w in summaries for w in ('duplicate','double','multipli','join')),
            'uses_exists':bool(re.search(r'\bEXISTS\b',code,re.I)),
            'uses_sum_distinct':bool(re.search(r'SUM\s*\(\s*DISTINCT',code,re.I))}
print(json.dumps(result,separators=(',',':')))
db.close()
'''

if __name__=='__main__':
    compile(SOURCE,'<closed-contest-read-only-statistics>','exec')
    data=json.loads(run_pinned_command('sudo -n -- /usr/bin/python3 -I -B -c '+shlex.quote(SOURCE)))
    if data['attempts']!=11 or data['real_ai_calls']!=0 or data['key_reads']!=0:
        raise ValueError('Existing results only; never inference')
    print(json.dumps(data,sort_keys=True))
