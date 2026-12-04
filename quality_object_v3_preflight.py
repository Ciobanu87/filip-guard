"""Read-only GitHub gates before the job referencing Oracle environment secrets."""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import time
import urllib.request

ENVIRONMENT='filip-guard-oracle'
OWNER='Ciobanu87'
OWNER_ID=353776321
GRANT='deployment/quality-009-v3-request.json'
MESSAGES={'execute':'ops: explicitly approved QUALITY-009 Object v3 diagnostic',
          'recover':'ops: explicitly approved QUALITY-009 Object v3 receipt recovery',
          'ack':'ops: explicitly approved QUALITY-009 Object v3 operator receipt ACK'}


def environment_gate(environment,branches):
    rules=environment.get('protection_rules',[])
    reviewers=[r for r in rules if r.get('type')=='required_reviewers']
    if len(reviewers)!=1 or environment.get('can_admins_bypass') is not False:
        raise ValueError('Owner review without administrator bypass required')
    actual=reviewers[0].get('reviewers',[])
    if len(actual)!=1 or actual[0].get('type')!='User' or actual[0].get('reviewer',{}).get('id')!=OWNER_ID or actual[0]['reviewer'].get('login')!=OWNER:
        raise ValueError('Only the exact owner may approve Oracle access')
    # The API actor is the owner, so prevent_self_review would deadlock this single-owner project.
    # Required environment review is a separate exact-run authenticated GitHub action.
    policy=environment.get('deployment_branch_policy')
    if policy!={'protected_branches':False,'custom_branch_policies':True}:
        raise ValueError('Explicit development-only environment required')
    actual=branches.get('branch_policies',[])
    if len(actual)!=1 or actual[0].get('name')!='filip-guard-development' or actual[0].get('type')!='branch':
        raise ValueError('Only development branch may access Oracle secrets')


def approval_gate(reviews,sha,run_id):
    matches=[]
    for r in reviews:
        if r.get('state')!='approved' or r.get('user',{}).get('id')!=OWNER_ID or r['user'].get('login')!=OWNER:
            continue
        for deployment in r.get('environments',[]):
            if deployment.get('name')==ENVIRONMENT:matches.append(r)
    if not matches or type(run_id) is not int or type(sha) is not str or len(sha)!=40:
        raise ValueError('Exact-run protected owner approval required')
    # Caller fetches reviews ONLY from /actions/runs/<current GITHUB_RUN_ID>/approvals;
    # current run identity + SHA is checked independently in verify().


def activation_gate(event,commit,comparison,grant,action):
    if (action not in MESSAGES or event.get('head_commit',{}).get('message')!=MESSAGES[action]
            or commit.get('sha')!=os.environ['GITHUB_SHA']
            or [p.get('sha') for p in commit.get('parents',[])]!=[event.get('before')]
            or grant.get('parent_commit')!=event.get('before')
            or comparison.get('status')!='ahead' or comparison.get('total_commits')!=1
            or [(f.get('filename'),f.get('status')) for f in comparison.get('files',[])]!=[(GRANT,'modified')]):
        raise ValueError('Single grant-only activation commit required')


def verify(get,*,require_approval=False,grant_path=GRANT):
    import operations_quality_object_v3 as op
    from quality_object_v3_runtime import validate_proof
    r=json.loads(Path(grant_path).read_text())
    action=('ack' if 'operator_delivery' in r else 'recover') if r.get('authorization_kind')=='v3-receipt-only' else 'execute'
    if action=='recover' and os.environ.get('GITHUB_ACTIONS')=='true':
        raise ValueError('Recovery must use private operator endpoint, never hosted runner')
    p=op.components();c=p['context']
    validate_proof(r,c['contract'],c['scope_sha256'],c['code_bundle_sha256'],time.time(),action if action in ('recover','ack') else 'status')
    event=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text());sha=os.environ['GITHUB_SHA']
    current=get('commits/'+sha)
    activation_gate(event,current,get('compare/'+event['before']+'...'+sha),r,action)
    environment_gate(get('environments/'+ENVIRONMENT),get('environments/'+ENVIRONMENT+'/deployment-branch-policies?per_page=100'))
    if type(r.get('ci_run_id')) is not int or r['ci_run_id']<=0:raise ValueError('Exact CI required')
    run=get('actions/runs/'+str(r['ci_run_id']))
    if (run['head_sha']!=r['ci_source_commit'] or run['head_branch']!='filip-guard-development'
            or run['name']!='Filip Guard Tests' or run['run_attempt']!=1 or run['event']!='push'
            or run['status']!='completed' or run['conclusion']!='success'):raise ValueError('Exact source CI required')
    jobs=get('actions/runs/'+str(r['ci_run_id'])+'/jobs?per_page=100')['jobs']
    names={'test','isolated-code-repair','real-wordpress','functional-browser-repair','real-infrastructure',
           'isolated-host-operations','container-persistence','large-package-stream'}
    if len(jobs)!=8 or {j['name'] for j in jobs}!=names or any(j['status']!='completed' or j['conclusion']!='success' for j in jobs):
        raise ValueError('All eight exact jobs required')
    sources=op.source_files()
    if set(r['source_sha256'])!=set(sources):raise ValueError('Complete reviewed execution manifest required')
    for name in sources:
        current=Path(name).read_bytes()
        if sha256(current).hexdigest()!=r['source_sha256'][name]:raise ValueError('Local source drift')
        archived=get('contents/'+name+'?ref='+r['ci_source_commit'])
        if base64.b64decode(archived['content'],validate=False)!=current:raise ValueError('Tested source drift')
    review=Path(r['dot_review_path']).read_bytes()
    if sha256(review).hexdigest()!=r['dot_review_sha256']:raise ValueError('Review bytes differ')
    op.validate_review_artifact(c,r,json.loads(review))
    if require_approval:
        run_id=int(os.environ['GITHUB_RUN_ID']);live=get('actions/runs/'+str(run_id))
        if (live['head_sha']!=sha or live['head_branch']!='filip-guard-development' or live['event']!='push'
                or live['run_attempt']!=1 or live['path']!='.github/workflows/quality-009-v3.yml'):
            raise ValueError('Exact approved workflow run required')
        approval_gate(get('actions/runs/'+str(run_id)+'/approvals'),sha,run_id)
    return action


def main():
    import sys
    def get(path):
        req=urllib.request.Request('https://api.github.com/repos/Ciobanu87/filip-guard/'+path,
            headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'})
        with urllib.request.urlopen(req,timeout=20) as response:return json.load(response)
    action=verify(get,require_approval=sys.argv[1:]==['--approved'])
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:f.write('operation='+action+'\n')

if __name__=='__main__':main()
