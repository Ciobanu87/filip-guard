"""Exact request ceilings for an unapproved future run; no execution authority."""
import math

MODELS=('openai/gpt-oss-120b','openai/gpt-oss-20b')
CASES=30
OWNER_CONDITIONAL_CALL_CEILING=182
OPTIONAL_STABILITY_APPROVED=False
CALLS_PER_CASE=3
CALIBRATION_PER_MODEL=1
STABILITY_CASES_PER_MODEL=5
INPUT_TOKEN_CAP=3000
OUTPUT_TOKEN_CAP=4096  # Includes reasoning, not only the final JSON answer.
RESERVED_TOKENS_PER_CALL=INPUT_TOKEN_CAP+OUTPUT_TOKEN_CAP
CASE_DEADLINE_SECONDS=240
CALL_DEADLINE_SECONDS=60
MINIMUM_REQUEST_GAP_SECONDS=61


def plan(*,include_stability=False):
    if type(include_stability) is not bool:raise ValueError('Explicit optional stability stage required')
    incidents=CASES+(STABILITY_CASES_PER_MODEL if include_stability else 0)
    maximum_per_model=CALIBRATION_PER_MODEL+incidents*CALLS_PER_CASE
    minimum_per_model=CALIBRATION_PER_MODEL+incidents
    # Conservative single shared pool, never assume additive model quotas.
    daily_reserved_tokens=160000
    daily_calls=daily_reserved_tokens//RESERVED_TOKENS_PER_CALL
    return {'models':list(MODELS),'cases_per_model':CASES,'max_calls_per_case':CALLS_PER_CASE,
        'calibration_calls':len(MODELS)*CALIBRATION_PER_MODEL,
        'stability_included':include_stability,
        'minimum_calls_if_one_call_per_incident':minimum_per_model*len(MODELS),
        'maximum_calls_per_model':maximum_per_model,'maximum_calls_total':maximum_per_model*len(MODELS),
        'max_input_tokens_per_call':INPUT_TOKEN_CAP,'max_completion_tokens_per_call':OUTPUT_TOKEN_CAP,
        'reserved_tokens_per_call':RESERVED_TOKENS_PER_CALL,
        'reserved_tokens_total':maximum_per_model*len(MODELS)*RESERVED_TOKENS_PER_CALL,
        'max_tokens_per_case':CALLS_PER_CASE*RESERVED_TOKENS_PER_CALL,
        'request_gap_seconds':MINIMUM_REQUEST_GAP_SECONDS,
        'daily_call_ceiling_at_reference_quota_with_reserve':daily_calls,
        'quota_days_at_full_reservation_shared_pool':math.ceil(maximum_per_model*len(MODELS)/daily_calls),
        'owner_conditional_call_ceiling':OWNER_CONDITIONAL_CALL_CEILING,
        'optional_stability_approved':OPTIONAL_STABILITY_APPROVED,
        'configured_account_limits_confirmed_from_owner_screenshot':True,
        'free_plan_confirmed':False,'model_permissions_confirmed':False,
        'remaining_quotas_confirmed':False,
        'account_quotas_confirmed':False,'real_inference_authorized':False,
        'paid_fallback_allowed':False,'budget_lei':0}
