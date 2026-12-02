"""Offline native-capacity payload guards; never use SSH or live state."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import operations_oracle_application_capacity as launcher
from deployment import oracle_autofix_native_pilot as controller


class NativeApplicationCapacityGuards(unittest.TestCase):
    def request(self,archive=b'synthetic archive'):
        return {'revision':1,'candidate':'a'*40,'archive_sha256':sha256(archive).hexdigest(),
                'archive_bytes':len(archive),'files':1,'scope':'synthetic-100-customer-application-controller-only'}
    def test_pinned_launcher_compiles_and_carries_only_verified_archive(self):
        data=b'synthetic archive'
        with patch.object(launcher.subprocess,'run',return_value=subprocess.CompletedProcess([],0,data)):
            command,archive=launcher.prepare(Path(__file__).parent,self.request(data))
        self.assertEqual(archive,data);self.assertTrue(command.startswith('sudo -n python3 -c '))
        self.assertNotIn('secret',command)
    def test_changed_source_fails_before_ssh(self):
        with patch.object(launcher.subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'changed')):
            with self.assertRaises(ValueError):launcher.prepare(Path(__file__).parent,self.request())
    def test_invalid_or_expanded_request_fails_before_git_or_ssh(self):
        for change in ({'scope':'production'},{'candidate':'main'},{'archive_bytes':17*1024**2},
                       {'files':0},{'keys':'forbidden'},{'revision':True}):
            with self.subTest(change=change),patch.object(launcher.subprocess,'run') as git:
                with self.assertRaises(ValueError):launcher.prepare(Path(__file__).parent,self.request()|change)
                git.assert_not_called()
    def test_native_controller_still_refuses_non_root_before_any_temporary_file(self):
        with patch.object(controller.os,'geteuid',return_value=1000),patch.object(controller.tempfile,'TemporaryDirectory') as temp:
            with self.assertRaises(ValueError):controller.run(b'',capacity_profile=True,candidate='a'*40)
            temp.assert_not_called()


if __name__=='__main__':unittest.main()
