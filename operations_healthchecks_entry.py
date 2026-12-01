"""Owner enters two existing ingestion URLs directly on Oracle, hidden.

No management API key, email address or token is sent to GitHub/ChatGPT. Does not
start the timer or send network traffic. Existing config is never overwritten.
"""
import getpass
import json
import os
from pathlib import Path
from operations_alerting import endpoint


def main():
    try:
        if os.geteuid()!=0 or not os.isatty(0):raise ValueError('Private interactive terminal required')
        path=Path('/etc/filip-guard/healthchecks.json')
        if path.exists() or path.is_symlink():raise ValueError('Existing configuration requires review')
        host=endpoint(getpass.getpass('Healthchecks host ping URL (hidden): '))
        incident=endpoint(getpass.getpass('Healthchecks incident ping URL (hidden): '))
        if host==incident:raise ValueError('Two separate checks required')
        config=dict(schema=1,authorized=True,host_url=host,incident_url=incident,
                    expected_ui=False,expected_worker=False,expected_ai=False,expected_backup=False,recover_worker=False)
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as output:json.dump(config,output);output.flush();os.fsync(output.fileno())
    except Exception:
        print('{"status":"healthchecks-entry-held","secrets_logged":false}');return 1
    print('{"status":"healthchecks-private-config-installed-not-live-validated","production_active":false}');return 0


def add_ai_checks():
    """Hidden owner entry; preserve old URLs, flags and a private recovery copy."""
    import stat,tempfile,hashlib
    from operations_healthchecks import private_json
    from operations_alerting import model_check_config
    path=Path('/etc/filip-guard/healthchecks.json')
    if os.geteuid()!=0 or not os.isatty(0):raise ValueError('Private root terminal required')
    config=private_json(path);previous=path.read_bytes()
    required={'schema','authorized','host_url','incident_url','expected_ui','expected_worker','expected_ai','expected_backup','recover_worker'}
    if set(config)!=required or config['schema']!=1 or config['authorized'] is not True:raise ValueError('Existing authorized held config required')
    import subprocess
    units=('filip-guard-ui.service','filip-guard-worker.service','filip-guard-state-backup.service','filip-guard-state-backup.timer')
    for unit in units:
        if subprocess.run(['systemctl','is-active',unit],capture_output=True,text=True,timeout=5).stdout.strip()!='inactive':raise ValueError('Application and production must remain inactive')
    if any(config.get(key) is not False for key in ('expected_ui','expected_worker','expected_ai','expected_backup','recover_worker')):
        raise ValueError('Production and AI must remain disabled')
    if 'ai_model_checks' in config:raise ValueError('Model checks already configured; no overwrite')
    checks=dict(primary_url=endpoint(getpass.getpass('120B principal Ping URL (hidden): ')),
                availability_url=endpoint(getpass.getpass('AI availability Ping URL (hidden): ')),
                free_plan_confirmed=True,email_channel_confirmed=True,reminders_disabled=True)
    model_check_config(checks,other_urls=(config['host_url'],config['incident_url']))
    recovery=path.with_name('healthchecks.pre-ai-'+hashlib.sha256(previous).hexdigest()+'.json')
    if recovery.exists():
        if recovery.is_symlink() or recovery.read_bytes()!=previous:raise ValueError('Recovery copy differs')
    else:
        fd=os.open(recovery,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as output:output.write(previous);output.flush();os.fsync(output.fileno())
    fd,temp=tempfile.mkstemp(prefix='.healthchecks-',dir=path.parent)
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,'w') as output:json.dump({**config,'ai_model_checks':checks},output);output.flush();os.fsync(output.fileno())
        if path.read_bytes()!=previous:raise ValueError('Config changed during entry')
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    print('{"status":"ai-model-private-config-installed-not-live-validated","production_active":false,"ai_calls":0}')


if __name__=='__main__':raise SystemExit(main())
