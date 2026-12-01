"""Allowlisted private systemd event, with no customer text or credentials."""
import hashlib
import json
import os


def record(kind,state,reference='provider'):
    if os.environ.get('FG_OPERATOR_EVENTS')!='1':return
    route = kind == 'ai-route' and state in ('primary','reserve','unavailable') and reference == 'autofix-model-router-v1'
    if not route and (kind not in ('autofix','rollback','ai','backup') or state not in ('failed','verified')):
        raise ValueError('Unsupported operator event')
    # stderr/stdout are captured by systemd; no new customer-state database.
    event=json.dumps({'fg_operator_event':1,'kind':kind,'state':state,
        'reference':hashlib.sha256(str(reference).encode()).hexdigest()},separators=(',',':'))
    try:
        print(event,flush=True);return True
    except (OSError,ValueError):
        # Preserve the original operation error; try the same trusted journal's
        # stderr channel, never an exception/customer string or a new database.
        try:os.write(2,(event+'\n').encode());return True
        except OSError:return False
