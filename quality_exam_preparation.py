"""QUALITY-009 offline handoff. No dispatch, credentials or ledger mutation.

Only public evaluator packets enter this process. A hash commitment is not proof
of evaluator independence: ChatGPT/Dot must review custody separately. Historical
aggregates are evidence of the last retained journal read, never today's balance.
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from advisor_groq import comparison_body
from code_investigator import Evidence, InvestigationRequest, SourceFile


MODEL = 'openai/gpt-oss-120b'
FREEZE_FILES = ('quality_exam_preparation.py', 'code_investigator.py', 'advisor_groq.py', 'advisor_ledger.py', 'runtime_state.py',
    'code_repair_lab.py', 'repair_investigation_loop.py', 'common_autofix.py',
    'isolated_code_adapter.py', 'polyglot_code_lab.py', 'verified_external_backups.py',
    'operations_controlled_comparison.py', 'comparison_controlled_batches.py',
    'tests/ai_model_evaluation/budget.py')


def investigator_freeze(root):
    """Commit the existing investigator/lab/broker sources before Dot authors cases."""
    files = {name: sha256((Path(root) / name).read_bytes()).hexdigest() for name in FREEZE_FILES}
    digest = sha256(json.dumps(files, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {'files': files, 'sha256': digest,
        'scope': 'selected-source-files-not-runtime-or-dependency-attestation'}


def _integer(value):
    if type(value) is not int or value < 0:
        raise ValueError('Nonnegative integer evidence required')
    return value


def _digest(value):
    if type(value) is not str or not re.fullmatch('[a-f0-9]{64}', value):
        raise ValueError('SHA-256 commitment required')
    return value


def reconcile_history(metrics, closure, progress):
    """Cross-check saved aggregates and response usage without inventing calls.

    metrics.real_ai_calls is activity of the read-only export operation (zero),
    NOT lifetime usage. Intents already reconciled to authority are not added a
    second time. No cached evidence can grant a new inference authorization.
    """
    attempts = _integer(metrics['attempts'])
    counts = []
    known_total = unknown_charge = known_calls = unknown_calls = 0
    for model, record in metrics['models'].items():
        n = _integer(record['attempts'])
        known = _integer(record['known_usage_calls'])
        unknown = _integer(record['unknown_usage_calls'])
        prompt = _integer(record['prompt_tokens'])
        output = _integer(record['completion_tokens'])
        total = _integer(record['known_total_tokens'])
        charge = _integer(record['unknown_conservative_reserved_tokens'])
        if n != known + unknown or total != prompt + output or charge != unknown * 7096:
            raise ValueError('Inconsistent per-model accounting')
        rows = [r for r in metrics['responses'] if r[0] == model]
        if len(rows) != known or any(len(r) != 8 for r in rows):
            raise ValueError('Missing known response usage')
        seen = set()
        for row in rows:
            identity = tuple(row[:3])
            if identity in seen:
                raise ValueError('Duplicate response usage')
            seen.add(identity)
            for value in row[3:7]:
                _integer(value)
            if row[3] + row[4] != row[5] or row[6] > row[4]:
                raise ValueError('Reasoning must remain a subset of completion')
        if (sum(r[3] for r in rows), sum(r[4] for r in rows), sum(r[5] for r in rows)) != (prompt, output, total):
            raise ValueError('Response sums differ from model usage')
        counts.append(n)
        known_calls += known
        unknown_calls += unknown
        known_total += total
        unknown_charge += charge
    if len(metrics['responses']) != known_calls or sum(counts) != attempts:
        raise ValueError('Unreconciled model or response count')
    data = progress['data']
    if any(n != attempts for n in (closure['preserved_attempts'],
            progress['control']['attempts_consumed'], data['attempts_consumed'],
            data['attempts_consumed_upper_bound'])):
        raise ValueError('Saved journals disagree; do not lower or reset counters')
    ceiling = _integer(closure['historical_call_ceiling'])
    if (ceiling != data['maximum_attempts'] or attempts > ceiling
            or metrics['known_total_tokens'] != known_total
            or metrics['unknown_conservative_reserved_tokens'] != unknown_charge
            or metrics['conservative_lifetime_token_charge'] != known_total + unknown_charge):
        raise ValueError('Unreconciled aggregate accounting')
    if (closure['maximum_additional_ai_calls'] != 0
            or data['status'] != 'closed_by_owner'
            or progress['control']['status'] != 'closed_by_owner'):
        raise ValueError('This preparation requires the retained closed-contest state')
    return {'historical_attempts': attempts, 'known_usage_calls': known_calls,
        'unknown_usage_calls': unknown_calls, 'known_total_tokens': known_total,
        'unknown_reserved_tokens': unknown_charge,
        'historical_conservative_token_charge': known_total + unknown_charge,
        'historical_ceiling': ceiling, 'historical_arithmetic_difference': ceiling-attempts,
        'authorized_additional_calls': 0, 'current_daily_balance_verified': False,
        'live_authoritative_ledger_read': False, 'all_account_usage_reconciled': False,
        'source_workflow_run': metrics['source_workflow_run'],
        'scope': 'saved-contest-journal-export-only-not-current-account-or-other-projects'}


def prepare_public_case(public, commitment, *, investigator_freeze_sha256, profile='frozen-v1'):
    """Serialize an evaluator-owned public snapshot; never open its oracle.

    Strict allowlists reject accidentally attached healthy/reference/hidden data.
    Maliciously mislabeled source text still requires independent custody review.
    This function does not execute even public test code supplied in a packet.
    The historical default preserves existing commitments. documented-v2 is an
    offline candidate only: changed wire bytes need a new reviewed admission;
    an evaluator commitment alone grants no permission to dispatch them.
    """
    if set(public) != {'id', 'source', 'symptom', 'contract', 'public_checks'}:
        raise ValueError('Only the public contract and broken source are admitted')
    if set(commitment) != {'case_id', 'public_sha256', 'oracle_sha256',
            'evaluator_sha256', 'investigator_freeze_sha256', 'author', 'lineage'}:
        raise ValueError('Separate evaluator commitment required')
    canonical = json.dumps(public, sort_keys=True, ensure_ascii=False,
                           separators=(',', ':'), allow_nan=False).encode()
    if (commitment['case_id'] != public['id']
            or commitment['public_sha256'] != sha256(canonical).hexdigest()
            or commitment['author'] != 'Dot'
            or commitment['lineage'] != 'fresh-independent-after-freeze'
            or commitment['investigator_freeze_sha256'] != investigator_freeze_sha256):
        raise ValueError('Unbound, stale or nonindependent public handoff')
    for name in ('public_sha256', 'oracle_sha256', 'evaluator_sha256', 'investigator_freeze_sha256'):
        _digest(commitment[name])
    request = InvestigationRequest(public['id'], (SourceFile('site_logic.py', public['source']),),
        (Evidence('symptom_1', 'synthetic-observation', public['symptom']),
         Evidence('contract_1', 'operator-contract', public['contract']),
         Evidence('public_checks_1', 'public-reproduction', public['public_checks'])), {})
    body, request_digest = comparison_body(request, MODEL, profile=profile)
    return {'case_id': public['id'], 'request_sha256': request_digest,
        'payload_sha256': sha256(body).hexdigest(), 'payload': json.loads(body),
        'payload_bytes': len(body), 'commitment': dict(commitment),
        'input_token_count_verified': False, 'inference_authorized': False,
        'independence_custody_verified': False}


def prepare_public_exam(cases, *, investigator_freeze_sha256, minimum_defects=3, profile='frozen-v1'):
    """Assemble all first-turn packets offline, without granting dispatch rights."""
    if type(minimum_defects) is not int or minimum_defects < 3 or len(cases) < minimum_defects:
        raise ValueError('At least three independently authored distinct cases required')
    packets = [prepare_public_case(row['public'], row['commitment'],
        investigator_freeze_sha256=investigator_freeze_sha256, profile=profile) for row in cases]
    if len({p['case_id'] for p in packets}) != len(packets):
        raise ValueError('Repeated case is not a distinct defect')
    sources = {sha256(row['public']['source'].encode()).hexdigest() for row in cases}
    if len(sources) != len(cases):
        raise ValueError('Repeated source cannot establish distinct defects')
    return {'packets': packets, 'minimum_possible_real_calls': len(packets),
        'fresh_lineage_independently_reviewed': False, 'ready_for_inference': False,
        'automatic_retries': 0, 'automatic_fallback': False}


def preparation_report(root):
    """Read fixed public evidence paths only; output never implies readiness."""
    root = Path(root)
    paths = ('reports/ai-comparison-final-metrics-20261201.json',
             'reports/ai-comparison-closure-20261201.json',
             'reports/ai-comparison-live-progress.json')
    raw = [(root / name).read_bytes() for name in paths]
    history = reconcile_history(*(json.loads(value) for value in raw))
    plan = json.loads((root / 'deployment/FILIP_GUARD_FINAL_EXAM_PLAN.json').read_text())
    n = _integer(plan['unknown_defect_exam_protocol']['minimum_distinct_defects'])
    if n < 3 or plan['new_real_ai_calls_authorized'] is not False:
        raise ValueError('Retain mandatory distinct defects and inference hold')
    return {'schema': 'filip-guard-quality-009-preparation-v1',
        'investigator_freeze': investigator_freeze(root),
        'history': history, 'evidence_sha256': {p: sha256(v).hexdigest() for p, v in zip(paths, raw)},
        'minimum_distinct_defects': n, 'minimum_possible_real_calls': n,
        'minimum_assumption': 'one successful fresh candidate per distinct defect; no guarantee',
        'planning_input_reservation_per_call': 3000,
        'planning_output_cap_per_call_including_reasoning': 4096,
        'planning_total_reserved_tokens': n * 7096,
        'reservation_is_not_measured_or_guaranteed_prompt_usage': True,
        'exact_new_packet_token_estimate': None,
        'automatic_retries': 0, 'automatic_fallback': False,
        'ready_for_inference_approval': False, 'quality_acceptance_009_completed': False,
        'blocked_by': ['Dot independent fresh fixtures and custody review',
            'exact public packets frozen and offline evaluator rehearsal',
            'existing contest broker admits only old corpus; fresh exam admission must be bound after Dot handoff without resetting history',
            'current authoritative consumption/quota/free-plan admission evidence',
            'purpose-specific real-inference approval and broker admission'],
        'new_real_ai_calls': 0, 'oracle_access': False, 'migration_started': False}


if __name__ == '__main__':
    print(json.dumps(preparation_report(Path(__file__).resolve().parent), indent=2, sort_keys=True))
