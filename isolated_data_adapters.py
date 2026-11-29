"""Configuration and SQLite settings repairs in explicit disposable labs only.

Generated SQL is NEVER executed. Database candidates are canonical data snapshots;
fixed parameterized SQL changes only already-existing whitelisted settings rows.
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
        if version is None:raise PermissionError('Versioned settings required')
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
