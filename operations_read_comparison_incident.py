"""Read existing Oracle incident metadata only; never import a provider or key."""
import json
import shlex
from operations_oracle_ssh_probe import run_pinned_command

SOURCE = r'''
import json,sqlite3
db=sqlite3.connect('file:/srv/filip-guard/state/ai-comparison-20261129.sqlite?mode=ro',uri=True)
db.execute('PRAGMA query_only=ON')
count=db.execute('SELECT count(*) FROM calls').fetchone()[0]
row=db.execute("SELECT body FROM failure_diagnostics WHERE model=? AND case_id=? AND turn=1",('openai/gpt-oss-120b','web-code-1')).fetchone()
diagnostic=json.loads(row[0]) if row else {}
# Only fixed non-sensitive enums leave Oracle. No row/body/header/quota export.
codes={'timeout','connection_failed','tls_failed','dns_failed','network_failed','invalid_http','http_error','invalid_json','response_rejected','key_unavailable','input_bound','schema_shape','model_identity','completion_incomplete','unsafe_message','usage_rejected','unknown'}
stages={'connect','send','read','http','json','provider','selection','deadline','input','unknown'}
result={'status':'existing-journal-read-only','attempts':count,'real_ai_calls':0,'key_reads':0,'diagnostic_present':row is not None}
result['code']=diagnostic.get('code') if diagnostic.get('code') in codes else 'unknown'
result['stage']=diagnostic.get('stage') if diagnostic.get('stage') in stages else 'unknown'
state=db.execute('SELECT state FROM calls WHERE model=? AND case_id=? AND turn=1',('openai/gpt-oss-120b','web-code-1')).fetchone()
result['reserved_eighth_state']=state[0] if state and state[0] in ('reserved','received','complete','failed') else 'absent'
print(json.dumps(result,separators=(',',':')))

db.close()
'''

if __name__ == '__main__':
    compile(SOURCE,'<read-only-existing-journal>','exec')
    result=run_pinned_command('sudo -n -- /usr/bin/python3 -I -B -c '+shlex.quote(SOURCE))
    data=json.loads(result)
    if data['attempts'] not in (7,8) or data['real_ai_calls']!=0 or data['key_reads']!=0:
        raise ValueError('Existing seven-or-eight-call incident evidence required')
    print(json.dumps(data,sort_keys=True))
