"""One approved official runtime/model acquisition, CI only. No inference."""
from hashlib import sha256
import json
import os
from pathlib import Path,PurePosixPath
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from experiment import daemon,runtime_env


STAGE = 'admission'

def stage(value,**metadata):
    global STAGE
    STAGE=value
    print(json.dumps({'local_ai_install_stage':value,**metadata},sort_keys=True),flush=True)


def verify_model_store(models, expected_prefix):
    """Verify a plain or multi-variant official manifest without weakening pins."""
    if not re.fullmatch('[0-9a-f]{12,64}',expected_prefix):
        raise RuntimeError('Reviewed model digest identity required')
    modern=models/'manifests-v2/ollama.com/library/qwen3/0.6b'
    manifest=modern if modern.exists() or modern.is_symlink() else models/'manifests/registry.ollama.ai/library/qwen3/0.6b'
    if manifest.is_symlink():
        resolved=manifest.resolve(strict=True)
        if not resolved.is_relative_to((models/'blobs').resolve()) or not re.fullmatch('sha256-[0-9a-f]{64}',resolved.name):
            raise RuntimeError('Manifest reference must remain in the verified blob store')
    data=manifest.read_bytes()
    if len(data)>64000:raise RuntimeError('Model manifest too large')
    if manifest.is_symlink() and sha256(data).hexdigest()!=manifest.resolve().name[7:]:
        raise RuntimeError('Content-addressed manifest reference mismatch')
    parent_digest=sha256(data).hexdigest();document=json.loads(data)
    selected_digest=parent_digest
    if 'manifests' in document:
        variants=document['manifests']
        if type(variants) is not list or not 1<=len(variants)<=16:
            raise RuntimeError('Model variant inventory rejected')
        matched=[v for v in variants if type(v) is dict and type(v.get('digest')) is str
            and re.fullmatch('sha256:[0-9a-f]{64}',v['digest'])
            and v['digest'][7:].startswith(expected_prefix)]
        if len(matched)!=1:raise RuntimeError('Reviewed official model variant unavailable')
        selected_digest=matched[0]['digest'][7:]
        data=(models/'blobs'/('sha256-'+selected_digest)).read_bytes()
        if len(data)>64000 or sha256(data).hexdigest()!=selected_digest:
            raise RuntimeError('Selected model manifest integrity rejected')
        document=json.loads(data)
        if 'manifests' in document:raise RuntimeError('Nested model variants rejected')
    elif not parent_digest.startswith(expected_prefix):
        raise RuntimeError('Official model manifest mismatch')
    layers=[document['config']]+document['layers']
    if not 1<=len(layers)<=20:raise RuntimeError('Bounded model layers required')
    total=0
    for layer in layers:
        value=layer['digest']
        if not re.fullmatch('sha256:[0-9a-f]{64}',value):raise RuntimeError('Model digest rejected')
        blob=models/'blobs'/value.replace(':','-');measured=sha256();count=0
        with blob.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024**2),b''):measured.update(chunk);count+=len(chunk)
        if measured.hexdigest()!=value[7:] or count!=layer['size']:
            raise RuntimeError('Model layer integrity rejected')
        total+=count
    return {'model_manifest_sha256':parent_digest,'selected_model_manifest_sha256':selected_digest,
        'verified_layers':len(layers),'model_blob_bytes':total}


