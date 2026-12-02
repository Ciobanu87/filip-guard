"""Streaming package backups over the existing scoped ciphertext object store.

Eight-MiB ciphertext objects reuse existing bounded worker transport. No provider
is configured here, no new account/bucket is created, and no retry is automatic.
"""
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time
import uuid
from hashlib import sha256
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from customer_auth import private_database
from package_stream_backup import CHUNK, MAX_BYTES, encrypt_package, restore_package
from verified_external_backups import VerifiedExternalBackups


PART_BYTES = 8 * CHUNK

def object_id():
    return 'filip-guard-content-' + uuid.uuid4().hex + '.aesgcm'


class PartWriter:
    def __init__(self, store, register, deadline):
        self.store, self.register, self.deadline = store, register, deadline
        self.buffer = bytearray()
        self.parts = []
    def write(self, data):
        size = len(data)
        view = memoryview(data)
        while view:
            take = min(PART_BYTES-len(self.buffer), len(view))
            self.buffer.extend(view[:take]); view = view[take:]
            if len(self.buffer) == PART_BYTES:self.flush()
        return size
    def flush(self):
        if not self.buffer:return
        if time.monotonic() >= self.deadline:raise TimeoutError('Package backup deadline')
        data = bytes(self.buffer); self.buffer.clear()
        identifier = object_id()
        self.register(identifier)  # persist intent before network I/O
        self.store.put(identifier, data)
        self.parts.append({'id':identifier, 'size':len(data), 'sha256':sha256(data).hexdigest()})


class PartReader:
    def __init__(self, store, parts, deadline):
        self.store, self.parts, self.deadline = store, iter(parts), deadline
        self.buffer = io.BytesIO()
    def read(self, size):
        if type(size) is not int or not 0 <= size <= CHUNK+32:
            raise ValueError('Bounded package part read required')
        result = bytearray()
        while len(result) < size:
            data = self.buffer.read(size-len(result))
            if data:result.extend(data);continue
            part = next(self.parts, None)
            if part is None:break
            if time.monotonic() >= self.deadline:raise TimeoutError('Package recovery deadline')
            raw = self.store.get(part['id'])
            if (type(raw) is not bytes or len(raw) != part['size'] or len(raw)>PART_BYTES
                    or sha256(raw).hexdigest()!=part['sha256']):
                raise ValueError('Package part integrity failed')
            self.buffer = io.BytesIO(raw)
        return bytes(result)


