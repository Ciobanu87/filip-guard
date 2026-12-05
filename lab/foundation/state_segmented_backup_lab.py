"""Offline segmented SQLite-state backup candidate, for synthetic fixtures only.

Reuses the existing authenticated streaming package primitive. No server,
external store, credentials, deployment, runtime activation or service resume.
Caller provides a closed, private, immutable synthetic snapshot and lab key.
"""
import json, os, re, sqlite3, stat, tempfile
from pathlib import Path
from hashlib import sha256
from contextlib import closing
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from package_stream_backup import encrypt_package, restore_package

MAX_TOTAL=256*1024*1024
MAX_FILES=256
MAX_MANIFEST=65536
DOMAIN=b'FG-STATE-SEGMENTED-LAB-V1'
NAME=re.compile(r'[a-z0-9][a-z0-9_-]{0,60}\.sqlite\Z')
HEX=re.compile(r'[0-9a-f]{64}\Z')
GENERATION=re.compile(r'[0-9a-f]{32}\Z')

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def _scope(scope):
    if type(scope) is not str or not re.fullmatch(r'synthetic-[a-z0-9_-]{1,48}',scope):raise ValueError('synthetic scope required')
    return scope.encode()
def _keys(key,scope):
    if type(key) is not bytes or len(key)!=32:raise ValueError('lab key required')
    def derive(label):return HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=DOMAIN+b'\0'+scope+b'\0'+label).derive(key)
    return derive(b'manifest'),derive(b'parts')
def _private_directory(path):
    p=Path(path).absolute()
    if any(x.is_symlink() for x in (p,*p.parents)):raise ValueError('symlinked directory')
    s=p.stat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode&0o077:raise ValueError('private directory required')
    return p
def _file_info(p):
    s=p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode&0o077 or s.st_nlink!=1:raise ValueError('private regular file required')
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def _sqlite_check(p):
    with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA quick_check(1)').fetchone()!=('ok',):raise ValueError('SQLite integrity rejected')
def _checkpoint(p):
    """Return the synthetic cross-database checkpoint sealed in every DB.

    A collection of individually valid SQLite files is not a consistent state
    snapshot unless every member was captured under the same generation.
    """
    with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        table=db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='fg_snapshot_checkpoint'").fetchone()
        if table!=(1,):raise ValueError('snapshot checkpoint missing')
        rows=db.execute('SELECT generation,captured_at_ns FROM fg_snapshot_checkpoint').fetchall()
    if len(rows)!=1:raise ValueError('single snapshot checkpoint required')
    generation,captured_at_ns=rows[0]
    if (type(generation) is not str or not GENERATION.fullmatch(generation)
            or type(captured_at_ns) is not int or captured_at_ns<=0):
        raise ValueError('snapshot checkpoint rejected')
    return {'generation':generation,'captured_at_ns':captured_at_ns}
def _write(p,data):
    with os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())
def _sync_dir(p):
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def _publish(staging,destination,marker):
    parent=_private_directory(Path(destination).parent);destination=parent/Path(destination).name
    # Exclusive directory creation; marker is written last. A partial failed
    # publication is never accepted as complete and never overwrites a target.
    destination.mkdir(mode=0o700,exist_ok=False)
    _sync_dir(parent)
    for p in sorted(staging.iterdir()):os.replace(p,destination/p.name)
    _sync_dir(destination);_write(destination/marker,b'FG-SYNTHETIC-VERIFIED\n');_sync_dir(destination);_sync_dir(parent)
    return destination
