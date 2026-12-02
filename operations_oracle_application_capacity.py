"""One pinned synthetic application profile in the existing isolated Oracle pilot.

No dependency installation, old qualification rerun, provider call, service change
or customer/master-key access. The existing private native controller is reused.
"""
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import subprocess
from operations_oracle_ssh_probe import run_pinned_command


REQUEST=Path(__file__).parent/'deployment/oracle-application-capacity-request.json'


def prepare(root,request):
    if (type(request) is not dict or set(request)!={'revision','candidate','archive_sha256','archive_bytes','files','scope'}
            or type(request['revision']) is not int or request['revision']<1
            or not re.fullmatch('[0-9a-f]{40}',request['candidate'])
            or not re.fullmatch('[0-9a-f]{64}',request['archive_sha256'])
            or type(request['archive_bytes']) is not int or not 1<=request['archive_bytes']<=16*1024**2
            or type(request['files']) is not int or not 1<=request['files']<=2000
            or request['scope']!='synthetic-100-customer-application-controller-only'):
        raise ValueError('Pinned approved synthetic capacity request required')
    archive=subprocess.run(['git','archive','--format=tar',request['candidate']],cwd=root,
        capture_output=True,check=True,timeout=20).stdout
    if len(archive)!=request['archive_bytes'] or sha256(archive).hexdigest()!=request['archive_sha256']:
        raise ValueError('Pinned capacity source mismatch')
    helper=(root/'deployment/oracle_autofix_native_pilot.py').read_bytes()
    program='''import base64,json,sys
scope={'__name__':'fg_private_capacity_controller'}
exec(compile(base64.b64decode(@HELPER@),'<private-capacity-controller>','exec'),scope)
scope.update(SOURCE_SHA256=@DIGEST@,SOURCE_BYTES=@BYTES@,SOURCE_FILES=@FILES@)
try:
 report=scope['run'](sys.stdin.buffer.read(@BYTES@+1),capacity_profile=True,candidate=@CANDIDATE@)
except Exception:
 report={'status':'native-application-capacity-held-or-failed','production_autofix_activated':False,'phase':scope.get('PHASE','admission')}
print(json.dumps(report,sort_keys=True))
'''
    for key,value in {'HELPER':base64.b64encode(helper).decode(),'DIGEST':request['archive_sha256'],
            'BYTES':request['archive_bytes'],'FILES':request['files'],'CANDIDATE':request['candidate']}.items():
        program=program.replace('@'+key+'@',repr(value))
    compile(program,'<private-capacity-launcher>','exec')
    command='sudo -n python3 -c '+shlex.quote('import base64;exec(base64.b64decode('+repr(base64.b64encode(program.encode()).decode())+'))')
    return command,archive


def main():
    try:
        request=json.loads(REQUEST.read_text());command,archive=prepare(REQUEST.parents[1],request)
        result=json.loads(run_pinned_command(command,operation='host-setup',input_data=archive,timeout=900))
        profile=result.get('measured',{}).get('capacity_profile',{})
        valid=(result.get('status')=='native-application-capacity-passed'
            and result.get('candidate')==request['candidate'] and result.get('arm64') is True
            and result.get('network_namespace_isolated') is True and result.get('non_application_uid') is True
            and result.get('temporary_files_removed') is True and result.get('guard_unit_states_unchanged') is True
            and result.get('actual_customer_or_master_keys_used') is False
            and result.get('production_autofix_activated') is False
            and all(type(result.get(k)) is int and result[k]==0 for k in ('groq_calls','smtp_messages','b2_calls','global_installations','public_listeners_created'))
            and profile.get('customers')==100 and profile.get('verified_repairs_and_reviewed_restores')==185
            and profile.get('monitoring_runs')==100 and profile.get('application_global_repair_cap_demonstrated') is True
            and profile.get('application_peak_admitted_repairs')==1
            and result.get('measured',{}).get('watchdog_checks')==12)
        if not valid:
            phase=result.get('phase')
            if phase not in ('admission','temporary-source','isolated-native-tests','cleanup'):phase='unverified'
            print(json.dumps({'status':'native-application-capacity-unverified','phase':phase,'production_active':False}));return 1
        # The child emits only synthetic counts/measurements; no raw logs or state.
        print(json.dumps(result,sort_keys=True));return 0
    except Exception:
        print('{"status":"native-application-capacity-unverified","production_active":false}');return 1


if __name__=='__main__':raise SystemExit(main())
