"""Passive observation of existing common-engine journals; never recovery.

Only identifiers, states and expiry are read. Source, patches, customer/site
identity, approvals and backup contents are neither read nor returned. No model,
network, schema initialization, state repair or incident auto-clear exists here.
"""
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import time

from operations_alerting import opaque

MAX_INVENTORY=1000
MAX_PLANS=10000
COMMON_COLUMNS={'plan_id','actor','session_digest','payload','expires_at','state',
                'approval_digest','approval_metadata','result'}
STATES={'proposed','approved','preparing_backup','applying','applied','rolled_back',
        'aborted_before_apply','conflict','outcome_unknown','rollback_conflict','rollback_unverified','backup_unverified'}


def repair_inventory(root):
    """Fixed supported layouts with a global directory-entry budget.

    No recursive glob: even millions of empty/symlinked directories exhaust the
    bounded inventory rather than allowing an unbounded collector traversal.
    The caller validates journal schemas instead of trusting layout labels.
    """
    root=Path(root);budget=[0];found=[]
    def children(parent):
        if not parent.exists():return []
        if parent.is_symlink() or not parent.is_dir():raise ValueError('Unsafe evidence hierarchy')
        result=[]
        with os.scandir(parent) as entries:
            for entry in entries:
                budget[0]+=1
                if budget[0]>MAX_INVENTORY:raise ValueError('Bounded source inventory exceeded')
                if entry.is_symlink():raise ValueError('Unsafe evidence hierarchy')
                if entry.is_dir(follow_symlinks=False):result.append(Path(entry.path))
        return result
    def journal(directory):
        path=directory/'repairs.sqlite'
        if path.is_symlink():raise ValueError('Unsafe repair evidence')
        if path.exists():found.append(path)
    sites=root/'sites'
    # Historical two-level layout, plus current CustomerSites._workspace layout.
    for owner in children(sites):
        if owner.name=='customers':
            for customer in children(owner):
                for site in children(customer/'sites'):journal(site)
        else:
            for site in children(owner):journal(site)
    for laboratory in children(root/'common-autofix'):journal(laboratory)
    if len(found)>MAX_INVENTORY:raise ValueError('Bounded source inventory exceeded')
    return sorted(set(found))


def common_rows(path):
    """Read a private schema-checked existing database without initialization."""
    path=Path(path).absolute()
    if any(part.is_symlink() for part in (path,*path.parents)):
        raise ValueError('Private repair evidence required')
    info=path.lstat();parent=path.parent.stat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_mode&0o077
            or info.st_size>64*1024**2 or not stat.S_ISDIR(parent.st_mode) or parent.st_mode&0o077):
        raise ValueError('Private bounded repair evidence required')
    deadline=time.monotonic()+2
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)
    try:
        db.execute('PRAGMA query_only=ON')
        db.set_progress_handler(lambda:1 if time.monotonic()>deadline else 0,1000)
        columns={row[1] for row in db.execute('PRAGMA table_info(common_repair_plans)')}
        if columns!=COMMON_COLUMNS:raise ValueError('Common journal schema unavailable')
        rows=db.execute('SELECT plan_id,state,expires_at FROM common_repair_plans LIMIT ?',
                        (MAX_PLANS+1,)).fetchall()
        if len(rows)>MAX_PLANS:raise ValueError('Bounded repair inventory exceeded')
        for plan,state,expiry in rows:
            if (type(plan) is not str or not re.fullmatch('[0-9a-f]{32}',plan)
                    or state not in STATES or type(expiry) not in (int,float)
                    or not math.isfinite(expiry) or not 0<=expiry<1e12):
                raise ValueError('Invalid common journal evidence')
        return rows
    finally:db.close()


def collect_common(path,journal,*,now,stale_grace=600):
    if (type(now) not in (int,float) or not math.isfinite(now) or not 0<=now<1e12
            or type(stale_grace) is not int or not 0<=stale_grace<=3600):
        raise ValueError('Bounded observer time required')
    identity=opaque('common-journal',str(Path(path).absolute()))
    try:rows=common_rows(path)
    except Exception:
        journal.fail('observer',opaque('common-journal-unavailable',identity),now)
        raise ValueError('Independent AutoFix observation held') from None
    for plan,state,expiry in rows:
        kind=None
        if state in ('rollback_conflict','rollback_unverified'):kind='rollback'
        elif state=='backup_unverified':kind='backup'
        elif state=='outcome_unknown':kind='autofix'
        elif state in ('preparing_backup','applying') and now>expiry+stale_grace:kind='autofix'
        if kind:
            journal.fail(kind,opaque('common-repair',identity,plan,kind),min(now,expiry))
        # Passive success, matching content or heartbeat cannot clear a held write.
    return {'common_sources_read':1,'common_plans_observed':len(rows)}
