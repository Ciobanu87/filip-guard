import io
import os
from pathlib import Path
import tempfile
import unittest
from common_autofix import CommonAutoFix
from package_directory_adapter import PackageDirectoryAdapter
from package_external_backup import VerifiedPackageBackups
from package_stream_backup import encrypt_package, restore_package
from test_common_autofix import ObjectStore


class PackagePipelineTests(unittest.TestCase):
    def exercise(self, force=False, store=None):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);plugin=root/'plugin';plugin.mkdir();stage=root/'stage';stage.mkdir(mode=0o700)
            (plugin/'plugin.php').write_bytes(b'old php');(plugin/'binary.dat').write_bytes(os.urandom(3*1024*1024))
            adapter=PackageDirectoryAdapter(plugin,stage,origin='https://package.test',resource='plugin')
            old=adapter.read(adapter.target)
            candidate_root=root/'candidate';candidate_root.mkdir();(candidate_root/'plugin.php').write_bytes(b'new php')
            (candidate_root/'binary.dat').write_bytes(b'new binary')
            candidate_adapter=PackageDirectoryAdapter(candidate_root,stage,origin=adapter.origin,resource='plugin')
            archive=root/'candidate.tar';candidate_adapter.export(candidate_adapter.read(candidate_adapter.target).content,archive)
            candidate=adapter.register_archive(archive)
            key=os.urandom(32)
            backups=VerifiedPackageBackups(root,adapter.origin,store or ObjectStore(),lambda _:key,
                                            exporter=adapter.export,importer=adapter.register_archive)
            checks=[]
            def verify(before,written,phase):
                checks.append(phase)
                self.assertEqual(adapter.read(adapter.target).content,old.content if phase=='rollback' else candidate)
                return phase=='rollback' or not force
            engine=CommonAutoFix(root/'engine.sqlite',backups,adapter,verify,authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
            identity={'actor':7,'session':'s'*43}
            plan=engine.propose(adapter.target,candidate,{'independent_preflight':True,'scope':'private package'},**identity)
            with self.assertRaises(PermissionError):engine.approve(plan['plan_id'],**identity)
            token=engine.approve(plan['plan_id'],confirmed=True,**identity)
            result=engine.apply(plan['plan_id'],token,**identity)
            self.assertEqual(result['status'],'rolled_back' if force else 'applied')
            self.assertEqual(backups.get_backup(result['backup_id'])['content'],old.content)
            self.assertEqual(engine.apply(plan['plan_id'],token,**identity),result)
            return result
    def test_complete_binary_package_engine_apply(self):self.exercise()
    def test_complete_binary_package_engine_rollback(self):self.exercise(True)
    def test_short_reads_and_short_writes_are_supported(self):
        class ShortReader(io.BytesIO):
            def read(self,n):return super().read(min(n,7))
        class ShortWriter(io.BytesIO):
            def write(self,data):return super().write(data[:5])
        key=os.urandom(32);encrypted=ShortWriter();data=b'binary\0'*4096
        receipt=encrypt_package(ShortReader(data),encrypted,key)
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'restore'
            restore_package(ShortReader(encrypted.getvalue()),target,key,receipt)
            self.assertEqual(target.read_bytes(),data)
    def test_missing_part_never_clears_backup_hold(self):
        import sqlite3
        class FailedStore(ObjectStore):
            def put(self,key,data):super().put(key,data);raise TimeoutError('synthetic unknown upload')
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=FailedStore();key=os.urandom(32)
            def export(content,path):path.write_bytes(b'synthetic archive')
            backups=VerifiedPackageBackups(root,'https://package.test',store,lambda _:key,
                                          exporter=export,importer=lambda path:'manifest')
            with self.assertRaises(TimeoutError):backups.create_backup('https://package.test',1,'manifest')
            with sqlite3.connect(backups.journal) as db:
                self.assertEqual(db.execute('SELECT state FROM packages').fetchone()[0],'uncertain')
            with self.assertRaises(PermissionError):backups.create_backup('https://package.test',1,'manifest')
            self.assertEqual(len(store.objects),1)

    def test_retained_key_id_recovers_backup_after_active_key_changes(self):
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=ObjectStore();keys={'old':os.urandom(32),'new':os.urandom(32)}
            data=b'original binary package';content=sha256(data).hexdigest()
            def export(metadata,path):
                self.assertEqual(metadata,content);path.write_bytes(data)
            def recover(path):return sha256(path.read_bytes()).hexdigest()
            old=VerifiedPackageBackups(root,'https://package.test',store,keys.__getitem__,exporter=export,importer=recover,key_id='old')
            identifier=old.create_backup('https://package.test',1,content)
            new=VerifiedPackageBackups(root,'https://package.test',store,keys.__getitem__,exporter=export,importer=recover,key_id='new')
            self.assertEqual(new.get_backup(identifier)['content'],content)

    def test_file_growth_during_manifest_read_is_rejected(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);plugin=root/'plugin';plugin.mkdir();stage=root/'stage';stage.mkdir(mode=0o700)
            source=plugin/'plugin.php';source.write_bytes(b'old')
            adapter=PackageDirectoryAdapter(plugin,stage,origin='https://package.test',resource='plugin')
            original_open=Path.open;grown=[False]
            def opened(path,*args,**kwargs):
                if path==source and args and args[0]=='rb' and not grown[0]:
                    grown[0]=True;source.write_bytes(b'new and larger contents')
                return original_open(path,*args,**kwargs)
            with patch.object(Path,'open',opened):
                with self.assertRaises(PermissionError):adapter.read(adapter.target)

    def test_extended_tar_metadata_is_rejected_before_unpacking(self):
        import tarfile
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);plugin=root/'plugin';plugin.mkdir();(plugin/'plugin.php').write_bytes(b'old')
            stage=root/'stage';stage.mkdir(mode=0o700)
            adapter=PackageDirectoryAdapter(plugin,stage,origin='https://package.test',resource='plugin')
            info=tarfile.TarInfo('extended');info.type=tarfile.XHDTYPE;info.size=512*1024*1024
            archive=root/'untrusted.tar';archive.write_bytes(info.tobuf(format=tarfile.USTAR_FORMAT))
            with self.assertRaises(PermissionError):adapter.register_archive(archive)
            self.assertEqual((plugin/'plugin.php').read_bytes(),b'old')

    def test_inventory_budget_precedes_source_file_reads(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);plugin=root/'plugin';plugin.mkdir();stage=root/'stage';stage.mkdir(mode=0o700)
            for index in range(8193):(plugin/str(index)).touch()
            adapter=PackageDirectoryAdapter(plugin,stage,origin='https://package.test',resource='plugin')
            with patch.object(Path,'open',side_effect=AssertionError('Source file read before inventory admission')):
                with self.assertRaises(ValueError):adapter.read(adapter.target)
