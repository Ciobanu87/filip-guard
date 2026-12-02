"""OPS-002: staged loopback TLS renewal-name repair, no public CA/ACME."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from common_autofix import CommonAutoFix,canonical
from isolated_data_adapters import IsolatedJSONConfigurationAdapter
from maintenance_benchmark import EphemeralCiphertextStore
from verified_external_backups import VerifiedExternalBackups
import test_wordpress_https_tls as tls_fixture


@unittest.skipUnless(shutil.which('openssl'),'TLS fixture requires existing OpenSSL')
class CertificateRenewalRepairTests(unittest.TestCase):
    def run_case(self,*,fail=False):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);config=root/'site_config.json'
            original=canonical({'renewal_name':'wrong.test'});candidate=canonical({'renewal_name':'example.test'})
            config.write_text(original);config.chmod(0o600)
            self.key=root/'server.key';self.cert=root/'server.pem'
            subprocess.run(['openssl','genpkey','-algorithm','EC','-pkeyopt','ec_paramgen_curve:prime256v1','-out',str(self.key)],check=True,capture_output=True,timeout=10)
            self.key.chmod(0o600);key_before=self.key.read_bytes()
            database=root/'business.sqlite'
            with sqlite3.connect(database) as db:
                db.execute('CREATE TABLE transactions(id INTEGER PRIMARY KEY,kind TEXT)')
                db.execute("INSERT INTO transactions VALUES(1,'order')")
            def renew(path,destination):
                host=json.loads(path.read_text())['renewal_name']
                if host not in ('example.test','wrong.test'):raise ValueError('Fixed test SAN required')
                subprocess.run(['openssl','req','-new','-x509','-key',str(self.key),'-days','1',
                    '-subj','/CN='+host,'-addext','subjectAltName=DNS:'+host,'-out',str(destination)],
                    check=True,capture_output=True,timeout=10)
            def check():
                with sqlite3.connect(database) as db:rows=db.execute('SELECT * FROM transactions ORDER BY id').fetchall()
                body=canonical(rows).encode();response=b'HTTP/1.1 200 OK\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body
                result,_=tls_fixture.TestLocalHTTPSTransport.exchange(self,response)
                self.assertEqual(self.key.read_bytes(),key_before)
                return result.endswith(body)
            renew(config,self.cert)
            with self.assertRaises(ConnectionError):check()
            probe=root/'preflight.json';probe.write_text(candidate);probe.chmod(0o600)
            renew(probe,self.cert);self.assertTrue(check())
            renew(config,self.cert)
            adapter=IsolatedJSONConfigurationAdapter(root);key=os.urandom(32)
            backups=VerifiedExternalBackups(root/'backups.sqlite',root/'receipts.sqlite',adapter.origin,
                EphemeralCiphertextStore(),lambda _:key,key_id='synthetic-renewal-settings')
            identity={'actor':7,'session':'s'*43};cert_repaired=[None]
            def verify(before,written,phase):
                if phase=='rollback':
                    # Never replace the now valid certificate with the defective
                    # one merely to roll back a settings resource.
                    self.assertEqual(self.cert.read_bytes(),cert_repaired[0])
                    return config.read_text()==original and check()
                with sqlite3.connect(database) as db:db.execute("INSERT INTO transactions VALUES(2,'reservation'),(3,'payment')")
                renew(config,self.cert);self.assertTrue(check());cert_repaired[0]=self.cert.read_bytes()
                return not fail
            engine=CommonAutoFix(root/'plans.sqlite',backups,adapter,verify,
                authorize=lambda a,s,t:a==7 and s=='s'*43 and t==adapter.target)
            plan=engine.propose(adapter.target,candidate,{'cause':'Renewal SAN names the wrong staged virtual host',
                'scope':'fixed-loopback-self-signed-renewal-lab-no-public-CA'},**identity)
            with self.assertRaises(PermissionError):engine.approve(plan['plan_id'],**identity)
            token=engine.approve(plan['plan_id'],confirmed=True,**identity)
            result=engine.apply(plan['plan_id'],token,**identity)
            self.assertEqual(result['status'],'rolled_back' if fail else 'applied')
            self.assertEqual(backups.get_backup(result['backup_id'])['content'],original)
            self.assertEqual(engine.apply(plan['plan_id'],token,**identity),result)
            self.assertTrue(check())
            with sqlite3.connect(database) as db:self.assertEqual(db.execute('SELECT count(*) FROM transactions').fetchone()[0],3)
    def test_ops002_staged_renewal_repairs_SAN_and_preserves_key_and_transactions(self):self.run_case()
    def test_ops002_config_rollback_retains_valid_certificate_and_new_transactions(self):self.run_case(fail=True)


if __name__=='__main__':unittest.main()
