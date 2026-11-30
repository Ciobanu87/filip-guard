"""Owner-approved additive reconciliation; never clears the inference hold."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import sqlite3
import stat

JOURNAL = '/srv/filip-guard/state/ai-comparison-20261129.sqlite'
MANIFEST = 'faebe528e7cb76f47299eea39492c40dbc5e30f6c19606017a7e8bd4bd6633ec'


def reconcile(path):
    path = Path(path)
    for obj, directory in ((path.parent, True), (path, False)):
        info = obj.lstat()
        if (info.st_uid != os.getuid() or info.st_mode & 0o077
                or not (stat.S_ISDIR(info.st_mode) if directory else
                        stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
            raise ValueError('Unsafe existing private journal')
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=rw', uri=True, timeout=5)
    try:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE')
        if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise ValueError('Journal integrity hold')
        if db.execute('SELECT manifest FROM binding').fetchall() != [(MANIFEST,)]:
            raise ValueError('Corpus binding hold')
        rows = db.execute('SELECT * FROM calls').fetchall()
        if (len(rows) != 1 or rows[0][:3] != ('openai/gpt-oss-120b', 'calibration', 1)
                or rows[0][5:] != ('failed', None, None, None)):
            raise ValueError('Expected exactly one failed unknown-usage attempt')
        if db.execute('SELECT * FROM response_store').fetchall():
            raise ValueError('Retained response requires recovery instead')
        db.execute('SELECT model,case_id,turn,request_digest,body,body_digest FROM failure_diagnostics LIMIT 0')
        anchor = hashlib.sha256(json.dumps(rows, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        # Separate audit evidence, never a replacement state, usage value or ACK.
        db.execute('CREATE TABLE IF NOT EXISTS failure_reconciliation_audit '
                   '(history_sha256 TEXT PRIMARY KEY, evidence TEXT NOT NULL)')
        evidence = json.dumps({'attempts_consumed': 1, 'attempts_refunded': 0,
            'reserved_tokens_retained': 7096, 'provider_usage_known': False,
            'historical_cause_known': False, 'inference_hold_preserved': True,
            'qualification_success': False, 'owner_approved': True}, sort_keys=True)
        old = db.execute('SELECT history_sha256,evidence FROM failure_reconciliation_audit').fetchall()
        if old and old != [(anchor, evidence)]:
            raise ValueError('Conflicting reconciliation evidence')
        if not old:
            db.execute('INSERT INTO failure_reconciliation_audit VALUES (?,?)', (anchor, evidence))
        if db.execute('SELECT * FROM calls').fetchall() != rows:
            raise ValueError('History changed')
        db.commit()
        return {'status': 'failure-reconciled-conservatively', 'preserved_attempts': 1,
                'maximum_attempts': 182, 'new_ai_calls': 0, 'contest_held': True,
                'provider_usage_known': False, 'reserved_tokens_retained': 7096}
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == '__main__':
    try:
        os.umask(0o077)
        if os.geteuid() != 0:
            raise ValueError('Fixed sudo launcher required')
        user = pwd.getpwnam('filipguard')
        if user.pw_uid <= 0 or user.pw_gid <= 0:
            raise ValueError('Non-root journal owner required')
        os.setgroups([])
        os.setgid(user.pw_gid)
        os.setuid(user.pw_uid)
        print(json.dumps(reconcile(JOURNAL), sort_keys=True))
    except Exception:
        print('{"status":"reconciliation-held","new_ai_calls":0}')
        raise SystemExit(1)
