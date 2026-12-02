"""Execute captured candidates in disposable labs; never make fresh AI claims."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from maintenance_benchmark import execute_fixture, summarize


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--require-all-runtimes',action='store_true')
    args=parser.parse_args()
    directory=Path(__file__).parent
    read=lambda name:json.loads((directory/name).read_text())
    fixtures=read('fixtures.json')['fixtures']
    holdouts=read('holdout_calls.json')['checks']
    replies=read('generated_candidates.json')['responses']
    if len(fixtures)!=40 or len({f['id'] for f in fixtures})!=40:
        raise ValueError('Exactly forty distinct executable fixtures required')
    reports=[execute_fixture(f,holdouts[f['id']],replies[f['id']],approve_disposable=True) for f in fixtures]
    recovery=[]
    for runtime in ('python','javascript','php'):
        f=next(f for f in fixtures if f['runtime']==runtime)
        recovery.append(execute_fixture(f,holdouts[f['id']],replies[f['id']],approve_disposable=True,force_rollback=True))
    for identifier in ('DB-003','DB-004','DB-007','DB-008'):
        f=next(f for f in fixtures if f['id']==identifier)
        recovery.append(execute_fixture(f,holdouts[identifier],replies[identifier],approve_disposable=True,force_rollback=True))
    summary=summarize(read('cases.json')['cases'],reports)
    print(json.dumps({'summary':summary,'reports':reports,'forced_recovery':recovery,
        'production_active':False,'external_model_calls':0},sort_keys=True))
    allowed={'applied'} if args.require_all_runtimes else {'applied','unavailable'}
    valid=all(r['status'] in allowed for r in reports)
    valid=valid and all(r['status']=='unavailable' and not args.require_all_runtimes or
        r['status']=='rolled_back' and r['final_source_matches_original'] and r['encrypted_backup_verified'] for r in recovery)
    return 0 if valid else 1

if __name__=='__main__':raise SystemExit(main())
