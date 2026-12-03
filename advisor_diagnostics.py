"""Allowlisted diagnostics only: never exceptions, headers, bodies or user text."""
STAGES={'connect','send','read','http','json','provider','selection','deadline','input','unknown'}
CODES={'timeout','connection_failed','tls_failed','dns_failed','network_failed','invalid_http','http_error',
       'invalid_json','response_rejected','key_unavailable','key_access_timeout','key_access_denied','key_not_found','key_invalid','key_closed','input_bound','schema_shape','finding_count',
       'selection_fields','finding_identity','evidence_binding','focus_priority','priority_downgrade',
       'evidence_missing','draft_unsupported','contract_mismatch','model_identity','completion_incomplete','unsafe_message','usage_rejected','context_contradiction','ok','unknown'}
from advisor_provider import ProviderUnavailable


def sanitize_contract_diagnostic(value):
    """Fixed structural telemetry only: no prompts, values, field names or text."""
    import re
    if type(value) is not dict or type(value.get('version')) is not int or value.get('version') != 1:return {}
    result={'version':1}
    for key in ('request_sha256','schema_sha256','system_sha256'):
        item=value.get(key)
        if type(item) is str and re.fullmatch('[a-f0-9]{64}',item):result[key]=item
    for key in ('strict','include_reasoning','failed_generation_present','schema_matches_subset'):
        if type(value.get(key)) is bool:result[key]=value[key]
    for key,limit in (('max_completion_tokens',131072),('failed_generation_bytes',98304)):
        item=value.get(key)
        if type(item) is int and 0<=item<=limit:result[key]=item
    choices={
        'model':('openai/gpt-oss-120b','openai/gpt-oss-20b','qwen/qwen3.8-27b'),
        'reasoning_effort':('none','low','medium','high'),
        'reasoning_format':('hidden','parsed','raw'),
        'generation_kind':('absent','too_large','unsupported_type','invalid_json','object','array','string','number','boolean','null'),
        'schema_issue':('not_checked','none','budget','schema','type','required','extra','enum','items','length')}
    for key,allowed in choices.items():
        if type(value.get(key)) is str and value[key] in allowed:result[key]=value[key]
    return result


def _schema_issue(value, schema, budget=None, depth=0):
    """Conservative check of our small schema subset, not provider validation."""
    if budget is None:budget=[1024]
    budget[0]-=1
    if budget[0]<0 or depth>20:return 'budget'
    if type(schema) is not dict:return 'schema'
    if set(schema)-{'type','properties','required','additionalProperties','items','enum',
            'minLength','maxLength','minItems','maxItems','description','title'}:return 'schema'
    kind=schema.get('type')
    types={'object':dict,'array':list,'string':str,'boolean':bool,'integer':int,'number':(int,float),'null':type(None)}
    if kind not in types:return 'schema'
    expected=types[kind]
    if (type(value) not in expected if type(expected) is tuple else type(value) is not expected):return 'type'
    if 'enum' in schema and value not in schema['enum']:return 'enum'
    if kind=='object':
        properties=schema.get('properties')
        if type(properties) is not dict:return 'schema'
        if any(k not in value for k in schema.get('required',[])):return 'required'
        if schema.get('additionalProperties') is False and any(k not in properties for k in value):return 'extra'
        for key,item in value.items():
            if key in properties:
                issue=_schema_issue(item,properties[key],budget,depth+1)
                if issue!='none':return issue
    if kind=='array':
        if not schema.get('minItems',0)<=len(value)<=schema.get('maxItems',32768):return 'items'
        for item in value:
            issue=_schema_issue(item,schema.get('items'),budget,depth+1)
            if issue!='none':return issue
    if kind=='string' and not schema.get('minLength',0)<=len(value)<=schema.get('maxLength',32768):return 'length'
    return 'none'


