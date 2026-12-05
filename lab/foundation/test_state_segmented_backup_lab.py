import json, os, resource, sqlite3, tempfile, time, unittest
from pathlib import Path
from hashlib import sha256
from cryptography.exceptions import InvalidTag
from unittest.mock import patch
import state_segmented_backup_lab as lab
from state_segmented_backup_lab import export_synthetic_snapshot, restore_synthetic_snapshot

KEY=b'k'*32  # Synthetic lab key only.
SCOPE='synthetic-state'
GENERATION='0123456789abcdef0123456789abcdef'
CAPTURED_AT_NS=1796428800000000000

class TestSegmentedSnapshot(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.source=self.root/'source';self.source.mkdir(mode=0o700)
        self.bundle=self.root/'bundle';self.restore=self.root/'restore'
    def fixture(self,rows=10):
        path=self.source/'monitor.sqlite'
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE fg_snapshot_checkpoint(generation TEXT NOT NULL,captured_at_ns INTEGER NOT NULL)')
            db.execute('INSERT INTO fg_snapshot_checkpoint VALUES(?,?)',(GENERATION,CAPTURED_AT_NS))
            db.execute('CREATE TABLE reports(site INTEGER,day INTEGER,payload TEXT)')
            db.executemany('INSERT INTO reports VALUES(?,?,?)',((i%100,i//2400,'x'*5120) for i in range(rows)))
        db.close();os.chmod(path,0o600)
        path=self.source/'audit.sqlite'
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE fg_snapshot_checkpoint(generation TEXT NOT NULL,captured_at_ns INTEGER NOT NULL)')
            db.execute('INSERT INTO fg_snapshot_checkpoint VALUES(?,?)',(GENERATION,CAPTURED_AT_NS))
            db.execute('CREATE TABLE audit(event TEXT)');db.execute('INSERT INTO audit VALUES(?)',('synthetic-accepted-event',))
        db.close();os.chmod(path,0o600)
    def export(self):self.receipt=export_synthetic_snapshot(self.source,self.bundle,KEY,SCOPE);return self.receipt
    def recover(self):return restore_synthetic_snapshot(self.bundle,self.restore,KEY,SCOPE,expected_manifest_sha256=self.receipt['manifest_sha256'])
    def test_day3_100_sites_restorable_beyond_32_mib(self):
        self.fixture(7200);plain=sum(p.stat().st_size for p in self.source.iterdir());self.assertGreater(plain,32*1024*1024)
        start=time.perf_counter();cpu=time.process_time();result=self.export();export_ms=(time.perf_counter()-start)*1000
        start=time.perf_counter();recovered=self.recover();restore_ms=(time.perf_counter()-start)*1000
        self.assertEqual(result,recovered);self.assertEqual(result['plaintext_bytes'],plain);self.assertFalse(result['runtime_resume_authorized'])
        self.assertEqual(result['checkpoint_generation'],GENERATION)
        for name in ('monitor.sqlite','audit.sqlite'):
            self.assertEqual(sha256((self.source/name).read_bytes()).digest(),sha256((self.restore/name).read_bytes()).digest())
        with sqlite3.connect(self.restore/'monitor.sqlite') as db:self.assertEqual(db.execute('SELECT count(*) FROM reports').fetchone()[0],7200)
        db.close()
        with sqlite3.connect(self.restore/'audit.sqlite') as db:self.assertEqual(db.execute('SELECT event FROM audit').fetchone()[0],'synthetic-accepted-event')
        db.close();self.assertTrue((self.restore/'FG-RESTORE-REVIEW-REQUIRED').is_file())
        print('SYNTHETIC_DAY3_EVIDENCE='+json.dumps({'sites':100,'rows':7200,'plaintext_bytes':plain,'encrypted_bundle_bytes':sum(p.stat().st_size for p in self.bundle.iterdir()),'export_with_readback_ms':round(export_ms,3),'restore_ms':round(restore_ms,3),'cpu_ms_including_test_verification':round((time.process_time()-cpu)*1000,3),'peak_process_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'all_rows_and_audit_verified':True,'runtime_resume_authorized':False}))
    def test_wrong_scope_rejected_no_destination(self):
        self.fixture();self.export()
        with self.assertRaises(InvalidTag):restore_synthetic_snapshot(self.bundle,self.restore,KEY,'synthetic-other',expected_manifest_sha256=self.receipt['manifest_sha256'])
        self.assertFalse(self.restore.exists())
    def test_wrong_key_rejected(self):
        self.fixture();self.export()
        with self.assertRaises(InvalidTag):restore_synthetic_snapshot(self.bundle,self.restore,b'z'*32,SCOPE,expected_manifest_sha256=self.receipt['manifest_sha256'])
        self.assertFalse(self.restore.exists())
    def test_corrupt_segment_never_publishes_restore(self):
        self.fixture();self.export();p=self.bundle/'part-0000.enc'
        with p.open('r+b') as f:f.seek(40);b=f.read(1);f.seek(40);f.write(bytes([b[0]^1]))
        with self.assertRaises((InvalidTag,ValueError)):self.recover()
        self.assertFalse(self.restore.exists())
    def test_incomplete_bundle_rejected(self):
        self.fixture();self.export();(self.bundle/'COMPLETE').unlink()
        with self.assertRaises(ValueError):self.recover()
        self.assertFalse(self.restore.exists())
    def test_existing_restore_never_overwritten(self):
        self.fixture();self.export();self.restore.mkdir();(self.restore/'sentinel').write_text('keep')
        with self.assertRaises(FileExistsError):self.recover()
        self.assertEqual((self.restore/'sentinel').read_text(),'keep')
    def test_open_sidecar_snapshot_rejected(self):
        self.fixture();(self.source/'monitor.sqlite-wal').touch()
        with self.assertRaises(ValueError):self.export()
        self.assertFalse(self.bundle.exists())
    def test_manifest_corruption_rejected(self):
        self.fixture();self.export();p=self.bundle/'manifest.enc'
        with p.open('r+b') as f:f.seek(20);b=f.read(1);f.seek(20);f.write(bytes([b[0]^1]))
        with self.assertRaises(ValueError):self.recover()
        self.assertFalse(self.restore.exists())
    def test_snapshot_mutation_during_export_rejected(self):
        self.fixture();encrypt=lab.encrypt_package
        def changed(*args,**kwargs):
            receipt=encrypt(*args,**kwargs)
            with sqlite3.connect(self.source/'audit.sqlite') as db:db.execute('INSERT INTO audit VALUES(?)',('new-synthetic-event',))
            db.close();return receipt
        with patch.object(lab,'encrypt_package',side_effect=changed):
            with self.assertRaises(ValueError):self.export()
        self.assertFalse(self.bundle.exists())
    def test_existing_bundle_never_overwritten(self):
        self.fixture();self.bundle.mkdir();(self.bundle/'sentinel').write_text('keep')
        with self.assertRaises(FileExistsError):self.export()
        self.assertEqual((self.bundle/'sentinel').read_text(),'keep')
    def test_valid_same_scope_bundle_substitution_rejected(self):
        self.fixture();self.export();other=self.root/'other'
        old=self.receipt['manifest_sha256'];export_synthetic_snapshot(self.source,other,KEY,SCOPE)
        with self.assertRaises(ValueError):restore_synthetic_snapshot(other,self.restore,KEY,SCOPE,expected_manifest_sha256=old)
        self.assertFalse(self.restore.exists())
    def test_individually_valid_databases_from_different_generations_rejected(self):
        self.fixture()
        with sqlite3.connect(self.source/'audit.sqlite') as db:
            db.execute('UPDATE fg_snapshot_checkpoint SET generation=?',('fedcba9876543210fedcba9876543210',))
        with self.assertRaisesRegex(ValueError,'cross-database checkpoint mismatch'):self.export()
        self.assertFalse(self.bundle.exists())
    def test_ambiguous_checkpoint_rejected(self):
        self.fixture()
        with sqlite3.connect(self.source/'audit.sqlite') as db:
            db.execute('INSERT INTO fg_snapshot_checkpoint VALUES(?,?)',(GENERATION,CAPTURED_AT_NS))
        with self.assertRaisesRegex(ValueError,'single snapshot checkpoint required'):self.export()
        self.assertFalse(self.bundle.exists())
    def test_missing_checkpoint_rejected(self):
        self.fixture()
        with sqlite3.connect(self.source/'audit.sqlite') as db:db.execute('DROP TABLE fg_snapshot_checkpoint')
        with self.assertRaisesRegex(ValueError,'snapshot checkpoint missing'):self.export()
        self.assertFalse(self.bundle.exists())

if __name__=='__main__':unittest.main()
