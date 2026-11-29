"""Opt-in local evaluation. No download, credential or external provider option."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from advisor_provider import strict_json
from local_model_repair_validation import run_case

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--fixture',required=True)
    parser.add_argument('--independent-checks',required=True)
    parser.add_argument('--existing-ledger',required=True)
    parser.add_argument('--authorize-local-inference',action='store_true')
    parser.add_argument('--approve-disposable-repair',action='store_true')
    parser.add_argument('--model',default='qwen3:0.6b',choices=['qwen3:0.6b','qwen3:1.7b'])
    args=parser.parse_args()
    try:
        def read(path):
            p=Path(path)
            if p.stat().st_size>64000:raise ValueError('Bounded fixture required')
            return strict_json(p.read_text())
        report=run_case(read(args.fixture),read(args.independent_checks),args.existing_ledger,
            local_inference_authorized=args.authorize_local_inference,
            approve_disposable_repair=args.approve_disposable_repair,model=args.model)
    except Exception:
        report={'status':'held','reason':'local-evaluation-unavailable-or-invalid','changes_applied':False,
            'autonomous_repair_demonstrated':False,'external_model_calls':0,'production_active':False}
    print(json.dumps(report,sort_keys=True))
    raise SystemExit(0 if report.get('autonomous_repair_demonstrated') is True else 2)
