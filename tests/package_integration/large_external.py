"""512 MiB through existing ciphertext object-store interface, no cloud default."""
import hashlib,json,os
from pathlib import Path
import resource
import shutil
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from package_stream_backup import MAX_BYTES,CHUNK
from package_external_backup import VerifiedPackageBackups


def exercise(store):
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='fg-512-external-') as directory:
        root=Path(directory);source=root/'source'
        with source.open('wb') as stream:stream.truncate(MAX_BYTES)
        content=json.dumps({'size':MAX_BYTES,'sha256':'9acca8e8c22201155389f65abbf6bc9723edc7384ead80503839f49dcc56d767'},sort_keys=True)
        def export(metadata,destination):
            assert metadata==content
            with source.open('rb') as src,Path(destination).open('xb') as out:shutil.copyfileobj(src,out,CHUNK)
        def recover(path):
            digest=hashlib.sha256()
            with path.open('rb') as src:
                for block in iter(lambda:src.read(CHUNK),b''):digest.update(block)
            return json.dumps({'size':path.stat().st_size,'sha256':digest.hexdigest()},sort_keys=True)
        key=os.urandom(32)
        backups=VerifiedPackageBackups(root,'https://large.test',store,lambda _:key,exporter=export,importer=recover)
        identifier=backups.create_backup('https://large.test',1,content)
        assert backups.get_backup(identifier)['content']==content
        report={'passed':True,'bytes':MAX_BYTES,'seconds':round(time.monotonic()-start,3),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
        return report


if __name__=='__main__':
    resource.setrlimit(resource.RLIMIT_AS,(384*1024**2,384*1024**2))
    with tempfile.TemporaryDirectory() as directory:
        class Store:
            def put(self,key,data):(Path(directory)/key).write_bytes(data)
            def get(self,key):return (Path(directory)/key).read_bytes()
        report=exercise(Store());assert report['peak_rss_kib']<192*1024
        report['storage']='private local filesystem objects, not S3/B2'
        print(json.dumps(report,sort_keys=True))
