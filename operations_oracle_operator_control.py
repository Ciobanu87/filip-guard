"""No secrets in request or output: tokens stay in the existing server file."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
from operations_oracle_ssh_probe import run_pinned_command


def main():
    try:
        root=Path(__file__).parent
        from deployment.oracle_operator_prepare import FILES
        request=json.loads((root/'deployment/oracle-operator-control-request.json').read_text())
        request.pop('revision',None)
        if request.get('action') in ('prepare-encrypted-ai-entry','install-encrypted-ai-checks','resume-encrypted-ai-checks'):
            return encrypted_ai_entry(root,request)
        request['hashes']={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in FILES}
        if request.get('action')=='upgrade-isolated':
            accepted=json.loads((root/'deployment/operator-upgrade-predecessors.json').read_text())
            request={'action':'upgrade-isolated','files':{name:(root/name).read_text() for name in FILES},
                     'hashes':request['hashes'],'accepted_installed_hashes':accepted['files'],
                     'accepted_unit_hashes':accepted['units'],
                     'unit':(root/'deployment/oracle-prepared/filip-guard-operator-monitor.service.example').read_text()}
        source=(root/'deployment/oracle_operator_control.py').read_bytes()
        command='sudo -n python3 -c '+shlex.quote("import base64;exec(base64.b64decode('"+base64.b64encode(source).decode()+"'))")
        report=json.loads(run_pinned_command(command,operation='host-setup',input_data=json.dumps(request).encode(),timeout=180))
        if report.get('status') not in ('operator-inspected','operator-action-completed','operator-held-missing-private-config','operator-control-held-or-failed','operator-upgraded-isolated'):raise ValueError('Unknown result')
    except Exception:
        print('{"status":"operator-control-unverified","production_active":false}');return 1
    if report.get('status')=='operator-upgraded-isolated' and (report.get('production_active') is not False or report.get('guard_unit_states_unchanged') is not True):
        print('{"status":"operator-control-unverified","production_active":false}');return 1
    print(json.dumps(report,sort_keys=True));return 1 if report['status']=='operator-control-held-or-failed' else 0


def encrypted_ai_entry(root,request,environ=None):
    """Secrets are never workflow inputs, shell substitutions, files or reports."""
    try:
        env=os.environ if environ is None else environ
        if set(request)!={'action','expected_monitor_sha256','expected_unit_sha256'}:
            raise ValueError('Fixed encrypted-entry marker required')
        data={**request,'monitor_source':(root/'operations_healthchecks.py').read_text()}
        if request['action']=='install-encrypted-ai-checks':
            from operations_alerting import model_check_config
            missing=[name for name,key in (('primary_url','FG_HC_PRIMARY_URL'),('availability_url','FG_HC_AVAILABILITY_URL'))
                     if type(env.get(key)) is not str or not env[key].strip()]
            if missing:
                print(json.dumps({'status':'encrypted-ai-entry-awaiting-private-input','missing_fields':missing,
                                  'real_ai_calls':0,'production_active':False}));return 1
            checks={'primary_url':env.get('FG_HC_PRIMARY_URL',''),
                    'availability_url':env.get('FG_HC_AVAILABILITY_URL',''),
                    'free_plan_confirmed':True,'email_channel_confirmed':True,'reminders_disabled':True}
            model_check_config(checks)
            data['checks']=checks
        source=(root/'deployment/oracle_ai_alert_credentials.py').read_bytes()
        command='sudo -n /usr/bin/python3 -I -B -c '+shlex.quote('import base64;exec(compile(base64.b64decode('+repr(base64.b64encode(source).decode())+'),"<encrypted-operator-entry>","exec"))')
        raw=run_pinned_command(command,operation='host-setup',input_data=json.dumps(data).encode(),timeout=180)
        report=json.loads(raw)
        if report.get('status')=='encrypted-ai-entry-awaiting-private-input':
            missing=report.get('missing_fields')
            if type(missing) is not list or not missing or len(set(missing))!=len(missing) or not set(missing)<={'primary_url','availability_url'}:raise ValueError('Fixed missing slots required')
            print(json.dumps({'status':'encrypted-ai-entry-awaiting-private-input','missing_fields':missing,'real_ai_calls':0,'production_active':False}));return 1
        if report.get('status')=='encrypted-ai-entry-held':
            phases={'authorization','private-config','private-config-reader','private-config-read',
                    'private-config-schema','private-config-authorization','private-config-expected-state',
                    'reviewed-predecessor','native-encrypt','native-decrypt','native-credential-mount','proof-receipt'}
            phase=report.get('phase') if report.get('phase') in phases else 'unknown'
            failure=report.get('native_failure')
            if failure not in {'not-entered','deadline','unknown','systemd-property','credential-load','credential-file-layout',
                               'dependency','permission','memory','assertion','syntax','type','invalid-argument',
                               'namespace','exec','unsupported-option','systemd-bus','transient-start',
                               'credential-environment','credential-file-missing','python-name','python-value','credential-setup'}:failure='unknown'
            public={'status':'encrypted-ai-entry-held','phase':phase,'native_failure':failure,'real_ai_calls':0,'production_active':False}
            reason=report.get('native_service_reason')
            if reason in {'permission','operation-denied','missing-file','unsupported','read-only','bad-message','decrypt','load','insecure','space','unknown'}:public['native_service_reason']=reason
            exit_status=report.get('native_exit_status')
            if type(exit_status) is int and -255<=exit_status<=255:public['native_exit_status']=exit_status
            layout=report.get('credential_layout')
            if (type(layout) is dict and set(layout)=={'root_owned','regular','private','links','read_only'}
                    and all(type(layout[k]) is bool for k in ('root_owned','regular','private','read_only'))
                    and type(layout['links']) is int and 0<=layout['links']<=16):public['credential_layout']=layout
            print(json.dumps(public));return 1
        allowed={'encrypted-ai-entry-preflight-passed','encrypted-ai-checks-installed-not-live-validated',
                 'encrypted-ai-checks-already-installed-not-live-validated'}
        if (report.get('status') not in allowed or report.get('real_ai_calls')!=0
                or report.get('production_active') is not False):raise ValueError('Unverified encrypted-entry result')
        # Strict allowlist avoids reflecting even malformed remote payloads.
        public={k:report[k] for k in ('status','real_ai_calls','production_active')}
        if report['status']=='encrypted-ai-entry-preflight-passed':
            if report.get('proof')!={'credential_read':True,'memory_backed':True,'real_ai_calls':0}:raise ValueError('Native proof missing')
            public.update(credential_read=True,memory_backed=True,config_unchanged=report.get('config_unchanged') is True)
        print(json.dumps(public,sort_keys=True));return 0
    except Exception:
        print('{"status":"encrypted-ai-entry-unverified","real_ai_calls":0,"production_active":false}')
        return 1


if __name__=='__main__':raise SystemExit(main())
