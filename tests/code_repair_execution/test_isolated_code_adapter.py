"""Actual namespace/seccomp execution; no fallback to host execution allowed."""
import os
from pathlib import Path
import tempfile
import unittest

from isolated_code_adapter import NamespacePythonSandbox, IsolatedCodeAdapter
from wordpress_revision_guard import RevisionMismatchError


class IsolatedCodeAdapterTests(unittest.TestCase):
    def test_aggregate_scratch_and_other_mounts_are_bounded(self):
        source='''import os
def fill():
 total=0
 try:
  for index in range(40):
   with open('/tmp/item'+str(index),'wb') as stream:
    stream.write(b'x'*(1024*1024))
   total+=1
 except OSError:pass
 blocked=[]
 for path in ('/outside','/dev/outside','/work/outside'):
  try:open(path,'w').close();blocked.append(False)
  except OSError:blocked.append(True)
 return [total,blocked]
'''
        result=NamespacePythonSandbox().call(source,'fill')['returned']
        self.assertLessEqual(result[0],16)
        self.assertEqual(result[1],[True,True,True])

    def test_infinite_candidate_hits_wall_deadline(self):
        result=NamespacePythonSandbox(seconds=1).call('def hang():\n while True: pass\n','hang')
        self.assertEqual(result,{'sandbox_status':'timeout'})

    def test_candidate_cannot_read_host_workspace_or_inherit_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            private=Path(directory)/'canary';private.write_text('private-fixture')
            code='import os\ndef inspect_host():\n return [os.path.exists('+repr(str(private))+'),os.getenv("FG_CODE_CANARY")]\n'
            from unittest.mock import patch
            with patch.dict(os.environ,{'FG_CODE_CANARY':'private-fixture'}):
                result=NamespacePythonSandbox().call(code,'inspect_host')
            self.assertEqual(result['returned'],[False,None])

    def test_network_and_process_creation_are_denied(self):
        for source in ('import socket\ndef attempt():\n return socket.socket()\n',
                       'import os\ndef attempt():\n return os.fork()\n'):
            result=NamespacePythonSandbox().call(source,'attempt')
            self.assertEqual(result['error_type'],'PermissionError')

    def test_read_only_source_and_runtime(self):
        result=NamespacePythonSandbox().call('def attempt():\n return open("/work/site_logic.py","w").write("changed")\n','attempt')
        self.assertIn(result['error_type'],('OSError','PermissionError'))

    def test_missing_isolation_never_falls_back_to_host(self):
        from unittest.mock import patch
        from isolated_code_adapter import SandboxUnavailable
        with patch('isolated_code_adapter.shutil.which',return_value=None):
            with self.assertRaises(SandboxUnavailable):NamespacePythonSandbox().call('def x(): return 1','x')

    def test_atomic_disposable_update_detects_stale_snapshot_and_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'site_logic.py';path.write_text('def x(): return 1');path.chmod(0o600)
            adapter=IsolatedCodeAdapter(directory);before=adapter.read(adapter.target)
            after=adapter.compare_and_swap(before,'def x(): return 2',operation_id='fixture')
            self.assertNotEqual(before.revision,after.revision)
            with self.assertRaises(RevisionMismatchError):adapter.compare_and_swap(before,'bad',operation_id='stale')
            with self.assertRaises(PermissionError):adapter.read(adapter.target|{'resource':'../outside'})
