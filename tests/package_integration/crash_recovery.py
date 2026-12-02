"""Real process termination around atomic package exchange; no cloud/provider I/O.

These are held-outcome/recovery-observation proofs, not automatic crash repairs.
Only disposable files and a private filesystem ciphertext store are used.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common_autofix import CommonAutoFix
from package_directory_adapter import PackageDirectoryAdapter
from package_external_backup import VerifiedPackageBackups

IDENTITY = {'actor': 7, 'session': 's'*43}


def context(root, *, crash=None):
    class Adapter(PackageDirectoryAdapter):
        def compare_and_swap(self, expected, content, *, operation_id):
            rollback = operation_id.endswith(':rollback')
            if crash == 'before_exchange' and not rollback:
                os._exit(73)
            result = super().compare_and_swap(expected, content, operation_id=operation_id)
            if ((crash == 'after_exchange' and not rollback)
                    or (crash == 'after_rollback' and rollback)):
                os._exit(73)
            return result
    adapter = Adapter(root/'plugin', root/'stage', origin='https://crash.test', resource='plugin')
    class Store:
        def put(self, key, data):
            path = root/'objects'/key
            with path.open('xb') as output:
                output.write(data); output.flush(); os.fsync(output.fileno())
        def get(self, key):
            return (root/'objects'/key).read_bytes()
    key = (root/'ephemeral.key').read_bytes()
    backups = VerifiedPackageBackups(root, adapter.origin, Store(), lambda _: key,
                                    exporter=adapter.export, importer=adapter.register_archive)
    engine = CommonAutoFix(root/'engine.sqlite', backups, adapter,
                          lambda before, written, phase: phase == 'rollback' or crash != 'after_rollback',
                          authorize=lambda a, s, t: a == 7 and s == 's'*43 and t == adapter.target)
    return adapter, backups, engine


def run_case(mode):
    with tempfile.TemporaryDirectory(prefix='fg-crash-package-') as directory:
        root = Path(directory)
        for name in ('plugin', 'stage', 'objects', 'candidate'):
            (root/name).mkdir(mode=0o700)
        (root/'ephemeral.key').write_bytes(os.urandom(32))
        (root/'ephemeral.key').chmod(0o600)
        (root/'plugin'/'plugin.php').write_bytes(b'old synthetic code')
        (root/'plugin'/'binary.bin').write_bytes(os.urandom(2*1024*1024))
        (root/'candidate'/'plugin.php').write_bytes(b'new synthetic code')
        newer = root/'new-order'; newer.write_text('new synthetic order must survive')
        adapter, backups, engine = context(root)
        original = adapter.read(adapter.target)
        candidate_adapter = PackageDirectoryAdapter(root/'candidate', root/'stage',
                                                     origin=adapter.origin, resource='plugin')
        candidate_archive = root/'candidate.tar'
        candidate_adapter.export(candidate_adapter.read(candidate_adapter.target).content, candidate_archive)
        candidate = adapter.register_archive(candidate_archive)
        plan = engine.propose(adapter.target, candidate, {'scope': 'process-crash lab'}, **IDENTITY)
        token = engine.approve(plan['plan_id'], confirmed=True, **IDENTITY)
        request = {'plan_id': plan['plan_id'], 'token': token}
        (root/'request.json').write_text(json.dumps(request))
        (root/'request.json').chmod(0o600)
        child = subprocess.run([sys.executable, __file__, '--child', str(root), mode],
                               timeout=60, capture_output=True, text=True)
        assert child.returncode == 73, (mode, child.returncode, child.stderr)
        # Fresh objects, persisted approval/claim/backup and a new process boundary.
        adapter, backups, engine = context(root)
        status = engine.status(plan['plan_id'], **IDENTITY)
        assert status['status'] == 'applying' and status['requires_intervention'] is True
        assert status['changes_applied'] is None
        expected = candidate if mode == 'after_exchange' else original.content
        assert adapter.read(adapter.target).content == expected
        backup = backups.get_backup(status['backup_id'])
        assert backup['content'] == original.content
        review = engine.recovery_review(plan['plan_id'], **IDENTITY)
        assert review['observed_content'] == ('proposed' if mode == 'after_exchange' else 'original')
        assert review['automatic_retry_allowed'] is False
        assert review['operation_outcome_proven'] is False
        assert engine.apply(plan['plan_id'], token, **IDENTITY) == status
        # Even another explicitly approved plan cannot bypass the persisted hold.
        alternative = original.content if mode == 'after_exchange' else candidate
        second = engine.propose(adapter.target, alternative, {'scope': 'must remain held'}, **IDENTITY)
        second_token = engine.approve(second['plan_id'], confirmed=True, **IDENTITY)
        try:
            engine.apply(second['plan_id'], second_token, **IDENTITY)
        except PermissionError:
            pass
        else:
            raise AssertionError('Second plan bypassed the interrupted-operation hold')
        assert adapter.read(adapter.target).content == expected
        assert newer.read_text() == 'new synthetic order must survive'
        return {'crash': mode, 'passed': True, 'observed_content': review['observed_content'],
                'backup_revalidated': True, 'replay_blocked': True,
                'status': status['status'], 'automatic_repair_claimed': False}


if __name__ == '__main__':
    if len(sys.argv) > 1:
        root = Path(sys.argv[2])
        request = json.loads((root/'request.json').read_text())
        context(root, crash=sys.argv[3])[2].apply(request['plan_id'], request['token'], **IDENTITY)
        raise AssertionError('Expected abrupt termination was not reached')
    cases = [run_case(mode) for mode in ('before_exchange', 'after_exchange', 'after_rollback')]
    print('FG_PACKAGE_CRASH_PROOF='+json.dumps({'passed': True, 'cases': cases,
          'scope': 'generic local directory packages; no remote platform or commercial provider',
          'provider_calls': 0, 'production_active': False}, sort_keys=True))
