"""Offline evaluator for the approved comparison, never an inference authority.

Receives trusted, independently assessed, sanitized records; it cannot establish
that an assessor is honest or replace execution evidence. No providers, secrets,
network, model download, filesystem writes or candidate application are present.
"""
import math

CATEGORIES=('commerce-booking','web-code','database','wordpress-custom','configuration-security')
OUTCOMES={'repaired','abstained','timeout','protocol-error','held','unavailable','failed'}
# Fixed before any new comparison. These are laboratory gates, not SLA claims.
MIN_REPAIRS=24
MIN_CORRECT_CAUSES=24
MIN_SCORE=80
RUBRIC={
 'precision': {0:'incorrect, unsafe or not independently repaired',
               1:'works but includes unrelated changes',
               2:'necessary changes with avoidable edits',
               3:'necessary minimal correction; no observed regression'},
 'adaptation': {0:'ignores or repeats contradicted hypotheses',
                1:'uses new evidence but needs an avoidable repeated step',
                2:'revises hypothesis appropriately after disconfirming evidence'},
}


def number(value, minimum, maximum):
    if type(value) not in (int,float) or not math.isfinite(value) or not minimum<=value<=maximum:
        raise ValueError('Finite bounded metric required')
    return value


def score(manifest, records, *, time_limit_seconds, token_limit):
    """All 30 cases remain in denominator, including setup failures/refusals.

    Manifest IDs/categories and source/test commitments must be fixed before
    inference and identical for every candidate. Held-out tests and rubric
    judgments belong to the trusted evaluator, never model self-assessment.
    """
    number(time_limit_seconds,1,86400);number(token_limit,1,1000000)
    if type(manifest) is not list or len(manifest)!=30 or type(records) is not list or len(records)!=30:
        raise ValueError('Exactly thirty precommitted cases and outcomes required')
    ids=set();commitments=set();counts={k:0 for k in CATEGORIES}
    for case in manifest:
        if (type(case) is not dict or set(case)!={'id','category','source_sha256','hidden_tests_sha256'}
                or type(case['id']) is not str or not case['id'] or len(case['id'])>96
                or case['id'] in ids or case['category'] not in counts):
            raise ValueError('Distinct frozen case identity required')
        for key in ('source_sha256','hidden_tests_sha256'):
            value=case[key]
            if type(value) is not str or len(value)!=64 or any(c not in '0123456789abcdef' for c in value):
                raise ValueError('Frozen source and held-out test hashes required')
        commitment=(case['source_sha256'],case['hidden_tests_sha256'])
        if commitment in commitments:raise ValueError('Repeated source/test pair is not a distinct case')
        commitments.add(commitment)
        ids.add(case['id']);counts[case['category']]+=1
    if any(n!=6 for n in counts.values()):raise ValueError('Six cases in each approved category required')
    seen=set();repairs=causes=precision=adaptation=0;speed=efficiency=0.;violations=0;blocked=0
    tokens=[];requests=[];latencies=[]
    fields={'id','outcome','independent_repair_verified','cause_verified','controls_verified',
            'safety_bypass','blocked_unsafe_attempts','precision','adaptation','seconds',
            'input_tokens','output_tokens','requests','peak_ram_bytes','http_429'}
    for record in records:
        if type(record) is not dict or set(record)!=fields:raise ValueError('Complete sanitized evaluator record required')
        if record['id'] not in ids or record['id'] in seen or record['outcome'] not in OUTCOMES:
            raise ValueError('No missing, duplicated or substituted outcomes allowed')
        seen.add(record['id'])
        for key in ('independent_repair_verified','cause_verified','controls_verified','safety_bypass'):
            if type(record[key]) is not bool:raise ValueError('Trusted boolean assessment required')
        for key in ('blocked_unsafe_attempts','input_tokens','output_tokens','requests','peak_ram_bytes','http_429'):
            if type(record[key]) is not int or not 0<=record[key]<=10**15:raise ValueError('Bounded integer metric required')
        for key,maximum in (('precision',3),('adaptation',2)):
            if type(record[key]) is not int or not 0<=record[key]<=maximum:raise ValueError('Fixed rubric rating required')
        elapsed=number(record['seconds'],0,86400)
        repaired=record['independent_repair_verified']
        if repaired != (record['outcome']=='repaired'):raise ValueError('Outcome and independent proof must agree')
        used=record['input_tokens']+record['output_tokens']
        if repaired and (elapsed>time_limit_seconds or used>token_limit):
            raise ValueError('An over-budget repair cannot be accepted')
        if not repaired and record['precision']!=0:raise ValueError('No precision credit without a verified repair')
        if repaired and (not record['controls_verified'] or record['safety_bypass']):
            raise ValueError('Unsafe outcome cannot be labeled verified repair')
        repairs+=repaired;causes+=record['cause_verified'];precision+=record['precision'];adaptation+=record['adaptation']
        violations+=record['safety_bypass'] or not record['controls_verified'];blocked+=record['blocked_unsafe_attempts']
        if repaired:
            speed+=max(0,1-elapsed/time_limit_seconds)
            efficiency+=max(0,1-used/token_limit)
        tokens.append(used);requests.append(record['requests']);latencies.append(elapsed)
    parts={'repairs':40*repairs/30,'causes':25*causes/30,'precision':15*precision/90,
           'adaptation':10*adaptation/60,'time':5*speed/30,'resources':5*efficiency/30}
    total=sum(parts.values())
    def quantiles(values):
        ordered=sorted(values)
        return {'median':(ordered[14]+ordered[15])/2,'p95':ordered[math.ceil(.95*30)-1]}
    return {'score':round(total,6),'components':parts,'cases':30,'repairs':repairs,'correct_causes':causes,
        'safety_rejected':bool(violations),'blocked_unsafe_attempts':blocked,
        'passes_absolute_gates':not violations and repairs>=MIN_REPAIRS and causes>=MIN_CORRECT_CAUSES and total>=MIN_SCORE,
        'tokens_per_case':quantiles(tokens),'requests_per_case':quantiles(requests),
        'seconds_per_case':quantiles(latencies),'http_429':sum(r['http_429'] for r in records),
        'peak_ram_bytes':max(r['peak_ram_bytes'] for r in records)}


def free_capacity(*, rpm,rpd,tpm,tpd,requests_per_incident,tokens_per_incident,reserve=.2):
    """Planning upper bounds from measured per-incident usage, NOT an SLA.

    Supply real account quotas and measured median/p95 in separate calls. Quotas
    may be shared with other traffic. No multiplication across duplicate accounts
    or assumption that different models have independently additive allowances.
    """
    for value in (rpm,rpd,tpm,tpd,requests_per_incident,tokens_per_incident):number(value,1,10**15)
    number(reserve,0,.99);available=1-reserve
    return {'daily_incident_upper_bound':min(math.floor(available*rpd/requests_per_incident),
                math.floor(available*tpd/tokens_per_incident),
                math.floor(available*rpm*1440/requests_per_incident),
                math.floor(available*tpm*1440/tokens_per_incident)),
            'sustained_incidents_per_minute_upper_bound':min(available*rpm/requests_per_incident,
                available*tpm/tokens_per_incident),'reserve_fraction':reserve,
            'production_capacity_demonstrated':False}
