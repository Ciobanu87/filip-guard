"""One-shot real-model experiment inside isolated CI, with no prepared patches."""
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from cases import generate
from advisor_provider import OllamaProvider
from contextual_advisor import ContextualAdvisor
from local_model_repair_validation import run_case,measured_profile


def runtime_env(models):
    if not os.environ.get('HOME'):
        raise RuntimeError('Existing CI home is required by the official runtime')
    # Preserve the existing home unchanged; never substitute a task directory.
    return {'HOME':os.environ['HOME'],**{'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','OLLAMA_MODELS':str(models),
        'OLLAMA_HOST':'127.0.0.1:11434','OLLAMA_NO_CLOUD':'1','OLLAMA_KEEP_ALIVE':'0',
        'OLLAMA_NUM_PARALLEL':'1','OLLAMA_MAX_LOADED_MODELS':'1','OLLAMA_CONTEXT_LENGTH':'8192',
        'CUDA_VISIBLE_DEVICES':'-1','GGML_VK_VISIBLE_DEVICES':'-1','GOMEMLIMIT':'4GiB'}}


def daemon(binary,models,log):
    env=runtime_env(models)
    process=subprocess.Popen([str(binary),'serve'],env=env,stdout=log,stderr=log)
    for _ in range(100):
        try:
            connection=http.client.HTTPConnection('127.0.0.1',11434,timeout=.2)
            connection.request('GET','/api/tags');response=connection.getresponse();response.read();connection.close()
            if response.status==200:return process
        except OSError:pass
        if process.poll() is not None:break
        time.sleep(.1)
    process.terminate();process.wait(timeout=5)
    raise RuntimeError('Local runtime readiness failed')


def main():
    root=Path(sys.argv[1]);binary=root/'runtime/bin/ollama';models=root/'models'
    links=json.loads(subprocess.check_output(['ip','-json','link','show']))
    if [x['ifname'] for x in links]!=['lo']:raise RuntimeError('External networking must be absent')
    if len(sys.argv)>2 and sys.argv[2]=='--preflight':
        from isolated_code_adapter import NamespacePythonSandbox
        check=NamespacePythonSandbox().call('def probe():\n return 7\n','probe')
        if check.get('returned')!=7:raise RuntimeError('Candidate sandbox unavailable')
        print(json.dumps({'local_ai_preflight':True,'external_network_disabled':True}));return 0
    setup=json.loads((root/'setup-report.json').read_text())
    ledger=root/'synthetic-advisor.sqlite'
    if ledger.exists():raise RuntimeError('Do not reset or repeat an experiment ledger')
    ContextualAdvisor(ledger,OllamaProvider('qwen3:0.6b'))
    with sqlite3.connect(ledger) as db:db.execute('CREATE TABLE advisor_budget(day INTEGER PRIMARY KEY,calls INTEGER NOT NULL)')
    seed=secrets.randbits(64);cases=generate(seed)
    with open(root/'inference.log','w') as log:
        process=daemon(binary,models,log)
        try:
            reports=[]
            for index,(fixture,hidden) in enumerate(cases):
                fixture['required_lab_profile']=measured_profile(fixture['settings_sha256'])
                report=run_case(fixture,hidden,ledger,local_inference_authorized=True,
                    approve_disposable_repair=True,force_postcheck_failure=index==2)
                reports.append({'case_id':fixture['id'],'source_sha256':sha256(fixture['source'].encode()).hexdigest(),
                    'injected_recovery_case':index==2,**report})
                print(json.dumps({'local_ai_case':reports[-1]},sort_keys=True),flush=True)
            with sqlite3.connect(ledger) as db:spent=db.execute('SELECT coalesce(sum(calls),0) FROM advisor_budget').fetchone()[0]
            first,hidden=cases[0]
            (root/'repeat-fixture.json').write_text(json.dumps(first));(root/'repeat-hidden.json').write_text(json.dumps(hidden))
            # New process, same retained ledger: the exact request must remain held.
            command=[sys.executable,str(ROOT/'tests/local_model_execution/run.py'),'--fixture',str(root/'repeat-fixture.json'),
                '--independent-checks',str(root/'repeat-hidden.json'),'--existing-ledger',str(ledger),
                '--authorize-local-inference','--approve-disposable-repair']
            repeated=subprocess.run(command,capture_output=True,text=True,timeout=30)
            duplicate=json.loads(repeated.stdout)
            with sqlite3.connect(ledger) as db:after=db.execute('SELECT coalesce(sum(calls),0) FROM advisor_budget').fetchone()[0]
            held=duplicate['status']=='held' and duplicate['changes_applied'] is False and after==spent
            summary={'experiment_completed':True,'generated_cases':len(cases),'generation_seed':seed,
                'novelty_scope':'fresh randomized instances, not proof of previously unknown fault classes',
                'prepared_solutions':False,'real_local_inference':any(r.get('fresh_inference_performed') is True for r in reports),'external_model_calls':0,
                'normal_repairs_verified':sum(r.get('autonomous_repair_demonstrated') is True for r in reports),
                'forced_recovery_verified':sum(r.get('recovery_validated') is True for r in reports),
                'retained_inference_reservations':spent,'restart_duplicate_held':held,
                'external_network_disabled':True,'production_active':False,'setup':setup,'cases':reports}
            print(json.dumps({'local_ai_experiment':summary},sort_keys=True),flush=True)
            return 0 if held and any(r.get('autonomous_repair_demonstrated') for r in reports) else 1
        finally:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()

if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception:
        print(json.dumps({'local_ai_experiment':{'experiment_completed':False,'status':'held',
            'reason':'runtime-or-validation-failed','production_active':False,'external_model_calls':0}}),flush=True)
        raise SystemExit(1)
