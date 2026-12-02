"""Complete bounded directory packages for authorized disposable .test adapters.

Shared by platform-specific integrations. No production host access is enabled.
Candidates are registered by trusted server code, never filesystem paths from AI.
"""
import ctypes
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import tempfile
from common_autofix import Snapshot, canonical, unchanged
from package_stream_backup import CHUNK, MAX_BYTES


class PackageDirectoryAdapter:
    name = 'bounded-directory-package-v1'
    def __init__(self, path, staging, *, origin, resource):
        self.path, self.staging = Path(path).absolute(), Path(staging).absolute()
        if not origin.startswith('https://') or not origin.endswith('.test'):
            raise PermissionError('Production package execution remains disabled')
        if (self.path == self.staging or self.path in self.staging.parents
                or self.staging in self.path.parents):
            raise PermissionError('Package and private staging must be separate trees')
        self._check_roots()
        info = self.staging.stat()
        self._staging_identity = (info.st_dev, info.st_ino)
        self.origin,self.resource,self.archives = origin,resource,{}
    def _check_roots(self):
        # Recheck on each operation: initialization does not authorize a later
        # substituted target or a newly created staging directory at that path.
        for p in (self.path,self.staging):
            if (any(x.is_symlink() for x in (p,*p.parents)) or not p.is_dir()
                    or p.stat().st_uid!=os.geteuid()):
                raise PermissionError('Existing nonlinked package roots required')
        if self.staging.stat().st_mode & 0o077:raise PermissionError('Private package staging required')
        if self.path.stat().st_dev != self.staging.stat().st_dev:
            raise PermissionError('Private package staging must share the package filesystem')
        info = self.staging.stat()
        if (hasattr(self, '_staging_identity')
                and (info.st_dev, info.st_ino) != self._staging_identity):
            raise PermissionError('Private package staging was replaced')
    @property
    def target(self):return {'origin':self.origin,'kind':'directory-package','resource':self.resource}
    def _manifest(self, root):
        data = {};total=0
        directories={'.':root.stat().st_mode & 0o777}
        paths=[]
        for path in root.rglob('*'):
            paths.append(path)
            if len(paths)>8192:raise ValueError('Package inventory budget')
        for path in sorted(paths):
            if path.is_symlink() or path.stat().st_uid!=os.geteuid() or path.stat().st_mode & 0o7000:raise PermissionError('Package links or special modes forbidden')
            if path.is_dir():
                directories[path.relative_to(root).as_posix()]=path.stat().st_mode & 0o777
                if len(directories)>4096:raise ValueError('Package directory budget')
                continue
            info=path.stat()
            if not path.is_file() or info.st_nlink!=1:raise PermissionError('Regular package files only')
            name=path.relative_to(root).as_posix()
            if len(name)>240 or len(data)>=4096:raise ValueError('Package file budget')
            total+=info.st_size
            if total>MAX_BYTES:raise ValueError('Package byte budget')
            digest=sha256()
            with path.open('rb') as stream:
                remaining=info.st_size
                while remaining:
                    block=stream.read(min(CHUNK,remaining))
                    if not block:raise PermissionError('Package file changed while hashing')
                    digest.update(block);remaining-=len(block)
                if stream.read(1):raise PermissionError('Package file grew while hashing')
            data[name]={'size':info.st_size,'sha256':digest.hexdigest(),'mode':info.st_mode & 0o777}
        if not data:raise ValueError('Empty plugin package')
        if any(mode & 0o022 or mode & 0o700 != 0o700 for mode in directories.values()):
            raise PermissionError('Package directory modes require review')
        if any(meta['mode'] & 0o022 for meta in data.values()):
            raise PermissionError('Writable shared package files require review')
        result=canonical({'files':data,'directories':directories})
        if len(result.encode())>1_000_000:raise ValueError('Package manifest budget')
        return result
    def read(self,target):
        if target!=self.target:raise PermissionError('Wrong package resource')
        self._check_roots()
        content=self._manifest(self.path)
        return Snapshot(self.origin,'directory-package',self.resource,content,sha256(content.encode()).hexdigest())
    def export(self, content, destination):
        current=self.read(self.target)
        if current.content!=content:raise PermissionError('Package changed before backup')
        with tarfile.open(destination,'w',format=tarfile.USTAR_FORMAT) as archive:
            manifest=json.loads(content)
            for name,mode in sorted(manifest['directories'].items()):
                info=tarfile.TarInfo(name);info.type=tarfile.DIRTYPE;info.mode=mode
                archive.addfile(info)
            for name, metadata in manifest['files'].items():
                info=tarfile.TarInfo(name);info.size=metadata['size'];info.mode=metadata['mode']
                with (self.path/name).open('rb') as stream:archive.addfile(info,stream)
        if Path(destination).stat().st_size>MAX_BYTES:raise ValueError('Package archive budget')
        unchanged(current,self.read(self.target))
    def _validate_tar(self,archive_path):
        # Reject extended metadata before tarfile can allocate a PAX/GNU
        # payload. The supported package format is bounded regular USTAR.
        size=Path(archive_path).stat().st_size
        if size>MAX_BYTES:raise ValueError('Package archive budget')
        with Path(archive_path).open('rb') as stream:
            entries=0
            while True:
                header=stream.read(512)
                if len(header)!=512:raise ValueError('Truncated package TAR')
                if header==b'\0'*512:
                    if stream.read(512)!=b'\0'*512:raise ValueError('Package TAR end marker')
                    remaining=size-stream.tell()
                    while remaining>0:
                        block=stream.read(min(CHUNK,remaining))
                        if not block or any(block):raise ValueError('Trailing package TAR data')
                        remaining-=len(block)
                    if stream.read(1):raise ValueError('Package TAR grew during validation')
                    return
                entries+=1
                if entries>8192 or header[156:157] not in (b'0',b'\0',b'5'):
                    raise PermissionError('Extended or linked TAR members are not admitted')
                field=header[124:136].strip(b'\0 ')
                if any(c not in b'01234567' for c in field):raise ValueError('Invalid TAR size')
                length=int(field or b'0',8)
                if length>MAX_BYTES or stream.tell()+((length+511)//512)*512>size:
                    raise ValueError('TAR member exceeds archive budget')
                stream.seek(((length+511)//512)*512,1)

    def _extract(self,archive_path,root):
        total=0;names=set();directories={'.'}
        def admit_directories(parts):
            prefixes={'/'.join(parts[:index]) for index in range(1,len(parts)+1)}
            if len(directories | prefixes)>4096:raise ValueError('Expanded directory budget')
            directories.update(prefixes)
        self._validate_tar(archive_path)
        with tarfile.open(archive_path,'r|') as archive:
            for member in archive:
                path=PurePosixPath(member.name)
                mode=member.mode & 0o777
                if member.mode & ~0o777 or mode & 0o022 or not mode & 0o400:
                    raise PermissionError('Package member modes require review')
                if member.isdir() and mode & 0o700 != 0o700:
                    raise PermissionError('Package directories require owner access')
                if member.name=='.' and member.isdir() and '.' not in names:
                    names.add('.');root.chmod(member.mode & 0o777);continue
                if (path.is_absolute() or '..' in path.parts or not path.parts
                        or path.as_posix()!=member.name or len(member.name)>240
                        or member.name in names or len(names)>=8192
                        or not (member.isfile() or member.isdir())):
                    raise PermissionError('Unsafe package member')
                names.add(member.name)
                if member.isdir():
                    admit_directories(path.parts)
                    target=root.joinpath(*path.parts);target.mkdir(parents=True,exist_ok=True)
                    target.chmod(member.mode & 0o777);continue
                total+=member.size
                if total>MAX_BYTES:raise ValueError('Expanded package budget')
                admit_directories(path.parts[:-1])
                target=root.joinpath(*path.parts);target.parent.mkdir(parents=True,exist_ok=True)
                with archive.extractfile(member) as source, target.open('xb') as output:
                    shutil.copyfileobj(source,output,CHUNK)
                    output.flush();os.fsync(output.fileno())
                target.chmod(member.mode & 0o777)
        return self._manifest(root)
    def register_archive(self,archive_path):
        self._check_roots()
        source=Path(archive_path)
        if source.is_symlink() or not source.is_file() or source.stat().st_size>MAX_BYTES:
            raise PermissionError('Bounded regular package source required')
        if shutil.disk_usage(self.staging).free < 2*MAX_BYTES+128*CHUNK:
            raise OSError('Insufficient private package admission headroom')
        fd,temporary=tempfile.mkstemp(prefix='.fg-archive-',dir=self.staging)
        try:
            # Snapshot into private storage before parsing untrusted TAR metadata.
            with os.fdopen(fd,'wb') as out, source.open('rb') as stream:
                total=0
                while True:
                    block=stream.read(CHUNK)
                    if not block:break
                    total+=len(block)
                    if total>MAX_BYTES:raise ValueError('Package archive grew beyond budget')
                    out.write(block)
                out.flush();os.fsync(out.fileno())
            with tempfile.TemporaryDirectory(dir=self.staging) as directory:
                content=self._extract(temporary,Path(directory))
            digest=sha256(content.encode()).hexdigest()
            destination=self.staging/(digest+'.tar')
            try:os.link(temporary,destination)
            except FileExistsError:pass
            with tempfile.TemporaryDirectory(dir=self.staging) as directory:
                if self._extract(destination,Path(directory))!=content:
                    raise ValueError('Retained package mismatch')
            self.archives[digest]=destination
            return content
        finally:os.unlink(temporary)
    @contextmanager
    def _locked(self):
        path=self.path.parent/('.fg-package-'+sha256(self.resource.encode()).hexdigest()+'.lock')
        fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            if os.fstat(fd).st_nlink!=1:raise PermissionError('Private package lock required')
            fcntl.flock(fd,fcntl.LOCK_EX)
            yield
        finally:os.close(fd)
    def compare_and_swap(self,expected,content,*,operation_id):
        self._check_roots()
        with self._locked():
            return self._exchange(expected,content)
    def _exchange(self,expected,content):
        digest=sha256(content.encode()).hexdigest()
        archive=self.archives.get(digest,self.staging/(digest+'.tar'))
        if not archive.is_file() or archive.is_symlink():raise PermissionError('Trusted preflight package registration required')
        unchanged(expected,self.read(self.target))
        required=sum(item['size'] for item in json.loads(content)['files'].values())
        if shutil.disk_usage(self.staging).free < required+128*CHUNK:
            raise OSError('Insufficient private package exchange headroom')
        stage=Path(tempfile.mkdtemp(prefix='.fg-package-',dir=self.staging))
        try:
            if self._extract(archive,stage)!=content:raise ValueError('Registered package changed')
            unchanged(expected,self.read(self.target))
            libc=ctypes.CDLL(None,use_errno=True);rename=libc.renameat2
            rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
            rename.restype=ctypes.c_int
            for directory in [p for p in stage.rglob('*') if p.is_dir()]+[stage]:
                fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
                try:os.fsync(fd)
                finally:os.close(fd)
            if rename(-100,os.fsencode(stage),-100,os.fsencode(self.path),2):
                raise OSError('Atomic package exchange unavailable')
            for parent in (self.path.parent,self.staging):
                fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY)
                try:os.fsync(fd)
                finally:os.close(fd)
            return self.read(self.target)
        finally:shutil.rmtree(stage)
