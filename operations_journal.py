"""Read allowlisted private journal events; loss/corruption is itself an incident."""
import json
import re
import subprocess
from operations_alerting import opaque


def _ingest_record(journal,records):
    if len(records)>1000:raise ValueError('Journal window saturated; operator review required')
    cursor=None
    for item in records:
        cursor=item.get('__CURSOR')
        if type(cursor) is not str or not 1<=len(cursor)<=512 or '\n' in cursor:
            raise ValueError('Each journal record requires its own bounded cursor')
        try:message=json.loads(item.get('MESSAGE',''))
        except (ValueError,TypeError):continue
        if type(message) is not dict or message.get('fg_operator_event')!=1:continue
        if set(message)!={'fg_operator_event','kind','state','reference'}:raise ValueError('Malformed operator evidence')
        kind=message['kind'];state=message['state'];reference=message['reference']
        if kind=='ai-route':
            from hashlib import sha256
            if (state not in ('primary','reserve','unavailable') or reference!=sha256(b'autofix-model-router-v1').hexdigest()
                    or type(cursor) is not str or not 1<=len(cursor)<=512):raise ValueError('Invalid model route evidence')
            at=int(item['__REALTIME_TIMESTAMP'])/1e6
            journal.ai_route(state,opaque('model-route',cursor),at)
            continue
        if kind not in ('autofix','rollback','ai','backup') or state not in ('failed','verified') or type(reference) is not str or not re.fullmatch('[0-9a-f]{64}',reference):raise ValueError('Invalid operator evidence')
        at=int(item['__REALTIME_TIMESTAMP'])/1e6
        source=opaque('journal',kind,reference)
        if state=='failed':journal.fail(kind,source,at)
        elif kind=='ai':
            active={row[0]:row for row in journal.active()}
            if source in active and at>active[source][2]:journal.confirm(source,opaque('verified-provider-event',cursor),at)
        # Ordinary apply/rollback success never clears a prior uncertain mutation.
    if cursor:
        with journal.db() as db:db.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)',('journal_cursor',cursor))


def ingest(journal,records):
    if len(records)>1000:raise ValueError('Bounded journal batch required')
    for item in records:_ingest_record(journal,[item])


def _journal_records(command):
    """Oldest-first streaming page; never journalctl's tail-of-backlog limit."""
    import os,selectors,time
    process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    selector=selectors.DefaultSelector();selector.register(process.stdout,selectors.EVENT_READ)
    data=b'';size=0;count=0;deadline=time.monotonic()+5
    try:
        while count<1000:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('Journal page deadline')
            if not selector.select(remaining):raise TimeoutError('Journal read deadline')
            chunk=os.read(process.stdout.fileno(),65536)
            if not chunk:break
            size+=len(chunk)
            if size>4*1024**2:raise ValueError('Bounded journal evidence exceeded')
            data+=chunk
            while b'\n' in data and count<1000:
                line,data=data.split(b'\n',1)
                if line.strip():
                    count+=1;yield json.loads(line)
            if len(data)>65536:raise ValueError('Journal record exceeds bound')
        if count<1000:
            if data.strip():yield json.loads(data)
            if process.wait(timeout=max(.001,deadline-time.monotonic()))!=0:
                raise ValueError('Journal cursor unavailable; operator reconciliation required')
    finally:
        selector.close();process.stdout.close()
        if process.poll() is None:process.terminate()
        try:process.wait(timeout=1)
        except subprocess.TimeoutExpired:process.kill();process.wait(timeout=1)


def collect_journal(journal,runner=None):
    with journal.db() as db:row=db.execute("SELECT value FROM metadata WHERE name='journal_cursor'").fetchone()
    command=['journalctl','--no-pager','--output=json','--no-tail']
    for unit in ('filip-guard-ui.service','filip-guard-worker.service','filip-guard-state-backup.service'):command+=['-u',unit]
    if row:
        if len(row[0])>512 or '\n' in row[0]:raise ValueError('Invalid private cursor')
        command+=['--after-cursor='+row[0]]
    if runner is None:
        for item in _journal_records(command):ingest(journal,[item])
    else:
        result=runner(command,capture_output=True,text=True,check=True,timeout=5)
        if len(result.stdout)>4*1024**2:raise ValueError('Bounded journal evidence exceeded')
        records=result.stdout.splitlines()
        ingest(journal,[json.loads(line) for line in records[:1000] if line.strip()])
