"""Private resumable Cloud Shell entry: one model check per tmux session."""
import base64
import getpass
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

REMOTE_SOURCE = '"""One private stdin value per invocation; no inference, pings or service starts.\n\nExecuted by the pinned Cloud Shell helper through SSH, without installing code.\nOnly fixed operator configuration paths are accepted by the CLI.\n"""\nimport fcntl\nimport hashlib\nimport json\nimport os\nfrom pathlib import Path\nimport stat\nimport subprocess\nimport sys\nimport tempfile\n\nFLAGS = (\'expected_ui\', \'expected_worker\', \'expected_ai\', \'expected_backup\', \'recover_worker\')\nFIELDS = {\'schema\', \'authorized\', \'host_url\', \'incident_url\', *FLAGS}\nSLOTS = (\'primary_url\', \'availability_url\')\nUNITS = (\'filip-guard-ui.service\', \'filip-guard-worker.service\',\n         \'filip-guard-state-backup.service\', \'filip-guard-state-backup.timer\')\n\n\ndef private_read(path):\n    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)\n    with os.fdopen(fd, \'rb\') as stream:\n        info = os.fstat(stream.fileno())\n        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()\n                or info.st_nlink != 1 or info.st_mode & 0o077 or info.st_size > 8192):\n            raise ValueError(\'Private operator file required\')\n        return stream.read(8193)\n\n\ndef durable_write(path, data):\n    fd, temporary = tempfile.mkstemp(prefix=\'.ai-check-entry-\', dir=path.parent)\n    try:\n        os.fchmod(fd, 0o600)\n        with os.fdopen(fd, \'wb\') as stream:\n            stream.write(data)\n            stream.flush()\n            os.fsync(stream.fileno())\n        os.replace(temporary, path)\n        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)\n        try:\n            os.fsync(directory)\n        finally:\n            os.close(directory)\n    finally:\n        if os.path.exists(temporary):\n            os.unlink(temporary)\n\n\ndef application_inactive():\n    for unit in UNITS:\n        result = subprocess.run([\'systemctl\', \'is-active\', unit],\n                                capture_output=True, text=True, timeout=5)\n        if result.stdout.strip() != \'inactive\':\n            raise ValueError(\'Application must remain inactive\')\n\n\ndef save_slot(slot, value, *, path=Path(\'/etc/filip-guard/healthchecks.json\')):\n    # Imports reuse the already reviewed, installed validators.\n    from operations_alerting import endpoint, model_check_config\n    if os.geteuid() != 0 or slot not in SLOTS:\n        raise ValueError(\'Authorized private operator entry required\')\n    value = endpoint(value)\n    path = Path(path)\n    lock = path.with_name(\'healthchecks.ai-entry.lock\')\n    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)\n    try:\n        info = os.fstat(fd)\n        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1 or info.st_mode & 0o077:\n            raise ValueError(\'Private entry lock required\')\n        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n        previous = private_read(path)\n        config = json.loads(previous)\n        if (set(config) not in (FIELDS, FIELDS | {\'ai_model_checks\'})\n                or config[\'schema\'] != 1 or config[\'authorized\'] is not True\n                or any(config[key] is not False for key in FLAGS)):\n            raise ValueError(\'Existing disabled authorized configuration required\')\n        old_urls = (endpoint(config[\'host_url\']), endpoint(config[\'incident_url\']))\n        if old_urls[0] == old_urls[1] or value in old_urls:\n            raise ValueError(\'Independent checks required\')\n        application_inactive()\n        if \'ai_model_checks\' in config:\n            model_check_config(config[\'ai_model_checks\'], other_urls=old_urls)\n            if config[\'ai_model_checks\'][slot] != value:\n                raise ValueError(\'Existing value differs; no overwrite\')\n            return \'ai-model-private-config-already-installed-not-live-validated\'\n        digest = hashlib.sha256(previous).hexdigest()\n        draft_path = path.with_name(\'healthchecks.ai-entry.pending.json\')\n        if draft_path.exists() or draft_path.is_symlink():\n            draft = json.loads(private_read(draft_path))\n            if (set(draft) != {\'schema\', \'base_sha256\', \'values\'} or draft[\'schema\'] != 1\n                    or draft[\'base_sha256\'] != digest or not isinstance(draft[\'values\'], dict)\n                    or not set(draft[\'values\']) <= set(SLOTS)):\n                raise ValueError(\'Draft binding differs; no overwrite\')\n        else:\n            draft = {\'schema\': 1, \'base_sha256\': digest, \'values\': {}}\n        values = draft[\'values\']\n        for key, existing in values.items():\n            endpoint(existing)\n            if existing in old_urls:\n                raise ValueError(\'Independent draft required\')\n        if slot in values and values[slot] != value:\n            raise ValueError(\'Saved value differs; no overwrite\')\n        if any(other != slot and existing == value for other, existing in values.items()):\n            raise ValueError(\'Independent model checks required\')\n        values[slot] = value\n        durable_write(draft_path, json.dumps(draft).encode())\n        if set(values) != set(SLOTS):\n            return \'ai-model-url-saved-awaiting-other-url\'\n        checks = {**values, \'free_plan_confirmed\': True,\n                  \'email_channel_confirmed\': True, \'reminders_disabled\': True}\n        model_check_config(checks, other_urls=old_urls)\n        recovery = path.with_name(\'healthchecks.pre-ai-\' + digest + \'.json\')\n        if recovery.exists() or recovery.is_symlink():\n            if private_read(recovery) != previous:\n                raise ValueError(\'Recovery copy differs\')\n        else:\n            durable_write(recovery, previous)\n        # A concurrent legacy operator edit must never be silently overwritten.\n        application_inactive()\n        if private_read(path) != previous:\n            raise ValueError(\'Configuration changed; saved draft retained\')\n        durable_write(path, json.dumps({**config, \'ai_model_checks\': checks}).encode())\n        # Retain private draft as recovery evidence; installed-value replay is idempotent.\n        return \'ai-model-private-config-installed-not-live-validated\'\n    finally:\n        os.close(fd)\n\n\ndef main(argv=None):\n    args = sys.argv[1:] if argv is None else argv\n    try:\n        if len(args) != 1 or args[0] not in SLOTS:\n            raise ValueError(\'One fixed slot required\')\n        raw = sys.stdin.buffer.read(2049)\n        if len(raw) > 2048:\n            raise ValueError(\'Private input exceeds bound\')\n        status = save_slot(args[0], raw.decode(\'utf-8\'))\n    except Exception:\n        print(\'{"status":"ai-model-entry-held","secrets_logged":false,"ai_calls":0}\')\n        return 1\n    print(json.dumps({\'status\': status, \'production_active\': False, \'ai_calls\': 0}))\n    return 0\n\n\nif __name__ == \'__main__\':\n    sys.path.insert(0, \'/opt/filip-guard-operations\')\n    raise SystemExit(main())\n'
SLOTS = ('primary_url', 'availability_url')
PUBLIC = 'AAAAC3NzaC1lZDI1NTE5AAAAIKR1FGv3QvjsjXbqFsFD94WBRyahccHMFaBn+8MjPjzq'
PIN = 'SHA256:cBeHzIIExa6a/VUmSPKEnTMgnVtMkygDdh3Ue2qH5iI'


