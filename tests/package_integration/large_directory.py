"""Near-512 MiB directory package: real AutoFix backup/apply/forced rollback."""
import json,os,resource,sys,tempfile,time
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[2]),str(Path(__file__).resolve().parent)]
from common_autofix import CommonAutoFix
from package_directory_adapter import PackageDirectoryAdapter
from package_external_backup import VerifiedPackageBackups
from package_stream_backup import MAX_BYTES
resource.setrlimit(resource.RLIMIT_AS,(384*1024**2,384*1024**2))
start=time.monotonic()
with tempfile.TemporaryDirectory(prefix='fg-large-directory-') as directory:
    root=Path(directory);plugin=root/'plugin';plugin.mkdir();stage=root/'stage';stage.mkdir(mode=0o700)
    (plugin/'plugin.php').write_text('<?php // old synthetic plugin')
    with (plugin/'assets.bin').open('wb') as stream:stream.truncate(MAX_BYTES-20480)
    adapter=PackageDirectoryAdapter(plugin,stage,origin='https://large-package.test',resource='synthetic-plugin')
    original=adapter.read(adapter.target)
    candidate_root=root/'candidate';candidate_root.mkdir();(candidate_root/'plugin.php').write_text('<?php // new synthetic plugin')
    candidate_adapter=PackageDirectoryAdapter(candidate_root,stage,origin=adapter.origin,resource=adapter.resource)
    candidate_tar=root/'candidate.tar';candidate_adapter.export(candidate_adapter.read(candidate_adapter.target).content,candidate_tar)
    candidate=adapter.register_archive(candidate_tar)
    objects=root/'objects';objects.mkdir(mode=0o700)
    class Store:
        def put(self,key,data):(objects/key).write_bytes(data)
        def get(self,key):return (objects/key).read_bytes()
    key=os.urandom(32)
    backups=VerifiedPackageBackups(root,adapter.origin,Store(),lambda _:key,exporter=adapter.export,importer=adapter.register_archive)
    orders=root/'new-orders';orders.write_text('synthetic newer order retained')
    def verify(before,written,phase):
        assert adapter.read(adapter.target).content==(original.content if phase=='rollback' else candidate)
        assert orders.read_text()=='synthetic newer order retained'
        return phase=='rollback'
    engine=CommonAutoFix(root/'engine.sqlite',backups,adapter,verify,authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
    identity={'actor':7,'session':'s'*43}
    plan=engine.propose(adapter.target,candidate,{'scope':'synthetic large binary package'},**identity)
    token=engine.approve(plan['plan_id'],confirmed=True,**identity)
    result=engine.apply(plan['plan_id'],token,**identity)
    assert result['status']=='rolled_back'
    assert adapter.read(adapter.target).content==original.content
    assert engine.apply(plan['plan_id'],token,**identity)==result
    report={'passed':True,'status':result['status'],'binary_asset_bytes':MAX_BYTES-20480,'package_budget_bytes':MAX_BYTES,
            'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'seconds':round(time.monotonic()-start,3),
            'storage':'private filesystem objects; no cloud API','scope':'generic directory package, not remote WordPress'}
    assert report['peak_rss_kib']<192*1024
    print(json.dumps(report,sort_keys=True))
