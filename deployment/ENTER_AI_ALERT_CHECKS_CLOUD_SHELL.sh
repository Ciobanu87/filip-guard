python3 - <<'PY'
import base64,hashlib,json,os,pathlib,shlex,subprocess,tempfile,urllib.request
host='92.5.89.125'
public='AAAAC3NzaC1lZDI1NTE5AAAAIKR1FGv3QvjsjXbqFsFD94WBRyahccHMFaBn+8MjPjzq'
expected='SHA256:cBeHzIIExa6a/VUmSPKEnTMgnVtMkygDdh3Ue2qH5iI'
actual='SHA256:'+base64.b64encode(hashlib.sha256(base64.b64decode(public)).digest()).decode().rstrip('=')
if actual!=expected:raise SystemExit('Approved SSH pin integrity check failed; no connection attempted')
key=pathlib.Path('~/ssh-key-2026-11-26.key.txt').expanduser()
if key.is_symlink() or not key.is_file() or key.stat().st_uid!=os.getuid():raise SystemExit('Existing owner SSH key required')
key.chmod(0o600)
# Download public sources only, pinned to the reviewed commit and byte hashes.
commit='82c06902ac8fce19992068b1239ad5eab9d48505'
expected_sources={'deployment/oracle_ai_alert_credentials.py': '98dbfdd1efb1b3758747664eac1cb5e1a1272f2ee975ceddd35896af244e06dc', 'operations_healthchecks.py': 'e3db23846fdd165f1cf5025938aac9bc086caaa886daaa1da83a2edf9b8adec5'}
sources={}
for relative,digest in expected_sources.items():
    url='https://raw.githubusercontent.com/Ciobanu87/filip-guard/'+commit+'/'+relative
    with urllib.request.urlopen(url,timeout=20) as response:raw=response.read(131073)
    if len(raw)>131072 or hashlib.sha256(raw).hexdigest()!=digest:
        raise SystemExit('Reviewed public source mismatch; no connection attempted')
    sources[relative]=raw.decode()
request={'action':'install-encrypted-ai-checks','monitor_source':sources['operations_healthchecks.py'],
         'expected_monitor_sha256':'dbdca516904e152211ec66885a18a33ff335905bddd9344c7e05cdc10959c932',
         'expected_unit_sha256':'784923e8a3d0dbf6f986b9a67bf33cde0b69bc3f98c78f4d07747a8160930155'}
source=('import getpass,json,resource\nresource.setrlimit(resource.RLIMIT_CORE,(0,0))\n'
        'namespace={"__name__":"private_encrypted_entry"}\nexec('+repr(sources['deployment/oracle_ai_alert_credentials.py'])+',namespace)\n'
        'request='+repr(request)+'\n'
        'checks={"primary_url":getpass.getpass("120B principal Ping URL (hidden): "),'
        '"availability_url":getpass.getpass("AI availability Ping URL (hidden): "),'
        '"free_plan_confirmed":True,"email_channel_confirmed":True,"reminders_disabled":True}\n'
        'request["checks"]=checks\n'
        'try:\n result=namespace["dispatch"](request)\n print(json.dumps({k:result[k] for k in ("status","real_ai_calls","production_active")}))\n'
        'except Exception:\n print("Encrypted entry held; values not logged.");raise SystemExit(1)\n')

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
