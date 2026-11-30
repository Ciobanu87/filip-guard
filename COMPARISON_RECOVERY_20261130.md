# Approved comparison recovery — 2026-11-30

This supersedes the original per-model call allocation, not the corpus or safety gates.
Owner approval: exactly one additional 120B qualification after offline validation,
the still-unused original 20B qualification, and at most 89 corpus calls per model.
The original failed 120B attempt remains failed with unknown provider usage and
its 7096-token conservative charge. No historical cause, quota or success is invented.

## Frozen fairness

Both models receive all 30 original scenarios and the unchanged scoring rubric,
hidden evaluator, input context, high reasoning, strict schema, 3000 input-token
reservation, 4096 completion ceiling, 240-second case deadline and 61-second global
pacing. Each has 3 calls per case except `configuration-security-6`, which has 2
for BOTH models. The existing counterbalanced whole-case order remains unchanged.
No unused calls transfer between models or cases. Qualification calls do not score.
The immutable per-case limits are selected before further model exposure.

Allocation: 1 historical failure + 1 additional 120B qualification + 1 original
20B qualification + 89 + 89 corpus calls = at most 181 attempts. The total ceiling
remains 182; its final spare slot authorizes no retry, extra case or stability call.

## Explicit, narrow recovery

`ComparisonLedger.authorize_requalification(owner_approved=True)` adds only the
bound authorization table after validating the earlier additive reconciliation
audit and exact original failed call. It never updates/deletes original calls,
usage, responses or diagnostics. Only that one immutable historical failure may
be terminal for future admission. Any other reserved/received/failed attempt
still holds all new sends. The new synthetic healthy calibration has a separate
`calibration-requalification` identity; only 120B may consume it once. Original
request/digest uniqueness and both valid qualification requirements remain active.

The matching controller is private and persistent in Oracle Cloud Shell, separated
from the key-bearing authority. It is seeded once from the exact reconciled
authority history, never reset on restart. A permanent controller reservation
precedes dispatch. The authority retains the response, the controller persists
its validated receipt, and only then sends a bound ACK. Lost replies use recovery,
never inference replay. Existing controller loss/divergence holds execution.

The fixed memory-only Oracle launcher still validates the existing credential
descriptor and drops privilege before key read/network access. No package, daemon,
listener, application configuration or generated candidate code is installed on
Oracle. Existing Qwen, monitoring, production and main remain untouched.

## Execution and remaining external condition

`operations_comparison_resume.py` plus the frozen source-only payload runs in
Cloud Shell using the existing key path. Strict SSH authenticates against the
original Console History ED25519 public key in a temporary private trust file.
Existing known_hosts is untouched. Source/payload hashes are verified by the
one-command owner launcher before execution. An exclusive controller lock blocks
concurrent launchers. A detached child survives ordinary terminal disconnection;
Cloud Shell lifetime is not guaranteed. Re-entry never automatically repeats a send.

This bounded runner performs only the two authorized qualifications. Successful
receipts establish actual response compatibility and effective inference access
at that time. They do NOT prove the remaining daily account quota, other account
traffic or reset. The source does not fabricate those proofs from minute headers.
It explicitly reports `both-qualified-account-quota-evidence-required` and does
not expose corpus cases while evidence is absent. The owner's conditional corpus
authorization persists; no second request for that same authorization is needed
once the external quota/safety conditions and isolated evaluator are ready.

This document describes implementation and approved bounds, not successful live
qualification, a started contest, a winner or verified account allowance.
