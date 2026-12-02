import tempfile
import json
import subprocess
import sys
import unittest
from pathlib import Path
from package_directory_adapter import PackageDirectoryAdapter


class PackageRootIntegrityTests(unittest.TestCase):
    def test_replaced_target_symlink_is_rejected_before_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = root/'plugin'; plugin.mkdir()
            stage = root/'stage'; stage.mkdir(mode=0o700)
            (plugin/'plugin.php').write_bytes(b'old')
            adapter = PackageDirectoryAdapter(plugin, stage, origin='https://root.test', resource='plugin')
            plugin.rename(root/'original')
            outside = root/'outside'; outside.mkdir()
            (outside/'private.txt').write_bytes(b'must never become a package snapshot')
            plugin.symlink_to(outside, target_is_directory=True)
            with self.assertRaises(PermissionError):
                adapter.read(adapter.target)

    def test_replaced_staging_is_rejected_before_candidate_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = root/'plugin'; plugin.mkdir()
            stage = root/'stage'; stage.mkdir(mode=0o700)
            (plugin/'plugin.php').write_bytes(b'old')
            adapter = PackageDirectoryAdapter(plugin, stage, origin='https://root.test', resource='plugin')
            archive = root/'source.tar'
            adapter.export(adapter.read(adapter.target).content, archive)
            stage.rename(root/'original-stage')
            stage.mkdir(mode=0o700)
            with self.assertRaises(PermissionError):
                adapter.register_archive(archive)
            self.assertEqual(list(stage.iterdir()), [])

    def test_staging_inside_plugin_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            plugin = Path(directory)/'plugin'; plugin.mkdir()
            stage = plugin/'private-backups'; stage.mkdir(mode=0o700)
            (plugin/'plugin.php').write_bytes(b'old')
            with self.assertRaises(PermissionError):
                PackageDirectoryAdapter(plugin, stage, origin='https://root.test', resource='plugin')


class PackageCrashProcessTests(unittest.TestCase):
    def test_real_process_termination_retains_backup_and_prevents_replay(self):
        script = Path(__file__).parent/'tests/package_integration/crash_recovery.py'
        result = subprocess.run([sys.executable, str(script)], capture_output=True,
                                text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr)
        line = next(line for line in result.stdout.splitlines()
                    if line.startswith('FG_PACKAGE_CRASH_PROOF='))
        proof = json.loads(line.split('=', 1)[1])
        self.assertTrue(proof['passed'])
        self.assertEqual(len(proof['cases']), 3)
        print(line, flush=True)
