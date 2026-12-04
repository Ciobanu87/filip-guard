"""Synthetic private entries only: no SSH, Healthchecks or inference."""
import importlib.util
import json
import os
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deployment import oracle_ai_check_entry as entry

spec = importlib.util.spec_from_file_location('private_entry_client', Path(__file__).parent / 'deployment/ENTER_AI_ALERT_CHECK_SEPARATE.py')
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)


def url(number):
    return 'https://hc-ping.com/00000000-0000-0000-0000-' + format(number, '012x')


class PrivateEntryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / 'healthchecks.json'
        self.original = {'schema': 1, 'authorized': True, 'host_url': url(1),
                         'incident_url': url(2), **{key: False for key in entry.FLAGS}}
        self.path.write_text(json.dumps(self.original))
        self.path.chmod(0o600)
        self.uid = patch.object(entry.os, 'geteuid', return_value=0)
        self.uid.start(); self.addCleanup(self.uid.stop)
        # CI is nonroot; emulate only ownership metadata, not permission/regular-file checks.
        original_fstat = os.fstat
        def metadata(fd):
            info = original_fstat(fd)
            values = list(info); values[4] = 0
            return os.stat_result(values)
        owner = patch.object(entry.os, 'fstat', side_effect=metadata)
        owner.start(); self.addCleanup(owner.stop)
        inactive = patch.object(entry, 'application_inactive')
        inactive.start(); self.addCleanup(inactive.stop)

    def save(self, slot, value):
        return entry.save_slot(slot, value, path=self.path)

    def test_disconnect_between_values_keeps_first_and_configuration_unchanged(self):
        previous = self.path.read_bytes()
        self.assertIn('awaiting', self.save('primary_url', url(3)))
        self.assertEqual(self.path.read_bytes(), previous)
        # New invocation after disconnect/reconnect; previous process memory is unnecessary.
        self.assertIn('installed', self.save('availability_url', url(4)))
        config = json.loads(self.path.read_text())
        self.assertEqual(config['ai_model_checks']['primary_url'], url(3))
        self.assertEqual(config['ai_model_checks']['availability_url'], url(4))
        self.assertEqual({k:v for k,v in config.items() if k != 'ai_model_checks'}, self.original)
        backups = list(self.path.parent.glob('healthchecks.pre-ai-*.json'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), previous)
        for path in self.path.parent.iterdir():
            self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_same_stage_replay_and_lost_final_ack_are_idempotent(self):
        self.save('primary_url', url(3))
        self.assertIn('awaiting', self.save('primary_url', url(3)))
        self.save('availability_url', url(4))
        previous = self.path.read_bytes()
        self.assertIn('already-installed', self.save('availability_url', url(4)))
        self.assertIn('already-installed', self.save('primary_url', url(3)))
        self.assertEqual(self.path.read_bytes(), previous)

    def test_different_value_never_overwrites_saved_or_installed_url(self):
        self.save('primary_url', url(3))
        with self.assertRaises(ValueError): self.save('primary_url', url(5))
        self.save('availability_url', url(4))
        with self.assertRaises(ValueError): self.save('availability_url', url(5))

    def test_either_order_works_but_duplicate_channels_do_not(self):
        self.save('availability_url', url(4))
        with self.assertRaises(ValueError): self.save('primary_url', url(4))
        with self.assertRaises(ValueError): self.save('primary_url', url(1))
        self.assertIn('installed', self.save('primary_url', url(3)))

    def test_changed_original_config_refuses_commit_and_preserves_draft(self):
        self.save('primary_url', url(3))
        changed = {**self.original, 'host_url': url(9)}
        self.path.write_text(json.dumps(changed))
        with self.assertRaises(ValueError): self.save('availability_url', url(4))
        self.assertEqual(json.loads(self.path.read_text()), changed)
        self.assertTrue(self.path.with_name('healthchecks.ai-entry.pending.json').exists())

    def test_crash_before_commit_recovers_without_reentry_of_first_url(self):
        self.save('primary_url', url(3))
        write = entry.durable_write
        def interrupted(path, data):
            if path == self.path: raise OSError('synthetic interruption')
            return write(path, data)
        with patch.object(entry, 'durable_write', side_effect=interrupted):
            with self.assertRaises(OSError): self.save('availability_url', url(4))
        self.assertEqual(json.loads(self.path.read_text()), self.original)
        self.assertIn('installed', self.save('availability_url', url(4)))

    def test_private_modes_and_symlinks_are_enforced(self):
        self.path.chmod(0o644)
        with self.assertRaises(ValueError): self.save('primary_url', url(3))
        self.path.chmod(0o600)
        draft = self.path.with_name('healthchecks.ai-entry.pending.json')
        draft.symlink_to(self.path)
        with self.assertRaises(OSError): self.save('primary_url', url(3))

    def test_busy_lock_does_not_read_or_update_secret_state(self):
        import fcntl
        lock = self.path.with_name('healthchecks.ai-entry.lock')
        fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError): self.save('primary_url', url(3))
            self.assertEqual(json.loads(self.path.read_text()), self.original)
        finally:
            os.close(fd)

    def test_active_production_and_invalid_slot_are_held(self):
        with patch.object(entry, 'application_inactive', side_effect=ValueError):
            with self.assertRaises(ValueError): self.save('primary_url', url(3))
        with self.assertRaises(ValueError): self.save('host_url', url(3))
        self.assertEqual(json.loads(self.path.read_text()), self.original)

    def test_client_uses_pinned_ssh_no_tty_no_token_in_argv_and_no_retry(self):
        command = client.ssh_command('primary_url', '/private/hosts', '/private/key')
        self.assertIn('-T', command)
        self.assertIn('StrictHostKeyChecking=yes', command)
        self.assertIn('ConnectionAttempts=1', command)
        self.assertIn('HostKeyAlgorithms=ssh-ed25519', command)
        self.assertNotIn(url(3), ' '.join(command))
        self.assertEqual(client.REMOTE_SOURCE, Path(entry.__file__).read_text())

    def test_client_reattaches_existing_session_without_starting_another(self):
        import subprocess
        with patch.object(client.shutil, 'which', return_value='/usr/bin/tmux'), \
             patch.object(client.sys, 'argv', ['helper', 'primary_url']), \
             patch.object(client.subprocess, 'run', return_value=subprocess.CompletedProcess([],0)) as run:
            self.assertEqual(client.main(), 0)
            self.assertEqual(len(run.call_args_list), 2)
            self.assertIn('has-session', run.call_args_list[0].args[0])
            self.assertIn('attach-session', run.call_args_list[1].args[0])

    def test_missing_tmux_fails_before_reading_any_secret_or_ssh(self):
        with patch.object(client.shutil, 'which', return_value=None), \
             patch.object(client.sys, 'argv', ['helper', 'availability_url']), \
             patch.object(client.subprocess, 'run') as run, patch('builtins.print'):
            self.assertEqual(client.main(), 1)
            run.assert_not_called()

    @unittest.skipUnless(shutil.which('tmux'), 'tmux not present in this offline environment')
    def test_real_detached_terminal_keeps_hidden_prompt_and_no_secret_scrollback(self):
        import subprocess
        import sys
        import time
        socket = str(Path(self.temporary.name) / 'tmux.sock')
        receipt = self.path.parent / 'receipt'
        value = url(3)  # synthetic value only, never an actual Ping URL
        release = self.path.parent / 'allow-receipt-write'
        program = ("import getpass,pathlib,time\nv=getpass.getpass('Hidden URL: ')\n"
                   "p=pathlib.Path(" + repr(str(receipt)) + ");p.touch()\n"
                   # Deterministic reproduction: existing empty file before write.
                   "while not pathlib.Path(" + repr(str(release)) + ").exists(): time.sleep(.01)\n"
                   "p.write_text('accepted' if v==" + repr(value) + " else 'invalid')\n"
                   "input('Saved. Press Enter to close.')")
        import shlex
        command = shlex.join([sys.executable, '-c', program])
        base = ['tmux', '-S', socket, '-f', '/dev/null']
        try:
            subprocess.run(base + ['new-session', '-d', '-s', 'entry', command], check=True, capture_output=True)
            # No connected terminal; the pending getpass must survive independently.
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                pane = subprocess.run(base + ['capture-pane', '-p', '-t', 'entry'], capture_output=True, text=True, check=True).stdout
                if 'Hidden URL:' in pane: break
                time.sleep(.02)
            else: self.fail('Detached hidden prompt did not appear')
            self.assertFalse(receipt.exists())
            subprocess.run(base + ['has-session', '-t', 'entry'], check=True, capture_output=True)
            subprocess.run(base + ['send-keys', '-t', 'entry', '-l', value], check=True, capture_output=True)
            subprocess.run(base + ['send-keys', '-t', 'entry', 'Enter'], check=True, capture_output=True)
            deadline = time.monotonic() + 5
            while not receipt.exists() and time.monotonic() < deadline: time.sleep(.02)
            self.assertTrue(receipt.exists(), 'Child must reach create-before-write barrier')
            self.assertEqual(receipt.read_text(), '', 'Reproduces why existence alone is not completion')
            release.touch()
            deadline = time.monotonic() + 5
            # File creation is not publication. The child's next prompt is emitted
            # only after write_text has returned and closed the receipt.
            while time.monotonic() < deadline:
                pane = subprocess.run(base + ['capture-pane', '-p', '-t', 'entry'], capture_output=True, text=True, check=True).stdout
                if 'Saved. Press Enter to close.' in pane: break
                time.sleep(.02)
            else: self.fail('Detached terminal did not finish writing its receipt')
            self.assertEqual(receipt.read_text(), 'accepted')
            pane = subprocess.run(base + ['capture-pane', '-p', '-S', '-', '-t', 'entry'], capture_output=True, text=True, check=True).stdout
            self.assertNotIn(value, pane)
        finally:
            subprocess.run(base + ['kill-server'], capture_output=True)