class VerifiedPackageBackups(VerifiedExternalBackups):
    """Existing CommonAutoFix backup contract with full binary package recovery.

    export/import callbacks belong to a trusted server adapter; no paths or keys
    are taken from model output. Uncertain uploads retain a persistent hold.
    """
    def __init__(self, root, site_url, store, key_provider, *, exporter, importer, key_id='package-v1', timeout=300):
        root = Path(root).absolute()
        if (not root.is_dir() or any(p.is_symlink() for p in (root,*root.parents))
                or root.stat().st_uid != os.geteuid() or root.stat().st_mode & 0o077
                or not callable(exporter) or not callable(importer)
                or type(timeout) not in (int,float) or not 0<timeout<=300):
            raise ValueError('Private bounded package backup context required')
        super().__init__(root/'metadata.sqlite',root/'content-receipts.sqlite',site_url,store,key_provider,key_id=key_id)
        self.root, self.exporter, self.importer, self.timeout = root, exporter, importer, timeout
        self.journal = private_database(root/'package-journal.sqlite')
        with sqlite3.connect(self.journal) as db:
            db.execute('CREATE TABLE IF NOT EXISTS packages(id TEXT PRIMARY KEY, resource INTEGER, state TEXT, manifest TEXT, key_id TEXT)')
            if 'key_id' not in {row[1] for row in db.execute('PRAGMA table_info(packages)')}:
                db.execute('ALTER TABLE packages ADD COLUMN key_id TEXT')
            db.execute('CREATE TABLE IF NOT EXISTS package_objects(backup TEXT, object_id TEXT)')
    def _register(self, backup, identifier):
        with sqlite3.connect(self.journal) as db:
            db.execute('INSERT INTO package_objects VALUES(?,?)',(backup,identifier))
    def _manifest(self, identifier):
        with sqlite3.connect(self.journal) as db:
            row = db.execute("SELECT resource,state,manifest,key_id FROM packages WHERE id=?",(identifier,)).fetchone()
        if row is None or row[1] not in ('uploaded','verified'):raise PermissionError('Package backup unverified')
        raw = self.store.get(row[2])
        if type(raw) is not bytes or not 28 <= len(raw) <= 2*CHUNK:
            raise ValueError('Bounded encrypted package manifest required')
        key_id = row[3] or self.key_id
        key = self.keys(key_id)
        data = json.loads(AESGCM(key).decrypt(raw[:12],raw[12:],self.site_url.encode()))
        if data['resource'] != row[0] or data['site'] != self.site_url:
            raise PermissionError('Package backup scope mismatch')
        if data.get('key_id',key_id)!=key_id:raise PermissionError('Package key binding mismatch')
        data['_key_id']=key_id
        return data
    def create_backup(self, site_url, resource_id, content):
        if site_url != self.site_url:raise PermissionError('Wrong package site')
        # Bound source, recovery, private snapshot, unpacking and a cohosted
        # object-store fixture, retaining an additional 256 MiB headroom.
        if shutil.disk_usage(self.root).free < 5*MAX_BYTES+256*CHUNK:
            raise OSError('Insufficient private package staging headroom')
        identifier = uuid.uuid4().hex
        with sqlite3.connect(self.journal) as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM packages WHERE resource=? AND state IN ('preparing','uploaded','uncertain')",(resource_id,)).fetchone():
                raise PermissionError('Previous package backup requires reconciliation')
            db.execute('INSERT INTO packages(id,resource,state,manifest,key_id) VALUES(?,?,?,NULL,?)',(identifier,resource_id,'preparing',self.key_id))
        deadline = time.monotonic()+self.timeout
        try:
            with tempfile.TemporaryDirectory(dir=self.root) as directory:
                archive = Path(directory)/'source.tar'
                self.exporter(content,archive)
                writer = PartWriter(self.store,lambda obj:self._register(identifier,obj),deadline)
                with archive.open('rb') as source:
                    receipt = encrypt_package(source,writer,self.keys(self.key_id))
                writer.flush()
                manifest = {'site':site_url,'resource':resource_id,'content':content,'receipt':receipt,'parts':writer.parts,'key_id':self.key_id}
                nonce = os.urandom(12)
                encrypted = nonce+AESGCM(self.keys(self.key_id)).encrypt(nonce,json.dumps(manifest,separators=(',',':')).encode(),site_url.encode())
                if len(encrypted)>2*CHUNK:raise ValueError('Package manifest budget')
                manifest_id = object_id();self._register(identifier,manifest_id)
                self.store.put(manifest_id,encrypted)
                with sqlite3.connect(self.journal) as db:
                    db.execute("UPDATE packages SET state='uploaded',manifest=? WHERE id=?",(manifest_id,identifier))
                self.get_backup(identifier)  # mandatory independent decrypt/readback
                with sqlite3.connect(self.journal) as db:
                    db.execute("UPDATE packages SET state='verified' WHERE id=?",(identifier,))
                return identifier
        except BaseException:
            with sqlite3.connect(self.journal) as db:
                db.execute("UPDATE packages SET state='uncertain' WHERE id=?",(identifier,))
            raise
    def get_backup(self, identifier):
        data = self._manifest(identifier)
        with tempfile.TemporaryDirectory(dir=self.root) as directory:
            archive = Path(directory)/'recovered.tar'
            restore_package(PartReader(self.store,data['parts'],time.monotonic()+self.timeout),archive,self.keys(data['_key_id']),data['receipt'])
            if self.importer(archive) != data['content']:
                raise ValueError('Recovered package differs from reviewed snapshot')
        return {'site_url':data['site'],'resource_id':data['resource'],'content':data['content'],
                'content_hash':sha256(data['content'].encode()).hexdigest()}
