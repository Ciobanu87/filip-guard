"""Configuration and SQLite settings repairs in explicit disposable labs only.

Generated SQL is NEVER executed. Database candidates are canonical data snapshots;
fixed SQL changes only existing whitelisted settings or two reviewed lab indexes.
No customer database, server credentials, migration or deployment factory exists.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

from advisor_provider import strict_json
from common_autofix import Snapshot, canonical, unchanged
from isolated_code_adapter import IsolatedCodeAdapter
from wordpress_execution_gate import _origin


def settings(content):
    if type(content) is not str or len(content.encode())>32000:
        raise ValueError('Bounded settings snapshot required')
    value=strict_json(content)
    if (type(value) is not dict or not 1<=len(value)<=32
            or any(type(k) is not str or not re.fullmatch('[a-z][a-z0-9_]{0,47}',k)
                   or type(v) not in (str,int,bool) or (type(v) is str and len(v)>1024)
                   or (type(v) is int and not -(2**53)<v<2**53) for k,v in value.items())):
        raise ValueError('Simple explicit settings only')
    return value


class IsolatedJSONConfigurationAdapter(IsolatedCodeAdapter):
    name='isolated-json-config-v1'
    def __init__(self,root,*,origin='https://config-lab.filip-guard.test'):
        super().__init__(root,origin=origin,resource_name='site_config.json',resource_kind='json-config')
        settings(self.read(self.target).content)
    def compare_and_swap(self,expected,content,*,operation_id):
        value=settings(content);before=settings(expected.content)
        if set(value)!=set(before):raise PermissionError('New settings require separate adapter admission')
        return super().compare_and_swap(expected,content,operation_id=operation_id)


class IsolatedSQLiteSettingsAdapter:
    name='isolated-sqlite-settings-v1'
    def __init__(self,root,*,origin='https://database-lab.filip-guard.test'):
        self.root=Path(root).absolute();self.origin='https://'+_origin(origin)
        if not self.origin.endswith('.test'):raise ValueError('Disposable database origin required')
        if any(p.is_symlink() for p in (self.root,*self.root.parents)):
            raise ValueError('Private laboratory path required')
        if not self.root.is_dir() or self.root.stat().st_mode&0o077:
            raise ValueError('Private existing lab directory required')
        self.path=self.root/'settings.sqlite'
        marker=self.root/'FG-DISPOSABLE-DATABASE-LAB'
        for path in (self.path,marker):
            info=path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_mode&0o077
                    or info.st_uid!=os.geteuid()):raise ValueError('Owned private disposable files required')
        if marker.read_text()!='synthetic-settings-only-v1':raise ValueError('Disposable marker required')

    @classmethod
    def create_fixture(cls,root,initial,**kwargs):
        data=settings(canonical(initial));root=Path(root)
        if not root.is_dir() or root.stat().st_mode&0o077 or root.is_symlink():
            raise ValueError('Private fixture directory required')
        database=root/'settings.sqlite';marker=root/'FG-DISPOSABLE-DATABASE-LAB'
        fd=os.open(database,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
        with sqlite3.connect(database) as db:
            db.executescript('CREATE TABLE site_settings(name TEXT PRIMARY KEY,value TEXT NOT NULL);'
                             'CREATE TABLE lab_revision(id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER NOT NULL);'
                             'CREATE TABLE protected_transactions(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,payload TEXT NOT NULL);'
                             'INSERT INTO lab_revision VALUES(1,1);')
            db.executemany('INSERT INTO site_settings VALUES(?,?)',[(k,canonical(v)) for k,v in data.items()])
        fd=os.open(marker,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as stream:stream.write('synthetic-settings-only-v1')
        return cls(root,**kwargs)

    @property
    def target(self):return {'origin':self.origin,'kind':'sqlite-settings','resource':'site_settings'}

    @contextmanager
    def db(self,*,write=False):
        # Recheck links/permissions before each open; no ambient DB discovery.
        self.__init__(self.root,origin=self.origin)
        database=sqlite3.connect(self.path.resolve().as_uri()+'?mode=rw',uri=True,timeout=5)
        try:
            database.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield database
            database.commit()
        except BaseException:database.rollback();raise
        finally:database.close()

    def _snapshot(self,db):
        schema=db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
        if schema!=[('lab_revision',),('protected_transactions',),('site_settings',)]:
            raise PermissionError('Unexpected database schema')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view') LIMIT 1").fetchone():
            raise PermissionError('Unexpected executable database objects')
        rows=db.execute('SELECT name,value FROM site_settings ORDER BY name').fetchall()
        content=canonical({key:strict_json(value) for key,value in rows});settings(content)
        version=db.execute('SELECT version FROM lab_revision WHERE id=1').fetchone()
        if version is None or type(version[0]) is not int or version[0] < 1:
            raise PermissionError('Positive integer settings revision required')
        revision=sha256((str(version[0])+':'+content).encode()).hexdigest()
        return Snapshot(self.origin,'sqlite-settings','site_settings',content,revision)

    def read(self,target):
        if target!=self.target:raise PermissionError('Database target not admitted')
        with self.db() as db:return self._snapshot(db)

    def compare_and_swap(self,expected,content,*,operation_id):
        if expected.target!=self.target:raise PermissionError('Wrong database target')
        data=settings(content)
        with self.db(write=True) as db:
            before=self._snapshot(db);unchanged(expected,before)
            if set(data)!=set(settings(before.content)):
                raise PermissionError('Cannot add or delete database settings')
            db.executemany('UPDATE site_settings SET value=? WHERE name=?',[(canonical(v),k) for k,v in data.items()])
            db.execute('UPDATE lab_revision SET version=version+1 WHERE id=1')
            return self._snapshot(db)


class IsolatedSQLiteIndexAdapter(IsolatedSQLiteSettingsAdapter):
    """Two fixed index repairs in the existing private synthetic database lab.

    Candidates are boolean capabilities, never SQL. Only these reviewed indexes
    may be created/dropped; no receipt/order row is rewritten or restored.
    No production constructor or arbitrary database discovery is supplied.
    """
    name='isolated-sqlite-index-schema-v1'
    indexes={
        'unique_receipts':('fg_receipts_event','CREATE UNIQUE INDEX fg_receipts_event ON integration_receipts(provider,event_id)'),
        'transaction_lookup':('fg_transactions_kind','CREATE INDEX fg_transactions_kind ON protected_transactions(kind)')}
    tables={
        'site_settings':'CREATE TABLE site_settings(name TEXT PRIMARY KEY,value TEXT NOT NULL)',
        'lab_revision':'CREATE TABLE lab_revision(id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER NOT NULL)',
        'protected_transactions':'CREATE TABLE protected_transactions(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,payload TEXT NOT NULL)',
        'integration_receipts':'CREATE TABLE integration_receipts(id INTEGER PRIMARY KEY,provider TEXT NOT NULL,event_id TEXT NOT NULL,payload TEXT NOT NULL)'}

    @classmethod
    def create_fixture(cls,root,**kwargs):
        base=IsolatedSQLiteSettingsAdapter.create_fixture(root,{key:False for key in cls.indexes},**kwargs)
        with sqlite3.connect(base.path) as db:db.execute(cls.tables['integration_receipts'])
        return cls(root,**kwargs)

    @property
    def target(self):return {'origin':self.origin,'kind':'sqlite-index-schema','resource':'reviewed_lab_indexes'}

    def _snapshot(self,db):
        if dict(db.execute("SELECT name,sql FROM sqlite_master WHERE type='table'"))!=self.tables:
            raise PermissionError('Exact reviewed database table profile required')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view') LIMIT 1").fetchone():
            raise PermissionError('Unexpected executable database objects')
        indexes=dict(db.execute("SELECT name,sql FROM sqlite_master WHERE type='index'"))
        if indexes.pop('sqlite_autoindex_site_settings_1',False) is not None:
            raise PermissionError('Versioned settings schema required')
        data={key:strict_json(value) for key,value in db.execute('SELECT name,value FROM site_settings')}
        if set(data)!=set(self.indexes) or any(type(value) is not bool for value in data.values()):
            raise PermissionError('Fixed boolean index capabilities required')
        expected={name:sql for key,(name,sql) in self.indexes.items() if data[key]}
        if indexes!=expected:raise PermissionError('Index schema drift requires review')
        versions=db.execute('SELECT id,version FROM lab_revision').fetchall()
        if len(versions)!=1 or versions[0][0]!=1 or type(versions[0][1]) is not int or versions[0][1]<1:
            raise PermissionError('Single versioned index resource required')
        content=canonical(data)
        revision=sha256(canonical([versions[0][1],content,self.tables,expected]).encode()).hexdigest()
        return Snapshot(self.origin,'sqlite-index-schema','reviewed_lab_indexes',content,revision)

    def compare_and_swap(self,expected,content,*,operation_id):
        if expected.target!=self.target:raise PermissionError('Wrong index resource')
        data=settings(content)
        if set(data)!=set(self.indexes) or any(type(value) is not bool for value in data.values()):
            raise PermissionError('Only reviewed index capabilities may change')
        with self.db(write=True) as db:
            before=self._snapshot(db);unchanged(expected,before)
            previous=settings(before.content)
            for key,(name,sql) in self.indexes.items():
                if data[key]!=previous[key]:
                    # Every statement/name is a fixed trusted constant, never a
                    # model-provided SQL fragment, field or database path.
                    db.execute(sql if data[key] else 'DROP INDEX '+name)
            db.executemany('UPDATE site_settings SET value=? WHERE name=?',
                [(canonical(value),key) for key,value in data.items()])
            db.execute('UPDATE lab_revision SET version=version+1 WHERE id=1')
            return self._snapshot(db)


class IsolatedPermissionAdapter:
    """Permission-only repair of a marked private disposable fixture file.

    Resource backups contain mode/content digest, never file bytes. File content
    is never rewritten. Cooperating writers serialize; arbitrary external rename
    races are detected as unknown/conflict, not claimed as atomic host repair.
    """
    name='isolated-file-permission-v1'
    def __init__(self,root,*,origin='https://permissions-lab.filip-guard.test'):
        self.root=Path(root).absolute();self.origin='https://'+_origin(origin)
        if not self.origin.endswith('.test') or any(p.is_symlink() for p in (self.root,*self.root.parents)):
            raise PermissionError('Disposable private permission lab required')
        info=self.root.stat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o077:
            raise PermissionError('Private owned laboratory required')
        marker=self.root/'FG-DISPOSABLE-PERMISSIONS-LAB'
        if marker.is_symlink() or marker.read_text()!='synthetic-file-only-v1':
            raise PermissionError('Explicit synthetic permission marker required')
        self.path=self.root/'fixture.env';self.receipts={}

    @property
    def target(self):return {'origin':self.origin,'kind':'file-permissions','resource':'fixture.env'}

    @contextmanager
    def opened(self):
        if self.root.is_symlink() or self.root.stat().st_mode&0o077:
            raise PermissionError('Private lab root changed')
        descriptor=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            info=os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_nlink!=1 or info.st_size>1000000:
                raise PermissionError('Owned bounded fixture file required')
            yield descriptor
        finally:os.close(descriptor)

    def snapshot(self,descriptor):
        info=os.fstat(descriptor);current=self.path.lstat()
        if stat.S_ISLNK(current.st_mode) or (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino):
            raise PermissionError('Fixture path changed during permission inspection')
        os.lseek(descriptor,0,os.SEEK_SET);content=os.read(descriptor,1000001)
        after=os.fstat(descriptor)
        if len(content)>1000000 or (info.st_mtime_ns,info.st_ctime_ns,info.st_size)!=(after.st_mtime_ns,after.st_ctime_ns,after.st_size):
            raise PermissionError('Fixture content changed during permission inspection')
        payload=canonical({'mode':stat.S_IMODE(info.st_mode),'content_sha256':sha256(content).hexdigest()})
        revision=sha256(canonical([info.st_dev,info.st_ino,info.st_mtime_ns,info.st_ctime_ns,payload]).encode()).hexdigest()
        return Snapshot(self.origin,'file-permissions','fixture.env',payload,revision)

    def read(self,target):
        if target!=self.target:raise PermissionError('Permission target not admitted')
        with self.opened() as descriptor:return self.snapshot(descriptor)

    def compare_and_swap(self,expected,content,*,operation_id):
        import fcntl
        data=strict_json(content)
        if (type(data) is not dict or set(data)!={'mode','content_sha256'} or type(data['mode']) is not int
                or data['mode'] not in (0o400,0o440,0o600,0o640,0o644) or type(operation_id) is not str):
            raise PermissionError('Bounded non-executable permission change required')
        if expected.target!=self.target:raise PermissionError('Wrong permission target')
        with self.opened() as descriptor:
            fcntl.flock(descriptor,fcntl.LOCK_EX)
            before=self.snapshot(descriptor);unchanged(expected,before)
            old=strict_json(before.content)
            if data['content_sha256']!=old['content_sha256']:
                raise PermissionError('Permission repair cannot change content')
            tightening=(data['mode']|old['mode'])==old['mode']
            rollback=(operation_id.endswith(':rollback') and self.receipts.get(operation_id[:-9])==
                (expected.revision,data['mode'],data['content_sha256']))
            if not tightening and not rollback:raise PermissionError('Permission widening lacks an exact in-process rollback receipt')
            os.fchmod(descriptor,data['mode']);observed=self.snapshot(descriptor)
            if observed.content!=canonical(data):raise PermissionError('Permission receipt mismatch')
            if not operation_id.endswith(':rollback'):
                self.receipts[operation_id]=(observed.revision,old['mode'],data['content_sha256'])
            return observed