def acquire(request,root):
    if (request.get('authorization_state')!='approved' or request.get('repeat_authorized') is not False
            or os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REPOSITORY')!='Ciobanu87/filip-guard'
            or os.environ.get('GITHUB_REF')!='refs/heads/filip-guard-development'
            or os.environ.get('GITHUB_RUN_ATTEMPT')!='1' or os.environ.get('FG_PUBLIC_REPOSITORY')!='true'
            or request['experiment_id']!='owner-approved-local-ai-2026-11-29'
            or request['approved_model']!='qwen3:0.6b' or request['budget_lei']!=0):
        raise RuntimeError('One-shot public development CI admission required')
    if (root/'setup-report.json').exists() or (root/'models').exists():
        raise RuntimeError('Do not repeat a download in the same experiment')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if shutil.disk_usage(root).free<6*1024**3:raise RuntimeError('Insufficient ephemeral disk budget')
    runtime=request['runtime'];url=runtime['official_url']
    if url!='https://github.com/ollama/ollama/releases/download/v0.40.19/ollama-linux-amd64.tar.zst':
        raise RuntimeError('Pinned official runtime required')
    stage('official-manifest-metadata')
    metadata_request=urllib.request.Request('https://registry.ollama.ai/v2/library/qwen3/manifests/0.6b',
        headers={'Accept':'application/vnd.docker.distribution.manifest.v2+json'})
    with urllib.request.urlopen(metadata_request,timeout=20) as response:
        official_data=response.read(64001)
    if len(official_data)>64000:raise RuntimeError('Official model metadata too large')
    official_digest=sha256(official_data).hexdigest()
    if not official_digest.startswith(request['official_model_digest_prefix']):
        raise RuntimeError('Official registry identity changed; review before downloading')
    stage('official-model-identity-confirmed',manifest_sha256=official_digest)
    stage('runtime-transfer')
    archive=root/'runtime.tar.zst';digest=sha256();size=0;began=time.monotonic()
    with urllib.request.urlopen(url,timeout=30) as response,archive.open('xb') as out:
        while True:
            data=response.read(1024**2)
            if not data:break
            size+=len(data)
            if size>runtime['bytes'] or time.monotonic()-began>180:raise RuntimeError('Runtime acquisition budget exceeded')
            digest.update(data);out.write(data)
    stage('runtime-integrity',downloaded_bytes=size,measured_sha256=digest.hexdigest())
    if size!=runtime['bytes'] or digest.hexdigest()!=runtime['sha256']:
        raise RuntimeError('Official release checksum/size mismatch')
    stage('cpu-archive-inventory')
    members=subprocess.check_output(['tar','--zstd','-tf',str(archive)],timeout=45).decode().splitlines()
    if len(members)>20000:raise RuntimeError('Runtime archive inventory too large')
    selected=[]
    for member in members:
        path=PurePosixPath(member)
        if path.is_absolute() or '..' in path.parts:raise RuntimeError('Unsafe official archive path')
        normalized=str(path)
        if member.endswith('/'):continue
        if normalized=='bin/ollama' or normalized.startswith('lib/ollama/'):
            if not any(part in normalized.lower() for part in ('cuda','rocm','vulkan','mlx','cublas','cudart','libnv','libggml-hip')):
                selected.append(member)
    if not any(str(PurePosixPath(p))=='bin/ollama' for p in selected):raise RuntimeError('Runtime binary missing')
    stage('cpu-extraction',selected_files=len(selected))
    target=root/'runtime';target.mkdir(mode=0o700)
    listing=root/'runtime-members.txt';listing.write_text('\n'.join(selected)+'\n')
    subprocess.run(['tar','--zstd','--no-same-owner','--no-recursion','-xf',str(archive),'-C',str(target),'-T',str(listing)],check=True,timeout=60)
    archive.unlink()
    models=root/'models';models.mkdir(mode=0o700)
    stage('runtime-readiness')
    with (root/'acquisition.log').open('w') as log:
        process=daemon(target/'bin/ollama',models,log)
        try:
            stage('official-model-pull')
            subprocess.run([str(target/'bin/ollama'),'pull','qwen3:0.6b'],env=runtime_env(models),
                stdout=log,stderr=log,check=True,timeout=240)
        finally:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
    stage('model-integrity')
    measured_model=verify_model_store(models,request['official_model_digest_prefix'])
    report={'runtime_version':runtime['version'],'runtime_archive_sha256':runtime['sha256'],
        'official_runtime_url':url,'model':'qwen3:0.6b',**measured_model,'paid_runner':False,'repository_public':True,
        'model_artifacts_uploaded':False,'external_inference_endpoints':False}
    (root/'setup-report.json').write_text(json.dumps(report,sort_keys=True))
    print(json.dumps({'local_ai_acquisition':report},sort_keys=True),flush=True)

if __name__=='__main__':
    try:acquire(json.loads(Path(sys.argv[1]).read_text()),Path(sys.argv[2]))
    except Exception as error:
        diagnostic={'status':'held','reason':'runtime-model-acquisition-or-integrity-failed','stage':STAGE,'error_type':type(error).__name__}
        if isinstance(error,RuntimeError):diagnostic['detail']=str(error)[:180]
        if isinstance(error,urllib.error.HTTPError):diagnostic['http_status']=error.code
        if isinstance(error,OSError):diagnostic['errno']=error.errno
        print(json.dumps({'local_ai_acquisition':diagnostic}),flush=True)
        raise SystemExit(1)
