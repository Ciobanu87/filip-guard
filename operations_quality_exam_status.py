"""Read existing exam rows/diagnostics only. No Groq/key/provider capability."""
import json
import shlex
import inspect
from advisor_diagnostics import sanitize_contract_diagnostic
from operations_oracle_ssh_probe import run_pinned_command

SOURCE=r'''
import json,sqlite3,hashlib
db=sqlite3.connect('file:/srv/filip-guard/state/ai-comparison-20261129.sqlite?mode=ro',uri=True)
db.execute('PRAGMA query_only=ON')
ids=('q009-editorial-queue-v1','q009-exhibit-cues-v1','q009-thumbnail-crop-v1')
rows=db.execute('SELECT model,case_id,turn,digest,state,input_tokens,output_tokens,response_digest FROM calls WHERE case_id IN (?,?,?) ORDER BY case_id,turn',ids).fetchall()
result={'status':'quality-009-authority-read-only','authority_calls':db.execute('SELECT count(*) FROM calls').fetchone()[0],
        'exam_reserved_attempts':len(rows),'inference_calls_this_operation':0,'groq_key_reads':0,'exam_rows':[], 'verdicts':[]}
tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
result['v2_preparation_present']='quality009_v2_preparation' in tables
result['v2_verdict_table_present']='quality009_v2_verdicts' in tables
for model,case,turn,request_digest,state,inp,out,response in rows:
 item={'model':model,'case_id':case,'turn':turn,'state':state,'input_tokens':inp,'output_tokens':out,'response_sha256':response}
 if 'failure_diagnostics' in tables:
  diag=db.execute('SELECT body,body_digest,request_digest FROM failure_diagnostics WHERE model=? AND case_id=? AND turn=?',(model,case,turn)).fetchone()
  if diag:
   body,digest,bound=diag
   if len(body)>4096 or hashlib.sha256(body.encode()).hexdigest()!=digest or bound!=request_digest:raise ValueError('Diagnostic binding rejected')
   data=json.loads(body);safe={}
   if data.get('stage') in ('connect','send','read','http','json','provider','selection','deadline','input','unknown'):safe['stage']=data['stage']
   if data.get('code') in ('timeout','connection_failed','tls_failed','dns_failed','network_failed','invalid_http','http_error','invalid_json','response_rejected','key_unavailable','key_access_timeout','key_access_denied','key_not_found','key_invalid','key_closed','input_bound','schema_shape','model_identity','completion_incomplete','unsafe_message','usage_rejected','unknown'):safe['code']=data['code']
   if type(data.get('http_status')) is int and 100<=data['http_status']<=599:safe['http_status']=data['http_status']
   if data.get('provider_code') in ('json_validate_failed','invalid_api_key','rate_limit_exceeded','model_not_found','context_length_exceeded','invalid_json_schema','invalid_request_error','model_permission_blocked_org','model_permission_blocked_project'):safe['provider_code']=data['provider_code']
   if data.get('provider_type') in ('invalid_request_error','authentication_error','rate_limit_error','server_error','tokens','permissions_error'):safe['provider_type']=data['provider_type']
   for key in ('retry_after_seconds','tokens_per_minute_limit','tokens_per_minute_remaining','requests_per_day_limit','requests_per_day_remaining','tokens_per_minute_reset_seconds','requests_per_day_reset_seconds'):
    value=data.get(key)
    if type(value) in (int,float) and 0<=value<=10**10:safe[key]=value
   contract=sanitize_contract_diagnostic(data.get('contract_diagnostic'))
   if contract and contract.get('request_sha256')==request_digest:safe['contract_diagnostic']=contract
   item['diagnostic']=safe
 item['durable_receipt_present']=bool(db.execute('SELECT 1 FROM response_store WHERE model=? AND case_id=? AND turn=?',(model,case,turn)).fetchone())
 result['exam_rows'].append(item)
if 'quality009_verdicts' in tables:
 result['verdicts']=[{'case_id':c,'candidate_sha256':d,'accepted':v==1} for c,d,v in db.execute('SELECT case_id,candidate_sha256,accepted FROM quality009_verdicts')]
print(json.dumps(result,sort_keys=True));db.close()
'''

# Transfer only this pure allowlist function, not any provider/key module.
SOURCE=inspect.getsource(sanitize_contract_diagnostic)+'\n'+SOURCE

if __name__=='__main__':
    result=json.loads(run_pinned_command('sudo -n -- /usr/bin/python3 -I -B -c '+shlex.quote(SOURCE)))
    if result.get('inference_calls_this_operation')!=0 or result.get('groq_key_reads')!=0:raise ValueError('Read-only evidence required')
    print('FG_QUALITY_AUTHORITY_STATUS='+json.dumps(result,sort_keys=True,separators=(',',':')))