def ssh_command(slot, hosts, key):
    if slot not in SLOTS:
        raise ValueError('Fixed slot required')
    actual = 'SHA256:' + base64.b64encode(hashlib.sha256(base64.b64decode(PUBLIC)).digest()).decode().rstrip('=')
    if actual != PIN:
        raise ValueError('Approved SSH pin integrity failed')
    source = "import base64;exec(compile(base64.b64decode(" + repr(base64.b64encode(REMOTE_SOURCE.encode()).decode()) + "),'<private-operator-entry>','exec'))"
    return ['ssh', '-T', '-i', str(key), '-o', 'IdentitiesOnly=yes', '-o', 'IdentityAgent=none',
            '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
            '-o', 'HostKeyAlgorithms=ssh-ed25519', '-o', 'UserKnownHostsFile=' + str(hosts),
            '-o', 'GlobalKnownHostsFile=/dev/null', '-o', 'UpdateHostKeys=no',
            '-o', 'ConnectTimeout=15', '-o', 'ConnectionAttempts=1',
            '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=3',
            'opc@92.5.89.125', 'sudo -n /usr/bin/python3 -I -B -c ' + shlex.quote(source) + ' ' + slot]


def worker(slot):
    from_context = {'primary_url': '120B principal', 'availability_url': 'disponibilitate AI'}[slot]
    print('Etapa: ' + from_context + '. URL-ul nu este afisat sau salvat in Cloud Shell.', flush=True)
    print('Poti schimba aplicatia. Dupa reconectare, aceeasi comanda reataseaza aceasta sesiune.', flush=True)
    key = Path('~/ssh-key-2026-11-26.key.txt').expanduser()
    info = key.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        raise ValueError('Existing private owner SSH key required')
    key.chmod(0o600)
    # getpass refuses echo fallback; a real tmux TTY is mandatory.
    if not os.isatty(0):
        raise ValueError('Private interactive tmux terminal required')
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        value = getpass.getpass('Lipeste NUMAI Ping URL-ul acestei etape, apoi Enter (ascuns): ')
    import re
    if not re.fullmatch(r'https://hc-ping\.com/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', value):
        raise ValueError('Invalid private Ping URL')
    with tempfile.TemporaryDirectory(prefix='fg-pinned-host-') as name:
        hosts = Path(name) / 'known_hosts'
        hosts.write_text('92.5.89.125 ssh-ed25519 ' + PUBLIC + '\n')
        hosts.chmod(0o600)
        result = subprocess.run(ssh_command(slot, hosts, key), input=value.encode(), capture_output=True, timeout=90)
    # Never relay SSH output/traces: only fixed allowlisted result states.
    import json
    allowed = {'ai-model-url-saved-awaiting-other-url',
               'ai-model-private-config-installed-not-live-validated',
               'ai-model-private-config-already-installed-not-live-validated'}
    try:
        report = json.loads(result.stdout)
        status = report['status']
        valid = result.returncode == 0 and status in allowed and report.get('ai_calls') == 0 and report.get('production_active') is False
    except Exception:
        valid = False
    del value
    if not valid:
        print('Stare neconfirmata. Nu s-a facut retry. Relanseaza manual aceeasi etapa cu acelasi URL; Oracle nu suprascrie valori diferite.', flush=True)
        return 1
    print(status, flush=True)
    print('Zero apeluri AI; fara ping-uri de test; productia ramane oprita.', flush=True)
    return 0


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in SLOTS:
        raise ValueError('One fixed slot required')
    slot = sys.argv[1]
    if len(sys.argv) == 3:
        if sys.argv[2] != '--worker':
            raise ValueError('Invalid mode')
        code = 1
        try:
            code = worker(slot)
        except (Exception, KeyboardInterrupt):
            print('Introducere intrerupta sau neconfirmata; fara afisarea secretelor. Aceeasi etapa poate fi reluata.', flush=True)
        # Preserve success/uncertainty notice across detach until owner acknowledges it.
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                getpass.getpass('Apasa Enter pentru inchiderea acestei sesiuni (intrare ascunsa). ')
        except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
            pass
        return code
    if not shutil.which('tmux'):
        print('tmux nu este disponibil in Cloud Shell; nu s-a citit niciun URL si nu s-a instalat nimic.')
        return 1
    source = Path(__file__).resolve()
    session = 'fg-hc-' + ('primary' if slot == SLOTS[0] else 'availability')
    base = ['tmux', '-L', 'filip-guard-private-entry', '-f', '/dev/null']
    exists = subprocess.run(base + ['has-session', '-t', session], capture_output=True).returncode == 0
    if not exists:
        # Dedicated socket/config: no user tmux hooks, pipe-pane or automatic logging.
        command = shlex.join([sys.executable, str(source), slot, '--worker'])
        result = subprocess.run(base + ['new-session', '-d', '-s', session, command])
        if result.returncode:
            return result.returncode
        subprocess.run(base + ['set-option', '-t', session, 'history-limit', '0'], check=True)
        subprocess.run(base + ['set-option', '-s', 'set-clipboard', 'off'], check=True)
    return subprocess.run(base + ['attach-session', '-t', session]).returncode


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt):
        print('Intrare privata oprita; fara afisarea secretelor si fara retry automat.')
        raise SystemExit(1)
