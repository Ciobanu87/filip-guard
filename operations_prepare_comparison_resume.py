"""Build the frozen source-only phone handoff, entirely offline."""
import importlib.util
import json
from pathlib import Path
from operations_oracle_groq_presence import comparison_source_bundle,prepare_comparison_dispatch
from operations_comparison_resume import digest

ROOT=Path(__file__).resolve().parent


def prepare():
    spec=importlib.util.spec_from_file_location('resume_corpus',ROOT/'tests/ai_model_evaluation/corpus.py')
    corpus=importlib.util.module_from_spec(spec);spec.loader.exec_module(corpus)
    public,_,manifest=corpus.load()
    envelopes={e['id']:corpus.review_request(corpus.request_for_fixture(e['fixture'])) for e in public['cases']}
    manifest_hash=digest(manifest);envelopes_hash=digest(envelopes)
    bundle,bundle_hash=comparison_source_bundle(ROOT)
    policy=(ROOT/'deployment/comparison-recovery-evaluation-plan.json').read_text()
    import hashlib
    evaluation=json.loads(policy)
    expected={r['id']:2 if r['id']=='configuration-security-6' else 3 for r in manifest}
    if evaluation['case_call_limits']!=expected or sum(expected.values())!=89:
        raise ValueError('Frozen equal 89-call policy required')
    for path,commitment in evaluation['source_sha256'].items():
        if hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=commitment:
            raise ValueError('Frozen scenario/evaluator/scoring source changed')
    budget=next(r for r in bundle['modules'] if r['name']=='fg_comparison_budget')
    # The policy constant is obtained from already reviewed source, without an inference factory.
    spec=importlib.util.spec_from_file_location('resume_budget',ROOT/'tests/ai_model_evaluation/budget.py')
    runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
    command,_=prepare_comparison_dispatch(bundle,{},expected_bundle_sha256=bundle_hash,
        expected_manifest_sha256=manifest_hash,expected_envelopes_sha256=envelopes_hash,
        expected_reservation_policy_sha256=runtime.RESERVATION_POLICY_SHA256,admission={})
    return {'bundle':bundle,'bundle_sha256':bundle_hash,'manifest':manifest,
        'manifest_sha256':manifest_hash,'initial_envelopes':envelopes,
        'envelopes_sha256':envelopes_hash,'remote_command':command,
        'evaluation_plan':evaluation,'authority_journal_reset_allowed':False,
        'provider_daily_quota_verified':False,'budget_lei':0}


if __name__=='__main__':
    (ROOT/'deployment/comparison-resume-source.json').write_text(
        json.dumps(prepare(),sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
