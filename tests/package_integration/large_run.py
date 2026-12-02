"""512 MiB streaming encrypt/restore in a memory-bounded child; no provider call."""
import hashlib,json,os
from pathlib import Path
import resource
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from package_stream_backup import MAX_BYTES,CHUNK,encrypt_package,restore_package
resource.setrlimit(resource.RLIMIT_AS,(384*1024**2,384*1024**2))
start=time.monotonic()
with tempfile.TemporaryDirectory(prefix='fg-512m-') as directory:
    root=Path(directory);source=root/'source';encrypted=root/'ciphertext';restored=root/'restored'
    with source.open('wb') as stream:stream.truncate(MAX_BYTES)
    key=os.urandom(32)
    with source.open('rb') as src,encrypted.open('wb') as out:receipt=encrypt_package(src,out,key)
    with encrypted.open('rb') as src:actual=restore_package(src,restored,key,receipt)
    assert actual==receipt and restored.stat().st_size==MAX_BYTES
    digest=hashlib.sha256()
    with restored.open('rb') as stream:
        for block in iter(lambda:stream.read(CHUNK),b''):digest.update(block)
    assert digest.hexdigest()==receipt['sha256']
    report={'passed':True,'bytes':MAX_BYTES,'sha256':receipt['sha256'],'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'address_space_limit_mib':384,'seconds':round(time.monotonic()-start,3),'real_provider_calls':0}
    assert report['peak_rss_kib']<192*1024
    print(json.dumps(report,sort_keys=True))
