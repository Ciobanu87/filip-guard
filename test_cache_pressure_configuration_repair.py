"""OPS-003: actual bounded derived files; disposable lab, never host cleanup."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from common_autofix import CommonAutoFix,canonical
from isolated_data_adapters import IsolatedJSONConfigurationAdapter
from maintenance_benchmark import EphemeralCiphertextStore
from verified_external_backups import VerifiedExternalBackups


class CachePressureRepairTests(unittest.TestCase):
    def run_case(self,*,fail=False):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);config=root/'site_config.json'
            original=canonical({'cache_bytes':0});candidate=canonical({'cache_bytes':2048})
            config.write_text(original);config.chmod(0o600)
            cache=root/'derived';cache.mkdir(mode=0o700)
            database=root/'business.sqlite'
            with sqlite3.connect(database) as db:
                db.execute('CREATE TABLE transactions(id INTEGER PRIMARY KEY,kind TEXT,payload TEXT)')
                db.execute("INSERT INTO transactions VALUES(1,'order','original')")
            database.chmod(0o600)
            def render(number,*,cache_dir=cache,configuration=config):
                # Fixed trusted fixture: a zero setting disables its cache cap.
                # No traversal, discovery, symlinks or customer roots are used.
                with sqlite3.connect(database) as db:rows=db.execute('SELECT * FROM transactions ORDER BY id').fetchall()
                content=(canonical(rows)+' '*1024).encode()[:1024]
                path=cache_dir/(str(number)+'.cache');path.write_bytes(content)
                limit=json.loads(configuration.read_text())['cache_bytes']
                if type(limit) is not int or limit<0:raise ValueError('Fixed nonnegative cache limit required')
                files=sorted(cache_dir.iterdir(),key=lambda p:int(p.stem))
                if any(p.is_symlink() or not p.is_file() for p in files):raise ValueError('Derived regular files only')
                total=sum(p.stat().st_size for p in files)
                for path in files:
                    if not limit or total<=limit:break
                    total-=path.stat().st_size;path.unlink()
                return rows
            def usage():return sum(p.stat().st_size for p in cache.iterdir())
            for i in range(10):render(i)
            self.assertEqual(usage(),10240)
            # Separate directory with the same trusted runtime and candidate
            # settings independently establishes the target limit.
            probe=root/'preflight';probe.mkdir(mode=0o700)
            pre_config=probe/'site_config.json';pre_config.write_text(candidate);pre_config.chmod(0o600)
            pre_cache=probe/'derived';pre_cache.mkdir(mode=0o700)
            for i in range(10):self.assertEqual(render(i,cache_dir=pre_cache,configuration=pre_config),[(1,'order','original')])
            self.assertLessEqual(sum(p.stat().st_size for p in pre_cache.iterdir()),2048)
            self.assertEqual(usage(),10240)
            adapter=IsolatedJSONConfigurationAdapter(root)
            key=os.urandom(32)
            backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite',adapter.origin,
                EphemeralCiphertextStore(),lambda _:key,key_id='synthetic-cache-config')
            identity={'actor':7,'session':'s'*43}
            added=[False]
            def verify(before,written,phase):
                if phase!='rollback' and not added[0]:
                    with sqlite3.connect(database) as db:db.execute("INSERT INTO transactions VALUES(2,'reservation','new'),(3,'payment','new')")
                    added[0]=True
                expected=[(1,'order','original'),(2,'reservation','new'),(3,'payment','new')]
                rows=render(100 if phase!='rollback' else 101)
                self.assertEqual(rows,expected)
                self.assertEqual(render(102 if phase!='rollback' else 103),expected)
                # Cache misses rebuild from authoritative data, not from an
                # old snapshot. Only the derived lab cache is evicted.
                if phase=='rollback':return config.read_text()==original and usage()>2048
                self.assertLessEqual(usage(),2048)
                self.assertTrue(all(b'reservation' in p.read_bytes() and b'payment' in p.read_bytes() for p in cache.iterdir()))
                return not fail
            engine=CommonAutoFix(root/'plans.sqlite',backups,adapter,verify,
                authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
            plan=engine.propose(adapter.target,candidate,{'cause':'Zero disables the reviewed derived-cache size cap',
                'scope':'disposable-derived-cache-config-only','customer_data_cleanup':False},**identity)
            with self.assertRaises(PermissionError):engine.approve(plan['plan_id'],**identity)
            self.assertEqual(usage(),10240)
            token=engine.approve(plan['plan_id'],confirmed=True,**identity)
            result=engine.apply(plan['plan_id'],token,**identity)
            self.assertEqual(result['status'],'rolled_back' if fail else 'applied')
            self.assertEqual(backups.get_backup(result['backup_id'])['content'],original)
            self.assertEqual(engine.apply(plan['plan_id'],token,**identity),result)
            with sqlite3.connect(database) as db:self.assertEqual(db.execute('SELECT count(*) FROM transactions').fetchone()[0],3)
    def test_ops003_cache_cap_repair_preserves_new_transactions(self):self.run_case()
    def test_ops003_source_rollback_preserves_regenerated_cache_and_new_transactions(self):self.run_case(fail=True)


if __name__=='__main__':unittest.main()
