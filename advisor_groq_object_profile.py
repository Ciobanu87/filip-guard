"""Offline-only alternate wire profile; no transport, credentials or live grant.

The existing strict serializer is the default. Object mode requires an explicit
local opt-in and is deliberately absent from the pinned live comparison bundle.
A contract-valid synthetic response is never a durable/authenticated AI receipt,
execution approval, independent verdict, quota admission or repair permission.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from advisor_groq import comparison_body
from advisor_provider import strict_json
from code_investigator import SCHEMA, InvestigationHeld, validate_response

STRICT='documented-v2'
OBJECT='documented-object-v3'
RESERVED_INPUT_TOKENS=3000
OUTPUT_TOKEN_CAP=4096
RESERVED_TOKENS=7096


def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def object_instruction():
    # Full existing schema is explicit in the prompt because json_object sends
    # no provider schema. Local validation remains the actual trust boundary.
    return ('\nReturn exactly one JSON object, without Markdown or surrounding prose. '
        'It must satisfy this JSON Schema, including all required fields and bounds. '
        'The schema grants no permission to execute or write:\n'+canonical(SCHEMA))


@dataclass(frozen=True)
class OfflinePacket:
    profile: str
    model: str
    body: bytes
    request_sha256: str
    body_sha256: str
    profile_sha256: str


def prepare_profile(request,model='openai/gpt-oss-120b',*,profile=STRICT,offline_object_enabled=False):
    """Pure serialization. No automatic alternative, even after strict failure."""
    if profile not in (STRICT,OBJECT):raise InvestigationHeld('Unknown offline wire profile')
    if profile==OBJECT and offline_object_enabled is not True:
        raise InvestigationHeld('JSON Object profile disabled by default')
    body,request_digest=comparison_body(request,model,profile=STRICT)
    if profile==OBJECT:
        payload=strict_json(body.decode('utf-8'))
        payload['response_format']={'type':'json_object'}
        payload['messages'][0]['content']+=object_instruction()
        body=canonical(payload).encode('utf-8')
    if len(body)>32768:raise InvestigationHeld('Offline wire byte bound exceeded')
    body_digest=sha256(body).hexdigest()
    pin=sha256(canonical({'profile':profile,'model':model,'body_sha256':body_digest,
        'request_sha256':request_digest,'local_schema_sha256':sha256(canonical(SCHEMA).encode()).hexdigest(),
        'reserved_tokens':RESERVED_TOKENS,'live_enabled':False}).encode()).hexdigest()
    return OfflinePacket(profile,model,body,request_digest,body_digest,pin)


def validate_chat_metadata(result):
    """Pinned single-text completion, with typed known optional Groq metadata."""
    import math
    import re
    top={'object','model','choices','usage','id','created','system_fingerprint','service_tier','x_groq'}
    if type(result) is not dict or set(result)-top or result.get('object')!='chat.completion':raise ValueError()
    def text(value,limit):
        if type(value) is not str or not 0<len(value)<=limit or not re.fullmatch(r'[A-Za-z0-9._:/-]+',value):raise ValueError()
    if 'id' in result:text(result['id'],200)
    if 'created' in result and (type(result['created']) is not int or not 0<=result['created']<=10**11):raise ValueError()
    if result.get('system_fingerprint') is not None:text(result['system_fingerprint'],256)
    if result.get('service_tier') not in (None,'auto','on_demand','flex','performance','default'):raise ValueError()
    if 'x_groq' in result:
        extra=result['x_groq']
        if type(extra) is not dict or set(extra)-{'id','seed'}:raise ValueError()
        if 'id' in extra:text(extra['id'],200)
        if 'seed' in extra and (type(extra['seed']) is not int or not 0<=extra['seed']<2**64):raise ValueError()
    choices=result.get('choices')
    if type(choices) is not list or len(choices)!=1 or type(choices[0]) is not dict:raise ValueError()
    choice=choices[0]
    if (set(choice)-{'index','message','finish_reason','logprobs'}
            or type(choice.get('index')) is not int or choice['index']!=0
            or choice.get('logprobs') is not None):raise ValueError()
    message=choice.get('message')
    if (type(message) is not dict or set(message)-{'role','content','tool_calls','function_call','refusal','reasoning','audio','annotations'}
            or any(message.get(k) is not None for k in ('tool_calls','function_call','refusal','reasoning','audio'))
            or ('annotations' in message and message['annotations'] not in (None,[]))):raise ValueError()
    usage=result.get('usage')
    allowed={'prompt_tokens','completion_tokens','total_tokens','prompt_tokens_details','completion_tokens_details',
        'queue_time','prompt_time','completion_time','total_time'}
    if type(usage) is not dict or set(usage)-allowed:raise ValueError()
    for key in ('queue_time','prompt_time','completion_time','total_time'):
        if key in usage and (type(usage[key]) not in (int,float) or not math.isfinite(usage[key]) or not 0<=usage[key]<=3600):raise ValueError()
    for key,total,fields in (('prompt_tokens_details','prompt_tokens',{'cached_tokens'}),
            ('completion_tokens_details','completion_tokens',{'reasoning_tokens','accepted_prediction_tokens','rejected_prediction_tokens'})):
        if key in usage:
            details=usage[key]
            if type(details) is not dict or set(details)-fields:raise ValueError()
            for value in details.values():
                if type(value) is not int or type(usage.get(total)) is not int or not 0<=value<=usage[total]:raise ValueError()


def review_offline_response(request,packet,raw,*,offline_object_enabled=False):
    """Same strict parser and semantic validator for both offline wire modes.

    raw is a simulated bounded UTF-8 chat-completion envelope, not a network
    response. No JSON salvage, retry, fallback, accounting write or execution.
    """
    if (type(packet) is not OfflinePacket or type(packet.body) is not bytes
            or len(packet.body)>32768):raise InvestigationHeld('Bound offline packet required')
    expected=prepare_profile(request,packet.model,profile=packet.profile,
        offline_object_enabled=offline_object_enabled)
    if packet!=expected:raise InvestigationHeld('Offline profile/snapshot binding rejected')
    if type(raw) is not bytes or not 0<len(raw)<=65536:
        raise InvestigationHeld('Bounded offline response bytes required')
    try:
        result=strict_json(raw.decode('utf-8'))
        validate_chat_metadata(result)
        if type(result) is not dict or 'error' in result or result.get('model')!=packet.model:
            raise ValueError()
        usage=result.get('usage');choices=result.get('choices')
        if (type(usage) is not dict
                or any(type(usage.get(k)) is not int for k in ('prompt_tokens','completion_tokens','total_tokens'))
                or not 0<usage['prompt_tokens']<=RESERVED_INPUT_TOKENS
                or not 0<usage['completion_tokens']<=OUTPUT_TOKEN_CAP
                or usage['total_tokens']!=usage['prompt_tokens']+usage['completion_tokens']):raise ValueError()
        details=usage.get('completion_tokens_details',{})
        if type(details) is not dict:raise ValueError()
        reasoning=details.get('reasoning_tokens')
        if reasoning is not None and (type(reasoning) is not int or not 0<=reasoning<=usage['completion_tokens']):raise ValueError()
        if (type(choices) is not list or len(choices)!=1 or type(choices[0]) is not dict
                or choices[0].get('finish_reason')!='stop'):raise ValueError()
        message=choices[0].get('message')
        if (type(message) is not dict or message.get('role')!='assistant'
                or any(message.get(k) is not None for k in ('tool_calls','function_call','refusal'))
                or type(message.get('content')) is not str
                or len(message['content'].encode('utf-8'))>32768):raise ValueError()
        candidate=validate_response(request,strict_json(message['content']),request_sha256=packet.request_sha256)
    except Exception:
        # Never echo provider text, partial JSON, credentials, paths or exceptions.
        raise InvestigationHeld('Offline response contract rejected; no retry or salvage') from None
    return {'status':'offline-contract-validated','profile':packet.profile,
        'body_sha256':packet.body_sha256,'profile_sha256':packet.profile_sha256,
        'request_sha256':packet.request_sha256,'candidate':candidate,
        'usage':{k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens')},
        'usage_source':'synthetic-offline-envelope-not-provider-measurement',
        'reserved_tokens':RESERVED_TOKENS,'durable_provider_receipt':False,
        'writes_authorized':False,'inference_authorized':False,'next_case_authorized':False}
