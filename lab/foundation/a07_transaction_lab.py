"""Synthetic A07 recovery experiment; never connect to production."""
import os
import sqlite3
import fcntl
import time
from contextlib import contextmanager, closing
from pathlib import Path

@contextmanager
def lock(root, timeout=2):
    with open(Path(root)/'barrier.lock', 'ab') as f:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("transaction barrier busy")
                time.sleep(0.005)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)

@contextmanager
def db(root, name):
    path = Path(root)/name
    if not path.exists():
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    with closing(sqlite3.connect(path)) as c:
        c.execute('PRAGMA synchronous=FULL')
        with c:
            yield c

def initialize(root):
    with db(root,'journal.db') as c:
        c.execute('CREATE TABLE operations(id TEXT PRIMARY KEY, before_n INTEGER, done INTEGER NOT NULL DEFAULT 0)')
    for name in ('a.db','b.db'):
        with db(root,name) as c:
            c.execute('CREATE TABLE state(n INTEGER NOT NULL)')
            c.execute('INSERT INTO state VALUES(0)')
            c.execute('CREATE TABLE receipts(id TEXT PRIMARY KEY, target INTEGER NOT NULL)')

def pending(root):
    with db(root,'journal.db') as c:
        return c.execute('SELECT id,before_n FROM operations WHERE done=0').fetchall()

def inspect(root,name,op,before):
    with db(root,name) as c:
        rows=c.execute('SELECT n FROM state').fetchall()
        receipt=c.execute('SELECT target FROM receipts WHERE id=?',(op,)).fetchone()
        if rows==[(before,)] and receipt is None: return False
        if rows==[(before+1,)] and receipt==(before+1,): return True
        raise RuntimeError('conflicting state; manual review required')

def finish(root,op,before,checkpoint):
    names=('a.db','b.db')
    with db(root,'journal.db') as c:
        history=c.execute('SELECT id,before_n,done FROM operations ORDER BY before_n').fetchall()
    if history[-1:] != [(op,before,0)] or before != len(history)-1 or any(
            done != 1 or n != i for i,(_,n,done) in enumerate(history[:-1])):
        raise RuntimeError('invalid pending history')
    states=[inspect(root,n,op,before) for n in names]
    for name,applied in zip(names,states):
        expected=sorted((oid,n+1) for oid,n,_ in history[:-1])
        if applied: expected=sorted(expected+[(op,before+1)])
        with db(root,name) as c:
            if c.execute('SELECT id,target FROM receipts ORDER BY id').fetchall()!=expected:
                raise RuntimeError('invalid pre-recovery receipts')
    for name,applied in zip(names,states):
        if not applied:
            with db(root,name) as c:
                c.execute('UPDATE state SET n=?',(before+1,))
                c.execute('INSERT INTO receipts VALUES(?,?)',(op,before+1))
        checkpoint(name)
    if not all(inspect(root,n,op,before) for n in names):
        raise RuntimeError('verification failed')
    with db(root,'journal.db') as c:
        c.execute('UPDATE operations SET done=1 WHERE id=? AND done=0',(op,))

def capture_locked(root):
    if pending(root): raise RuntimeError('pending operation')
    values=[]
    for name in ('a.db','b.db'):
        with db(root,name) as c:
            rows=c.execute('SELECT n FROM state').fetchall()
            if len(rows)!=1: raise RuntimeError('invalid state')
            values.append(rows[0][0])
    if values[0]!=values[1]: raise RuntimeError('inconsistent state')
    with db(root,'journal.db') as c:
        ops=c.execute('SELECT id,before_n,done FROM operations ORDER BY before_n').fetchall()
    if any(done != 1 or before != i for i, (_,before,done) in enumerate(ops)) or values[0] != len(ops):
        raise RuntimeError('invalid journal history')
    expected=sorted((op,before+1) for op,before,_ in ops)
    for name in ('a.db','b.db'):
        with db(root,name) as c:
            if c.execute('SELECT id,target FROM receipts ORDER BY id').fetchall()!=expected:
                raise RuntimeError('invalid receipt history')
    return values[0]

def capture(root, timeout=2):
    with lock(root, timeout): return capture_locked(root)

def apply(root,op,checkpoint=lambda _:None):
    with lock(root):
        before=capture_locked(root)
        with db(root,'journal.db') as c:
            if c.execute('SELECT 1 FROM operations WHERE id=?',(op,)).fetchone():
                raise RuntimeError('duplicate operation')
            c.execute('INSERT INTO operations(id,before_n) VALUES(?,?)',(op,before))
        checkpoint('intent')
        finish(root,op,before,checkpoint)

def recover(root,checkpoint=lambda _:None):
    with lock(root):
        rows=pending(root)
        if len(rows)>1: raise RuntimeError('multiple pending operations')
        if rows: finish(root,*rows[0],checkpoint)
        return capture_locked(root)