def _strict(raw):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError('duplicate manifest key')
            d[k]=v
        return d
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('invalid manifest value')))
def _manifest(bundle,manifest_key,scope,expected_manifest_sha256):
    path=bundle/'manifest.enc';size=_file_info(path)[2]
    if not 28<=size<=MAX_MANIFEST:raise ValueError('manifest size rejected')
    data=path.read_bytes()
    if type(expected_manifest_sha256) is not str or not HEX.fullmatch(expected_manifest_sha256) or sha256(data).hexdigest()!=expected_manifest_sha256:raise ValueError('trusted manifest identity rejected')
    raw=AESGCM(manifest_key).decrypt(data[:12],data[12:],DOMAIN+b'\0'+scope)
    obj=_strict(raw)
    if type(obj) is not dict or set(obj)!={'schema','scope','checkpoint','total','files'} or type(obj['schema']) is not int or obj['schema']!=1 or obj['scope']!=scope.decode() or canonical(obj)!=raw:raise ValueError('manifest identity rejected')
    checkpoint=obj['checkpoint']
    if (type(checkpoint) is not dict or set(checkpoint)!={'generation','captured_at_ns'}
            or type(checkpoint['generation']) is not str or not GENERATION.fullmatch(checkpoint['generation'])
            or type(checkpoint['captured_at_ns']) is not int or checkpoint['captured_at_ns']<=0):
        raise ValueError('manifest checkpoint rejected')
    files=obj['files']
    if type(files) is not list or not 1<=len(files)<=MAX_FILES:raise ValueError('manifest file count rejected')
    names=set();total=0
    for i,entry in enumerate(files):
        if type(entry) is not dict or set(entry)!={'name','part','receipt'} or type(entry['name']) is not str or not NAME.fullmatch(entry['name']) or entry['name'] in names or entry['part']!=f'part-{i:04d}.enc':raise ValueError('manifest entry rejected')
        r=entry['receipt']
        if type(r) is not dict or set(r)!={'size','sha256'} or type(r['size']) is not int or not 0<r['size']<=MAX_TOTAL or type(r['sha256']) is not str or not HEX.fullmatch(r['sha256']):raise ValueError('manifest receipt rejected')
        total+=r['size'];names.add(entry['name'])
    if type(obj['total']) is not int or total!=obj['total'] or total>MAX_TOTAL:raise ValueError('manifest total rejected')
    return obj
def _restore_into(bundle,destination,manifest_key,part_key,scope,expected_manifest_sha256,*,published):
    bundle=_private_directory(bundle);destination=_private_directory(destination)
    manifest=_manifest(bundle,manifest_key,scope,expected_manifest_sha256)
    expected={'manifest.enc'}|{e['part'] for e in manifest['files']}
    if published:expected.add('COMPLETE')
    if {p.name for p in bundle.iterdir()}!=expected:raise ValueError('incomplete or unexpected bundle')
    if published:
        marker=bundle/'COMPLETE'
        if _file_info(marker)[2]!=len(b'FG-SYNTHETIC-VERIFIED\n') or marker.read_bytes()!=b'FG-SYNTHETIC-VERIFIED\n':raise ValueError('invalid completion marker')
    for entry in manifest['files']:
        part=bundle/entry['part'];_file_info(part)
        with part.open('rb') as src:restore_package(src,destination/entry['name'],part_key,entry['receipt'],limit=MAX_TOTAL)
        restored=destination/entry['name'];_sqlite_check(restored)
        if _checkpoint(restored)!=manifest['checkpoint']:raise ValueError('cross-database checkpoint mismatch')
    return {'files':len(manifest['files']),'plaintext_bytes':manifest['total'],'manifest_sha256':expected_manifest_sha256,'checkpoint_generation':manifest['checkpoint']['generation'],'verified':True,'runtime_resume_authorized':False}

