"""Offline payload/staged-native-proof validation, no root/network/service changes."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from deployment.oracle_operator_control import validate_upgrade,CAPACITY_PROOF_SOURCE
from deployment.oracle_operator_prepare import FILES

class OperatorUpgradeAuditTests(unittest.TestCase):
    def data(self):
        root=Path(__file__).parent
        accepted=json.loads((root/'deployment/operator-upgrade-predecessors.json').read_text())
        files={name:(root/name).read_text() for name in FILES}
        return {'action':'upgrade-isolated','files':files,
                'hashes':{n:hashlib.sha256(s.encode()).hexdigest() for n,s in files.items()},
                'accepted_installed_hashes':accepted['files'],'accepted_unit_hashes':accepted['units'],
                'unit':(root/'deployment/oracle-prepared/filip-guard-operator-monitor.service.example').read_text()}
    def test_exact_upgrade_payload_compiles_and_rejects_modified_source_or_unsafe_unit(self):
        data=self.data();validate_upgrade(data)
        changed=self.data();changed['files']['operations_alerting.py']+='\n# altered'
        with self.assertRaises(ValueError):validate_upgrade(changed)
        changed=self.data();changed['unit']=changed['unit'].replace('ProtectSystem=strict','ProtectSystem=false')
        with self.assertRaises(ValueError):validate_upgrade(changed)
        changed=self.data();changed['files']['other.py']='pass'
        with self.assertRaises(ValueError):validate_upgrade(changed)
    def test_staged_capacity_proof_runs_in_isolated_interpreter_without_live_sources(self):
        data=self.data()
        with tempfile.TemporaryDirectory() as name:
            stage=Path(name);stage.chmod(0o700)
            for path,text in data['files'].items():(stage/path).write_text(text)
            source='import sys,json,os\nfrom pathlib import Path\n'+CAPACITY_PROOF_SOURCE+'\nprint(json.dumps(observer_capacity_proof(Path(sys.argv[1]))))'
            result=subprocess.run([sys.executable,'-I','-B','-c',source,str(stage)],capture_output=True,text=True,timeout=45,check=False)
            self.assertEqual(result.returncode,0,result.stderr)
            proof=json.loads(result.stdout)
            self.assertEqual(proof['customers'],100);self.assertEqual(proof['incidents_detected'],100)
            self.assertEqual(proof['synthetic_alert_transitions'],21)
            self.assertEqual(proof['real_ai_calls'],0);self.assertEqual(proof['smtp_messages'],0);self.assertEqual(proof['b2_calls'],0)
            self.assertEqual(sorted(p.name for p in stage.iterdir()),sorted(data['files']))

    def test_virtual_address_reservation_does_not_get_mistaken_for_physical_memory(self):
        data=self.data()
        with tempfile.TemporaryDirectory() as name:
            stage=Path(name);stage.chmod(0o700)
            for path,text in data['files'].items():(stage/path).write_text(text)
            source='import sys,json,os,mmap\nfrom pathlib import Path\nreservation=mmap.mmap(-1,256*1024**2)\n'+CAPACITY_PROOF_SOURCE+'\nprint(json.dumps(observer_capacity_proof(Path(sys.argv[1]))))'
            result=subprocess.run([sys.executable,'-I','-B','-c',source,str(stage)],capture_output=True,text=True,timeout=45,check=False)
            self.assertEqual(result.returncode,0,result.stderr)
            proof=json.loads(result.stdout)
            self.assertLess(proof['peak_rss_kib'],128*1024)
            self.assertEqual(proof['customers'],100)

    def test_inherited_parent_rusage_does_not_create_false_worker_memory_failure(self):
        data=self.data()
        with tempfile.TemporaryDirectory() as name:
            stage=Path(name);stage.chmod(0o700)
            for path,text in data['files'].items():(stage/path).write_text(text)
            # Reproduce Linux's inherited pre-exec rusage high-water mark while
            # the measured worker itself remains small. No Oracle resources.
            parent="import subprocess,sys\nblock=bytearray(140*1024**2)\ndel block\nworker="+repr('import sys,json,os\nfrom pathlib import Path\n'+CAPACITY_PROOF_SOURCE+'\nprint(json.dumps(observer_capacity_proof(Path(sys.argv[1]))))')+"\nr=subprocess.run([sys.executable,'-I','-B','-c',worker,sys.argv[1]],capture_output=True,text=True)\nprint(r.stdout,end='');print(r.stderr,end='',file=sys.stderr);sys.exit(r.returncode)"
            result=subprocess.run([sys.executable,'-I','-B','-c',parent,str(stage)],capture_output=True,text=True,timeout=45)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertLess(json.loads(result.stdout)['peak_rss_kib'],128*1024)
