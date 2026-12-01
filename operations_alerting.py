"""Private operator incident latch and bounded Healthchecks-only transport.

No inference, customer notification, WordPress write or backup upload is performed.
No exception, customer identifier, URL token or response body is logged/exported.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

class ObserverDeadlineExceeded(BaseException):
    pass


KINDS={'autofix','rollback','ai','backup','worker','service','observer'}


def private_directory(path):
    path=Path(path)
    if path.is_symlink() or not path.is_dir() or path.stat().st_mode&0o077:raise ValueError('Private operations directory required')
    return path


class Incidents:
    def __init__(self,directory):
        self.path=private_directory(directory)/'incidents.sqlite'
        if self.path.is_symlink():raise ValueError('Unsafe journal')
        old=os.umask(0o077)
        try:
            with self.db() as db:
                db.executescript('''CREATE TABLE IF NOT EXISTS incidents (
                  source TEXT PRIMARY KEY,kind TEXT NOT NULL,observed REAL NOT NULL,
                  active INTEGER NOT NULL,confirmed REAL,evidence TEXT);
                  CREATE TABLE IF NOT EXISTS restarts (unit TEXT,at REAL NOT NULL);
                  CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY,value TEXT);
                  CREATE TABLE IF NOT EXISTS ai_route_events (
                    event_id TEXT PRIMARY KEY,state TEXT NOT NULL,observed REAL NOT NULL,delivered INTEGER NOT NULL);''')
        finally:os.umask(old)
        if self.path.stat().st_mode&0o077:raise ValueError('Unsafe journal permissions')

    def db(self):return sqlite3.connect(self.path,timeout=3)

    def fail(self,kind,source,observed):
        if kind not in KINDS or type(source) is not str or not re.fullmatch('[0-9a-f]{64}',source) or not 0<=observed<1e12:raise ValueError('Invalid incident')
        with self.db() as db:
            db.execute('''INSERT INTO incidents VALUES (?,?,?,1,NULL,NULL)
             ON CONFLICT(source) DO UPDATE SET observed=max(observed,excluded.observed),
             active=CASE WHEN excluded.observed>coalesce(confirmed,-1) THEN 1 ELSE active END''',(source,kind,observed))

    def confirm(self,source,evidence,now):
        if not re.fullmatch('[0-9a-f]{64}',source) or not re.fullmatch('[0-9a-f]{64}',evidence):raise ValueError('Verified evidence digest required')
        with self.db() as db:
            row=db.execute('SELECT observed FROM incidents WHERE source=?',(source,)).fetchone()
            if not row or now<row[0]:raise ValueError('Recovery must follow incident')
            db.execute('UPDATE incidents SET active=0,confirmed=?,evidence=? WHERE source=?',(now,evidence,source))

    def active(self):
        with self.db() as db:return db.execute('SELECT source,kind,observed FROM incidents WHERE active=1 ORDER BY observed,source').fetchall()

    def ai_route(self,state,event_id,observed):
        import math
        if (state not in ('primary','reserve','unavailable') or type(event_id) is not str
                or not re.fullmatch('[0-9a-f]{64}',event_id) or type(observed) not in (int,float)
                or not math.isfinite(observed) or not 0<=observed<1e12):
            raise ValueError('Trusted bounded model route event required')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM ai_route_events WHERE event_id=?',(event_id,)).fetchone():return
            old=db.execute('SELECT state,observed FROM ai_route_events ORDER BY observed DESC,rowid DESC LIMIT 1').fetchone()
            duplicate=old is not None and (old[0]==state or observed<old[1])
            db.execute('INSERT INTO ai_route_events VALUES (?,?,?,?)',(event_id,state,observed,int(duplicate)))

    def reserve_restart(self,unit,now):
        if unit!='filip-guard-worker.service':raise ValueError('Only read-only worker recovery is allowed')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT count(*) FROM restarts WHERE at>?',(now-3600,)).fetchone()[0]>=2:return False
            db.execute('INSERT INTO restarts VALUES (?,?)',(unit,now));return True


def opaque(*parts):return hashlib.sha256('\0'.join(map(str,parts)).encode()).hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def endpoint(value):
    # Exact official ingestion host only; no ports, query strings or redirects.
    if not isinstance(value,str) or not re.fullmatch(r'https://hc-ping\.com/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',value):
        raise ValueError('Private Healthchecks UUID endpoint required')
    return value


def ping(url,failed=False,*,opener=None,sleep=time.sleep):
    url=endpoint(url)+('/fail' if failed else '')
    opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    # Empty payload: no customer details, event identifiers, traces or secrets.
    request=urllib.request.Request(url,data=b'',method='POST',headers={'User-Agent':'FILIP-GUARD-operator-monitor/1'})
    for attempt in range(2):
        try:
            with opener.open(request,timeout=5) as response:
                if response.status!=200 or response.read(32)!=b'OK':raise ValueError('Ingestion not confirmed')
            return True
        except urllib.error.HTTPError as error:
            if error.code not in (429,500,502,503,504):return False
        except (OSError,ValueError):pass
        if attempt==0:sleep(1)
    return False


def model_check_config(config,*,other_urls=()):
    fields={'primary_url','availability_url','free_plan_confirmed','email_channel_confirmed','reminders_disabled'}
    if (type(config) is not dict or set(config)!=fields
            or any(config[key] is not True for key in ('free_plan_confirmed','email_channel_confirmed','reminders_disabled'))):
        raise ValueError('Free independent email checks without reminders must be confirmed')
    urls=(endpoint(config['primary_url']),endpoint(config['availability_url']))
    if len(set(urls+tuple(other_urls)))!=len(urls)+len(other_urls):
        raise ValueError('Model checks must be independent of host and aggregate incidents')
    return urls


def emit_model_routes(journal,config,*,other_urls=(),send=ping):
    with journal.db() as db:
        latest=db.execute('SELECT state FROM ai_route_events ORDER BY observed DESC,rowid DESC LIMIT 1').fetchone()
        queued=db.execute('SELECT event_id,state FROM ai_route_events WHERE delivered=0 ORDER BY rowid LIMIT 5').fetchall()
    if latest is None:return True
    if config is None:return False  # Never silently claim a missing channel delivered.
    urls=model_check_config(config,other_urls=other_urls)
    def deliver(state):
        # Independent lanes catch reserve -> unavailable while primary is already DOWN.
        return send(urls[0],state!='primary') and send(urls[1],state=='unavailable')
    for event_id,state in queued:
        if not deliver(state):return False
        with journal.db() as db:
            db.execute('UPDATE ai_route_events SET delivered=1 WHERE event_id=?',(event_id,))
    # Normal heartbeats maintain the last observed route, not a new availability probe.
    # Repeated identical Healthchecks signals do not create a new state transition.
    return True if queued else bool(deliver(latest[0]))


def _emit(journal,host_url,incident_url,*,send=ping,ai_model_checks=None):
    # Aggregate incident success is impossible while ANY source remains active.
    if ai_model_checks is not None:model_check_config(ai_model_checks,other_urls=(host_url,incident_url))
    failed=bool(journal.active())
    incident_ok=send(incident_url,failed)
    # Heartbeat is last: observer/collector/delivery failure becomes dead-man loss.
    routes_ok=emit_model_routes(journal,ai_model_checks,other_urls=(host_url,incident_url),send=send) if incident_ok else False
    host_ok=send(host_url,False) if incident_ok and routes_ok else False
    return dict(incident_delivery_confirmed=incident_ok,model_route_delivery_confirmed=routes_ok,
                heartbeat_confirmed=host_ok,active_incidents=len(journal.active()))


@__import__('contextlib').contextmanager
def wall_deadline(seconds):
    """Bound the Linux observer process, including DNS and slow-drip reads.

    Durable acknowledgments precede the next item. SIGALRM never releases an
    AI or repair reservation. systemd remains the independent outer backstop.
    """
    import signal
    import threading
    if threading.current_thread() is not threading.main_thread():
        raise ValueError('Observer deadline requires its dedicated main process')
    previous=signal.getsignal(signal.SIGALRM)
    timer=signal.getitimer(signal.ITIMER_REAL)
    started=time.monotonic()
    def expired(*_):raise ObserverDeadlineExceeded('Bounded operator cycle exceeded')
    signal.signal(signal.SIGALRM,expired)
    signal.setitimer(signal.ITIMER_REAL,min(seconds,timer[0]) if timer[0]>0 else seconds)
    try:yield
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,previous)
        if timer[0]>0:signal.setitimer(signal.ITIMER_REAL,max(.001,timer[0]-(time.monotonic()-started)),timer[1])


def emit(journal,host_url,incident_url,*,send=ping,ai_model_checks=None):
    try:
        with wall_deadline(20):
            return _emit(journal,host_url,incident_url,send=send,ai_model_checks=ai_model_checks)
    except ObserverDeadlineExceeded:
        raise TimeoutError('Operator delivery deadline exceeded') from None