def export_synthetic_snapshot(snapshot,destination,key,scope,*,publication_intent=None):
    scope=_scope(scope);manifest_key,part_key=_keys(key,scope);snapshot=_private_directory(snapshot)
    parent=_private_directory(Path(destination).parent)
    files=sorted(snapshot.iterdir())
    if not 1<=len(files)<=MAX_FILES or any(not NAME.fullmatch(p.name) for p in files):raise ValueError('closed flat SQLite fixture required')
    before={p.name:_file_info(p) for p in files};total=sum(v[2] for v in before.values())
    if not 0<total<=MAX_TOTAL:raise ValueError('state budget exceeded')
    checkpoints={canonical(_checkpoint(p)) for p in files}
    if len(checkpoints)!=1:raise ValueError('cross-database checkpoint mismatch')
    checkpoint=json.loads(next(iter(checkpoints)))
    with tempfile.TemporaryDirectory(dir=parent) as tmp,tempfile.TemporaryDirectory(dir=parent) as verify:
        stage=Path(tmp);entries=[]
        for i,p in enumerate(files):
            _sqlite_check(p);part=f'part-{i:04d}.enc'
            with p.open('rb') as src,os.fdopen(os.open(stage/part,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as dst:
                receipt=encrypt_package(src,dst,part_key,limit=MAX_TOTAL);dst.flush();os.fsync(dst.fileno())
            if receipt['size']!=before[p.name][2]:raise ValueError('snapshot changed')
            entries.append({'name':p.name,'part':part,'receipt':receipt})
        if {p.name:_file_info(p) for p in snapshot.iterdir()}!=before:raise ValueError('snapshot changed during export')
        body=canonical({'schema':1,'scope':scope.decode(),'checkpoint':checkpoint,'total':total,'files':entries});nonce=os.urandom(12)
        encrypted=nonce+AESGCM(manifest_key).encrypt(nonce,body,DOMAIN+b'\0'+scope)
        if len(encrypted)>MAX_MANIFEST:raise ValueError('manifest exceeds budget')
        _write(stage/'manifest.enc',encrypted)
        result=_restore_into(stage,Path(verify),manifest_key,part_key,scope,sha256(encrypted).hexdigest(),published=False)
        if publication_intent is not None:
            intent=parent/Path(publication_intent).name
            if intent != Path(publication_intent).absolute() or intent == Path(destination).absolute():raise ValueError('invalid publication intent path')
            body=canonical({'schema':1,'scope':scope.decode(),'destination':Path(destination).name,'manifest_sha256':result['manifest_sha256']})
            intent_nonce=os.urandom(12)
            _write(intent,intent_nonce+AESGCM(manifest_key).encrypt(intent_nonce,body,DOMAIN+b'\0publication-intent\0'+scope))
            _sync_dir(parent)
        _publish(stage,destination,'COMPLETE')
        return result

def restore_synthetic_snapshot(bundle,destination,key,scope,*,expected_manifest_sha256):
    scope=_scope(scope);manifest_key,part_key=_keys(key,scope);parent=_private_directory(Path(destination).parent)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage=Path(tmp);result=_restore_into(bundle,stage,manifest_key,part_key,scope,expected_manifest_sha256,published=True)
        _publish(stage,destination,'FG-RESTORE-REVIEW-REQUIRED')
        return result


def recover_published_snapshot(bundle,key,scope,*,expected_manifest_sha256):
    """Revalidate an existing complete synthetic publication without rebuilding it.

    The caller must supply a trusted, previously persisted manifest identity.
    Incomplete publications remain blocked; no deletion or overwrite occurs.
    """
    bundle=_private_directory(bundle)
    scope=_scope(scope)
    manifest_key,part_key=_keys(key,scope)
    with tempfile.TemporaryDirectory(dir=bundle.parent) as tmp:
        result=_restore_into(bundle,Path(tmp),manifest_key,part_key,scope,
                             expected_manifest_sha256,published=True)
        _sync_dir(bundle)
        _sync_dir(bundle.parent)
        return result


def recover_from_publication_intent(bundle,intent,key,scope):
    """Authenticate persisted intent before read-only publication recovery."""
    bundle=_private_directory(bundle)
    intent=Path(intent).absolute()
    if intent.parent!=bundle.parent:raise ValueError('intent parent mismatch')
    scope_bytes=_scope(scope)
    manifest_key,_=_keys(key,scope_bytes)
    if not 28<=_file_info(intent)[2]<=4096:raise ValueError('intent size rejected')
    data=intent.read_bytes()
    body=AESGCM(manifest_key).decrypt(data[:12],data[12:],DOMAIN+b'\0publication-intent\0'+scope_bytes)
    obj=_strict(body)
    if (type(obj) is not dict or set(obj)!={'schema','scope','destination','manifest_sha256'}
            or type(obj['schema']) is not int or obj['schema']!=1
            or obj['scope']!=scope or obj['destination']!=bundle.name
            or canonical(obj)!=body):raise ValueError('intent identity rejected')
    return recover_published_snapshot(bundle,key,scope,expected_manifest_sha256=obj['manifest_sha256'])
