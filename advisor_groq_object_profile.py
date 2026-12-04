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
