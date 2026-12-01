"""One private stdin value per invocation; no inference, pings or service starts.

Executed by the pinned Cloud Shell helper through SSH, without installing code.
Only fixed operator configuration paths are accepted by the CLI.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

FLAGS = ('expected_ui', 'expected_worker', 'expected_ai', 'expected_backup', 'recover_worker')
FIELDS = {'schema', 'authorized', 'host_url', 'incident_url', *FLAGS}
SLOTS = ('primary_url', 'availability_url')
UNITS = ('filip-guard-ui.service', 'filip-guard-worker.service',
         'filip-guard-state-backup.service', 'filip-guard-state-backup.timer')


def private_read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077 or info.st_size > 8192):
            raise ValueError('Private operator file required')
        return stream.read(8193)


def durable_write(path, data):
    fd, temporary = tempfile.mkstemp(prefix='.ai-check-entry-', dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def application_inactive():
    for unit in UNITS:
        result = subprocess.run(['systemctl', 'is-active', unit],
                                capture_output=True, text=True, timeout=5)
        if result.stdout.strip() != 'inactive':
            raise ValueError('Application must remain inactive')


def save_slot(slot, value, *, path=Path('/etc/filip-guard/healthchecks.json')):
    # Imports reuse the already reviewed, installed validators.
    from operations_alerting import endpoint, model_check_config
    if os.geteuid() != 0 or slot not in SLOTS:
        raise ValueError('Authorized private operator entry required')
    value = endpoint(value)
    path = Path(path)
    lock = path.with_name('healthchecks.ai-entry.lock')
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1 or info.st_mode & 0o077:
            raise ValueError('Private entry lock required')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = private_read(path)
        config = json.loads(previous)
        if (set(config) not in (FIELDS, FIELDS | {'ai_model_checks'})
                or config['schema'] != 1 or config['authorized'] is not True
                or any(config[key] is not False for key in FLAGS)):
            raise ValueError('Existing disabled authorized configuration required')
        old_urls = (endpoint(config['host_url']), endpoint(config['incident_url']))
        if old_urls[0] == old_urls[1] or value in old_urls:
            raise ValueError('Independent checks required')
        application_inactive()
        if 'ai_model_checks' in config:
            model_check_config(config['ai_model_checks'], other_urls=old_urls)
            if config['ai_model_checks'][slot] != value:
                raise ValueError('Existing value differs; no overwrite')
            return 'ai-model-private-config-already-installed-not-live-validated'
        digest = hashlib.sha256(previous).hexdigest()
        draft_path = path.with_name('healthchecks.ai-entry.pending.json')
        if draft_path.exists() or draft_path.is_symlink():
            draft = json.loads(private_read(draft_path))
            if (set(draft) != {'schema', 'base_sha256', 'values'} or draft['schema'] != 1
                    or draft['base_sha256'] != digest or not isinstance(draft['values'], dict)
                    or not set(draft['values']) <= set(SLOTS)):
                raise ValueError('Draft binding differs; no overwrite')
        else:
            draft = {'schema': 1, 'base_sha256': digest, 'values': {}}
        values = draft['values']
        for key, existing in values.items():
            endpoint(existing)
            if existing in old_urls:
                raise ValueError('Independent draft required')
        if slot in values and values[slot] != value:
            raise ValueError('Saved value differs; no overwrite')
        if any(other != slot and existing == value for other, existing in values.items()):
            raise ValueError('Independent model checks required')
        values[slot] = value
        durable_write(draft_path, json.dumps(draft).encode())
        if set(values) != set(SLOTS):
            return 'ai-model-url-saved-awaiting-other-url'
        checks = {**values, 'free_plan_confirmed': True,
                  'email_channel_confirmed': True, 'reminders_disabled': True}
        model_check_config(checks, other_urls=old_urls)
        recovery = path.with_name('healthchecks.pre-ai-' + digest + '.json')
        if recovery.exists() or recovery.is_symlink():
            if private_read(recovery) != previous:
                raise ValueError('Recovery copy differs')
        else:
            durable_write(recovery, previous)
        # A concurrent legacy operator edit must never be silently overwritten.
        application_inactive()
        if private_read(path) != previous:
            raise ValueError('Configuration changed; saved draft retained')
        durable_write(path, json.dumps({**config, 'ai_model_checks': checks}).encode())
        # Retain private draft as recovery evidence; installed-value replay is idempotent.
        return 'ai-model-private-config-installed-not-live-validated'
    finally:
        os.close(fd)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        if len(args) != 1 or args[0] not in SLOTS:
            raise ValueError('One fixed slot required')
        raw = sys.stdin.buffer.read(2049)
        if len(raw) > 2048:
            raise ValueError('Private input exceeds bound')
        status = save_slot(args[0], raw.decode('utf-8'))
    except Exception:
        print('{"status":"ai-model-entry-held","secrets_logged":false,"ai_calls":0}')
        return 1
    print(json.dumps({'status': status, 'production_active': False, 'ai_calls': 0}))
    return 0


if __name__ == '__main__':
    sys.path.insert(0, '/opt/filip-guard-operations')
    raise SystemExit(main())
