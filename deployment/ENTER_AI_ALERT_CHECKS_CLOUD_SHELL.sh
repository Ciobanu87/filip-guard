python3 - <<'PY'
import base64,hashlib,os,pathlib,shlex,subprocess,tempfile
host='92.5.89.125'
public='AAAAC3NzaC1lZDI1NTE5AAAAIKR1FGv3QvjsjXbqFsFD94WBRyahccHMFaBn+8MjPjzq'
expected='SHA256:cBeHzIIExa6a/VUmSPKEnTMgnVtMkygDdh3Ue2qH5iI'
actual='SHA256:'+base64.b64encode(hashlib.sha256(base64.b64decode(public)).digest()).decode().rstrip('=')
if actual!=expected:raise SystemExit('Approved SSH pin integrity check failed; no connection attempted')
key=pathlib.Path('~/ssh-key-2026-11-26.key.txt').expanduser()
if key.is_symlink() or not key.is_file() or key.stat().st_uid!=os.getuid():raise SystemExit('Existing owner SSH key required')
key.chmod(0o600)
source="import sys;sys.path.insert(0,'/opt/filip-guard-operations');from operations_healthchecks_entry import add_ai_checks;add_ai_checks()"
with tempfile.TemporaryDirectory(prefix='fg-known-host-') as name:
    hosts=pathlib.Path(name)/'known_hosts';hosts.write_text(host+' ssh-ed25519 '+public+'\n');hosts.chmod(0o600)
    command=['ssh','-tt','-i',str(key),'-o','IdentitiesOnly=yes','-o','IdentityAgent=none','-o','BatchMode=yes',
        '-o','StrictHostKeyChecking=yes','-o','HostKeyAlgorithms=ssh-ed25519','-o','UserKnownHostsFile='+str(hosts),
        '-o','GlobalKnownHostsFile=/dev/null','-o','UpdateHostKeys=no','-o','ConnectTimeout=15','-o','ConnectionAttempts=1',
        '-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3','opc@'+host,
        'sudo -n /usr/bin/python3 -I -B -c '+shlex.quote(source)]
    with open('/dev/tty','rb',buffering=0) as tty:
        raise SystemExit(subprocess.run(command,stdin=tty).returncode)
PY