def contract_failure_diagnostic(body, error):
    """Analyze a bounded rejected generation in memory; NEVER retain its bytes.

    No salvage, execution, inferred usage, retry, provider message, headers or
    raw-generation hash. A subset match is not a successful provider response.
    """
    from hashlib import sha256
    import json
    from advisor_provider import strict_json
    result={'version':1,'failed_generation_present':False,'generation_kind':'absent','schema_issue':'not_checked'}
    try:
        payload=strict_json(body.decode('utf-8'))
        if type(payload) is not dict:return sanitize_contract_diagnostic(result)
        fmt=payload.get('response_format',{}).get('json_schema',{})
        schema=fmt.get('schema')
        result.update(request_sha256=sha256(body).hexdigest(),
            schema_sha256=sha256(json.dumps(schema,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest(),
            strict=fmt.get('strict'),model=payload.get('model'),reasoning_effort=payload.get('reasoning_effort'),
            reasoning_format=payload.get('reasoning_format'),include_reasoning=payload.get('include_reasoning'),max_completion_tokens=payload.get('max_completion_tokens'))
        messages=payload.get('messages',[])
        if messages and type(messages[0]) is dict and type(messages[0].get('content')) is str:
            result['system_sha256']=sha256(messages[0]['content'].encode()).hexdigest()
        if type(error) is not dict or 'failed_generation' not in error:return sanitize_contract_diagnostic(result)
        result['failed_generation_present']=True
        generation=error['failed_generation']
        if type(generation) is not str:
            result['generation_kind']='unsupported_type';return sanitize_contract_diagnostic(result)
        if len(generation)>32768:
            result['generation_kind']='too_large';return sanitize_contract_diagnostic(result)
        try:raw=generation.encode('utf-8')
        except UnicodeError:
            result['generation_kind']='invalid_json';return sanitize_contract_diagnostic(result)
        result['failed_generation_bytes']=len(raw)
        if len(raw)>32768:
            result['generation_kind']='too_large';return sanitize_contract_diagnostic(result)
        try:decoded=strict_json(generation)
        except Exception:
            result['generation_kind']='invalid_json';return sanitize_contract_diagnostic(result)
        result['generation_kind']={dict:'object',list:'array',str:'string',int:'number',float:'number',bool:'boolean',type(None):'null'}.get(type(decoded),'unsupported_type')
        issue=_schema_issue(decoded,schema)
        result.update(schema_issue=issue,schema_matches_subset=issue=='none')
    except Exception:
        # Diagnostics must not mask the original HTTP failure, even for hostile
        # nesting, malformed Unicode/schema, or unsupported provider envelopes.
        pass
    return sanitize_contract_diagnostic(result)

class AdvisorFailure(ValueError,ProviderUnavailable):
    def __init__(self,code,stage='selection',*,http_status=None,retry_after=None,provider_code=None,provider_type=None,quota=None,binding_reason=None,contract_diagnostic=None):
        self.diagnostic={'stage':stage if stage in STAGES else 'unknown','code':code if code in CODES else 'unknown'}
        if type(binding_reason) is str and binding_reason in {'evidence_identifier','draft_flag','missing_information_type','missing_information_size','missing_information_value','evidence_scope_or_duplicates'}:
            self.diagnostic['binding_reason']=binding_reason
        if type(http_status) is int and 100<=http_status<=599:self.diagnostic['http_status']=http_status
        if type(retry_after) in (int,float) and 0<=retry_after<=31*86400:self.diagnostic['retry_after_seconds']=retry_after
        provider_codes={'json_validate_failed','invalid_api_key','rate_limit_exceeded','model_not_found','context_length_exceeded','invalid_json_schema','invalid_request_error','model_permission_blocked_org','model_permission_blocked_project'}
        provider_types={'invalid_request_error','authentication_error','rate_limit_error','server_error','tokens','permissions_error'}
        if type(provider_code) is str and provider_code in provider_codes:self.diagnostic['provider_code']=provider_code
        if type(provider_type) is str and provider_type in provider_types:self.diagnostic['provider_type']=provider_type
        safe=sanitize_contract_diagnostic(contract_diagnostic)
        if safe:self.diagnostic['contract_diagnostic']=safe
        if type(quota) is dict:
            allowed={'quota_kind','retry_after_seconds','tokens_per_minute_limit','tokens_per_minute_remaining','requests_per_day_limit','requests_per_day_remaining','tokens_per_minute_reset_seconds','requests_per_day_reset_seconds'}
            for name,value in quota.items():
                if name not in allowed:continue
                if name=='quota_kind' and value in ('unknown','tokens_per_minute','tokens_per_day','requests_per_minute','requests_per_day'):self.diagnostic[name]=value
                elif type(value) in (int,float) and 0<=value<=10**10:self.diagnostic[name]=value
        super().__init__('Advisor request rejected: '+self.diagnostic['code'])

def safe_diagnostic(error):
    from operations_events import record
    record('ai','failed')
    return dict(error.diagnostic) if type(error) is AdvisorFailure else {'stage':'unknown','code':'unknown'}
