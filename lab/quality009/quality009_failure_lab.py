"""Synthetic-only read-only failure metadata prototype. Not a service or CLI.

No SSH, filesystem paths, network, production credentials or deploy hooks.
The HMAC verifier is a lab stand-in, NOT an approved production auth method.
"""
import hashlib
import hmac
import json
import re
import sqlite3
from contextlib import closing

SCOPE = 'lab-quality009-failure-read-only'
SLOT = ('synthetic-model', 'synthetic-case2', 3)
MAX_SNAPSHOT = 262144
STAGES = frozenset('connect send read http json provider selection deadline input unknown'.split())
CODES = frozenset('timeout connection_failed tls_failed dns_failed network_failed invalid_http http_error invalid_json response_rejected key_unavailable key_access_timeout key_access_denied key_not_found key_invalid key_closed input_bound schema_shape finding_count selection_fields finding_identity evidence_binding focus_priority priority_downgrade evidence_missing draft_unsupported contract_mismatch model_identity completion_incomplete unsafe_message usage_rejected context_contradiction ok unknown'.split())
PROVIDER_CODES = frozenset('json_validate_failed invalid_api_key rate_limit_exceeded model_not_found context_length_exceeded invalid_json_schema invalid_request_error model_permission_blocked_org model_permission_blocked_project'.split())
TABLES = {'meta', 'calls', 'failure_diagnostics', 'response_store'}

class Held(Exception):
    """Fixed safe reason only; never raw exception text."""

def require(condition, reason):
    if not condition:
        raise Held(reason)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()

def digest(value):
    return hashlib.sha256(value).hexdigest()

def hex64(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{64}', value) is not None

def strict_object(raw):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            require(key not in out, 'INVALID_DIAGNOSTIC')
            out[key] = value
        return out
    require(type(raw) is str and len(raw.encode()) <= 16384, 'INVALID_DIAGNOSTIC')
    value = json.loads(raw, object_pairs_hook=unique, parse_constant=lambda _: require(False, 'INVALID_DIAGNOSTIC'))
    require(type(value) is dict, 'INVALID_DIAGNOSTIC')
    return value

def _authorize(snapshot, claims, mac, lab_key, now, expected_run, expected_baseline):
    # All arguments carrying trust (key, clock, pins) MUST originate in the
    # trusted test harness, never from an untrusted request body.
    fields = {'scope', 'actor', 'run', 'baseline', 'snapshot_sha256', 'model', 'case_id', 'turn', 'expires'}
    require(type(snapshot) is bytes and 0 < len(snapshot) <= MAX_SNAPSHOT, 'INVALID_SNAPSHOT')
    require(type(lab_key) is bytes and len(lab_key) >= 32 and type(claims) is dict and set(claims) == fields and hex64(mac), 'AUTHORIZATION_REJECTED')
    require(type(now) is int and type(expected_run) is int and expected_run > 0 and hex64(expected_baseline), 'TRUSTED_CONTEXT_REJECTED')
    require(type(claims['expires']) is int and now < claims['expires'] <= now+120, 'AUTHORIZATION_REJECTED')
    require(type(claims['run']) is int and type(claims['turn']) is int, 'AUTHORIZATION_REJECTED')
    require((claims['scope'], claims['actor'], claims['run'], claims['baseline'], claims['model'], claims['case_id'], claims['turn']) == (SCOPE, 'synthetic-operator', expected_run, expected_baseline, *SLOT), 'AUTHORIZATION_REJECTED')
    require(claims['snapshot_sha256'] == digest(snapshot), 'SNAPSHOT_BINDING_REJECTED')
    require(hmac.compare_digest(mac, hmac.new(lab_key, canonical(claims), hashlib.sha256).hexdigest()), 'AUTHORIZATION_REJECTED')

def _select_only(action, arg1, arg2, database, trigger):
    if trigger is None and (action == sqlite3.SQLITE_SELECT or (action == sqlite3.SQLITE_READ and database == 'main' and arg1 in TABLES | {'sqlite_master'})):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY

def _read(snapshot, run, baseline):
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(snapshot)
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        db.set_authorizer(_select_only)
        schema = [row for row in db.execute('SELECT name,type FROM sqlite_master').fetchall() if not row[0].startswith('sqlite_')]
        require(len(schema) == 4 and set(schema) == {(name,'table') for name in TABLES}, 'SCHEMA_REJECTED')
        require(db.execute('SELECT environment,run,baseline FROM meta').fetchall() == [('synthetic-only',run,baseline)], 'SNAPSHOT_IDENTITY_REJECTED')
        rows = db.execute('SELECT request_digest,state,input_tokens,output_tokens,response_digest FROM calls WHERE model=? AND case_id=? AND turn=?', SLOT).fetchall()
        require(len(rows) == 1, 'SLOT_REJECTED')
        req, state, inp, out, resp = rows[0]
        require(hex64(req) and state in ('reserved','failed','received','complete'), 'SLOT_REJECTED')
        diags = db.execute('SELECT request_digest,body,body_digest FROM failure_diagnostics WHERE model=? AND case_id=? AND turn=?', SLOT).fetchall()
        receipts = db.execute('SELECT request_digest,response_digest,body,body_digest FROM response_store WHERE model=? AND case_id=? AND turn=?', SLOT).fetchall()
        require(len(diags) <= 1 and len(receipts) <= 1 and not (diags and receipts), 'EVIDENCE_CONFLICT')
        result = {'schema':'lab-failure-metadata-v1','run':run,'state':state,'diagnostic_present':bool(diags),'receipt_present':bool(receipts),'usage_present':type(inp) is int and type(out) is int and inp >= 0 and out >= 0,'cause_confirmed':False}
        if diags:
            request, body, body_hash = diags[0]
            require(state == 'failed' and request == req and type(body) is str and len(body.encode()) <= 16384 and digest(body.encode()) == body_hash, 'DIAGNOSTIC_INTEGRITY_REJECTED')
            d = strict_object(body)
            stage, code = d.get('stage'), d.get('code')
            result.update(diagnostic_integrity=True,stage=stage if type(stage) is str and stage in STAGES else 'unknown',code=code if type(code) is str and code in CODES else 'unknown')
            if type(d.get('http_status')) is int and 100 <= d['http_status'] <= 599:
                result['http_status'] = d['http_status']
            if type(d.get('provider_code')) is str and d['provider_code'] in PROVIDER_CODES:
                result['provider_code'] = d['provider_code']
        if receipts:
            request, response, body, body_hash = receipts[0]
            require(state in ('received','complete') and request == req and hex64(resp) and response == resp and type(body) is str and len(body.encode()) <= 65536 and digest(body.encode()) == body_hash, 'RECEIPT_INTEGRITY_REJECTED')
            result['receipt_integrity'] = True
        return result

def inspect_synthetic(snapshot, claims, mac, *, lab_key, now, expected_run, expected_baseline):
    """Authorize before reading; return only fixed allowlisted metadata or STOP."""
    try:
        _authorize(snapshot, claims, mac, lab_key, now, expected_run, expected_baseline)
        return _read(snapshot, expected_run, expected_baseline)
    except Held as error:
        return {'status':'STOP','reason':str(error)}
    except Exception:
        return {'status':'STOP','reason':'SNAPSHOT_OR_FORMAT_REJECTED'}
