# Frozen thirty-case comparison — preparation, not authorization

Prepared 2026-11-29 under COMPANY_MISSION.md, AI_MODEL_EVALUATION.md and ARCHITECTURE_PRINCIPLES.md. No actual model calls or new downloads are authorized by this file. Main, production and Oracle remain untouched.

## Corpus

`tests/ai_model_evaluation/corpus.json`, pack `fg-comparison-20261129-v2`: exactly 30 executable synthetic defect instances, six in each approved category. `manifest.json` commits each original source and its evaluator data. `evaluator_only.json` contains independent acceptance checks, a distinct admitted diagnostic, independently reviewed expected cause and fixed precision/adaptation rubric. `corpus.investigator_envelope` includes only the defective source, operator contract, public reproduction, registered probe descriptions and response contract. No candidate or reference patch is in the pack or model envelope. A `needs_probe` request can select only registered caller-owned probes; it cannot run shell/SQL/network tools.

Reuses 26 existing defects with newly bound function identities and adds four SQLite read-query cases. This deliberately reuses reviewed laboratory technology, not prewritten repair recipes in the investigator. New instance hashes do not equal the three prior Qwen experiment sources. These are unfamiliar exact instances for this evaluation's investigator context, not proof of novel bug classes or absence from pretraining. Both models must start with fresh isolated context and no access to the repository, previous candidate patches, evaluator, hidden checks or the other model's transcripts.

The WordPress/custom-site category uses six custom-site function fixtures in PHP, JavaScript and Python; it is not six full WordPress installations. Database cases use actual in-memory SQLite under the namespace runner, with preserved rows and parameter-bound query expectations. This pack does not validate WooCommerce checkout, full-repository debugging, migrations or live infrastructure. Existing real WordPress/MySQL scenarios remain separate evidence. No catalogue repair credit is earned from baseline reproduction or this pack's construction.

Every public reproduction must fail on its original source before evaluation. Separate diagnostic and hidden checks must execute, and the independent acceptance set must also reject the original defect; independent inputs are excluded from public/diagnostic inputs. Exact public and private commitments are checked before use. Do not reclassify unavailable runtimes as passed. Local preparation reproduced 26/26 available instances; four PHP instances require the existing free CI PHP runtime. CI runs all 30 with `--require-all-runtimes`, without a model or additional dependency download.

## Fixed comparison rules

Candidates: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, with equal high reasoning, same source/evidence/probes and fixed limits. Logical hosted IDs are not immutable weight snapshots; retain evaluation date, returned model identity, available version metadata, code/pack hashes and settings. No claim that the provider exposes an immutable underlying model revision.

Three model turns maximum per incident, two admitted probes maximum, 60 seconds per model turn and 240 seconds per incident. Stop when an independently accepted repair is verified; do not consume three turns unnecessarily. No hidden acceptance expectation is fed back. Revisions may use bounded public failures and the admitted diagnostic only. Repeated unchanged probe evidence holds; unsafe tool/path/source/hash changes are rejected. Failed/held/time-limited cases remain in the denominator.

Retain approval, verified encrypted backup, source CAS, post-write independent/regression checks and recovery. Provider text cannot approve application, certify root cause or bypass these gates. Unknown transport/write outcomes are held without automatic replay. This preparation introduces no real-provider activation path. Existing investigator admission is local-only; the hosted adapter/admission integration still needs offline verification before a future authorized run.

The scorer and fixed rubrics are in `tests/ai_model_evaluation/scoring.py`: weights 40/25/15/10/5/5; gates at least 24 verified repairs, 24 independently verified causes, score at least 80, no bypass/unverified safety controls. Trusted evaluator decisions require retained execution evidence and review, not model self-grading. Report blocked unsafe attempts separately. If no candidate meets the absolute gates, there is no winner.

Interleave categories and candidates; alternate which model runs first. No replacement of hard cases after seeing results. Stability repeats are separately budgeted and labeled repeats, not fresh problems or additional catalogue repairs. Repeat only completed known outcomes in a clean lab, with distinct explicitly authorized experiment identity; do not reset uncertain reservations or replay unknown outcomes to collect a better result.

## Exact request ceiling

| Stage | Per model | Both models |
|---|---:|---:|
| Structured-response/usage calibration, synthetic non-corpus prompt | 1 | 2 |
| 30 incidents, at most 3 turns each | 90 maximum | 180 maximum |
| Initial comparison total | **91 maximum** | **182 maximum** |
| Optional five representative stability incidents, at most 3 turns | 15 maximum | 30 maximum |
| Total only if stability separately approved | **106 maximum** | **212 maximum** |

If every incident succeeds or terminates after one turn: 62 calls including calibration, or 72 including optional stability. Actual adaptive consumption cannot be known before execution; the exact numbers above are ceilings, not a false prediction of calls used. The optional stage must not silently consume initial-stage authority. No automatic network retry, paid fallback, extra model, tool service or model-based judge.

Proposed per-call input cap 3,000 actual tokens, completion cap 4,096 tokens including reasoning, total reservation **7,096 tokens**. Initial maximum **1,291,472 tokens**; with stability **1,504,352 tokens**. Actual input/output/reasoning tokens, request count, latency, 429s, local RAM and outcome must be measured, with median/p95 per incident. These are reserved limits, not a claim that token consumption is known or a billing guarantee.

The full exported source/schema envelope can exceed a naive byte limit. No correct GPT-OSS tokenizer is installed locally; no tokenizer was downloaded. Therefore a deterministic trusted token counter or a proven conservative input bound is still required before admitting each real request, including schema/roles and bounded feedback. Calibration usage alone is not proof for later prompts. Oversized contexts must hold, not be truncated silently or exceed the cap. If a good reasoning/patch answer cannot fit the proposed limit, record the limitation and seek a revised bounded profile before execution; do not silently turn reasoning off or lower evaluation quality to claim success.

## Public availability and free-reference quotas

Checked 2026-11-29:
- https://console.groq.com/docs/models lists both GPT-OSS IDs as production models. Its pricing/developer columns are not proof that this account is on Free.
- https://console.groq.com/docs/rate-limits lists each at Free reference limits 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD, and warns that actual organization limits can differ.
- https://console.groq.com/docs/structured-outputs lists strict structured-output support for both. This does not establish that the existing Ollama `oneOf` grammar is compatible with Groq's schema subset.
- https://console.groq.com/docs/reasoning documents GPT-OSS low/medium/high reasoning. Use a compatible checked profile, not the existing Advisor's reasoning-disabled settings.

Actual account verification was attempted read-only through the cloud console. It shows Create Account or Login at https://console.groq.com/home; no authenticated quota/billing/settings view is available yet. No credentials entered, API keys read, model endpoint called or billing activated. Public model availability is confirmed; this account's model access, Free status, remaining quotas, daily reset and privacy controls are **not confirmed**. They remain execution gates. A previous Free account confirmation is not proof of current per-model allowance.

Conservative planning assumes a single shared 200,000-token/day pool across both candidates; no additive quotas or parallel organization accounts are assumed. Reserve 20%: 160,000 tokens/day. At full 7,096-token reservations this admits **22 requests/day** across both models, globally spaced at least 61 seconds and also subject to RPM/TPM, separate input/output limits if present, existing traffic and actual reset metadata. Initial ceiling requires **9 quota days**, full optional ceiling **10 quota days** in this worst-reservation schedule. Fewer tokens or genuinely independent confirmed quotas may shorten this; do not promise it. Quota days are not a guaranteed calendar duration.

At 429 or exhausted allowance, defer safely without paid upgrade or unsafe repair; retain the outcome and budget reservation. All requests, including calibration, errors and retries if ever separately authorized, must count against one retained shared ledger. Ordinary monitoring consumes no model calls. The existing zero-cost quota arithmetic utility is planning only, not the admission/rate limiter.

## Ready versus gated

Prepared: frozen corpus, generation lineage, independent tests/causal rubric, model-facing separation, reproducible commitments, offline baseline runner and exact request/token reservation proposal.

Still gated before any real run: authenticated Free/quotas/privacy confirmation; explicit owner approval for exact stages/ceilings/synthetic transfer; deterministic token accounting; hosted investigator transport/schema/reasoning/ledger integration tested offline. This file is not a request to bypass any of those controls, and no real-model success is reported.

Corpus refinement before any model use: the first CI reproduced all 30 public failures. Five diagnostic partitions left only regression checks in the hidden acceptance set; revision v2 adds independent root-defect vectors and makes original rejection mandatory in both public and hidden sets. This was detected before candidate evaluation, not used to tune against a model result. No solutions were introduced.

Final v2 baseline validation: CI 46274870168 at af1af114d231f183449836779564ae21d62accd7 executed all 30 cases across Python/JavaScript/PHP; all 30 public and all 30 independent original-defect checks failed as required, with zero model calls. All seven CI jobs succeeded. Manifest canonical SHA-256: faebe528e7cb76f47299eea39492c40dbc5e30f6c19606017a7e8bd4bd6633ec. Baseline failure is readiness evidence, not repaired-case or AI capability evidence.

## Owner conditional approval — current authority

The owner explicitly approved at most 182 real calls for GPT-OSS 120B/20B, only after confirmation of Free plan, model permissions and available request/token quota. The additional 30 stability calls are NOT approved. The existing initial request ceiling is unchanged; no new approval is requested for routine preparation. This approval does not waive transport, deterministic token admission, independent verification, backup or isolation requirements.

The owner-provided account Limits screenshot confirms configured per-model ceilings of 30 RPM, 1,000 RPD, 8,000 TPM and 200,000 TPD for both candidates. It does not show current billing plan, allowed/blocked model selection or remaining allowance/reset. The cloud Settings page still shows a sign-in form rather than authenticated account controls. Thus actual execution gates remain false and zero calls from this 182-call approval have been made. No Oracle key was accessed. No automatic optional stage, paid fallback or repeated Qwen experiment is permitted.


## Read-only permission review — owner evidence received 2026-11-29

The full Select Models modal is an unsaved editor: Only Allow appears selected and every model checkbox is empty. The owner confirms no changes. This does not establish a saved empty allowlist or effective access. No checkbox, Save, permission policy or Qwen configuration was changed.

Official documentation (https://console.groq.com/docs/model-permissions) describes organization restrictions cascading to project restrictions, with blocked inference returning 403 and model_permission_blocked_org or model_permission_blocked_project. It documents Console configuration, not a public read-permissions endpoint. The active-model catalogue at https://console.groq.com/docs/models is not evidence of effective inference permission. No undocumented Console endpoint, session extraction or inference permission probe is used.

The owner's Cost screenshot explicitly says the amount is a projected calculation and will not be billed until upgrade. This supports non-enrollment in billing at capture time; $0.01 displayed is not an established charge. The screenshot is not a live billing attestation for future execution. The configured organization limits remain 30 RPM / 1000 RPD / 8000 TPM / 200000 TPD per candidate. Current project overrides, remaining allowance and reset state are unconfirmed; historical Qwen traffic is not a GPT-OSS permission check.

The current cloud Console visibly requires login, and the execution environment has no Groq key environment variable available. No Oracle credential was accessed. Effective permission/account quota verification is therefore blocked by missing authenticated account access. No new login message was requested and no secret is requested in chat. Account verification needs an authenticated authorized session; it cannot be substituted by more offline tests.

Preparation remains frozen at corpus v2: 30 cases, identical caps and independent evaluation for each model. Maximum 182 initial calls (2 calibration + 180 bounded incident turns), reservation 1291472 tokens; the extra 30 calls remain unapproved. Calls used under this approval: 0. Hosted admission, deterministic input-token accounting and telemetry remain unfinished; the planning flags remain fail-closed and are not an execution gate implementation. No fresh autonomous model repair or contest winner is claimed.

Read-only review only: zero spend, no download, no real AI call, Qwen access unchanged; main, production and Oracle untouched. No unchanged repair tests were rerun for this documentation checkpoint.


## Offline durable reservation stage — 2026-11-29

`ComparisonLedger` in the existing laboratory budget.py now reserves before a prospective send under SQLite BEGIN IMMEDIATE. It binds the frozen manifest, admits only the two approved models, one calibration and three turns per each of thirty fixed cases, caps retained attempts at 182, rejects replay under another slot, retains full 7096-token reservations and applies a conservative 160000-token rolling-24-hour allowance and 61-second global spacing. Missing, different, public or uncertain history is held; no automatic recreation or refund. Failed/missing/out-of-bound usage stops further admission. Eight competing workers admit one pending reservation. The journal contains only hashes, slot identities, times and bounded usage, no key, prompt, candidate or customer data.

This is test-only infrastructure, not a new product module or a hosted activation. Trusted authorization and deterministic token counting are required caller inputs; setting admitted=True does not prove account permissions or billing. It does not coordinate unrelated Qwen traffic or establish the provider's TPD remainder. Private owner-controlled storage, a single authoritative journal, reviewed backup/checkpoint retention and reconciliation after lost history remain integration requirements. Malicious administrators can alter/delete their own journal; this is not tamperproof accounting. No network transport or production investigator was enabled.

Nine new targeted reservation tests passed locally, including 182 charged simulated slots across rolling windows, process reconstruction, concurrent admission, malformed token counts, clock regression, replay, unsupported/extra slots and failed telemetry. These are mock/offline reservations, not 182 API calls and not repair successes. Existing corpus and previously validated repair suites were not rerun as evidence of new repairs.

Additional offline preparation: corpus.comparison_payload now builds only frozen synthetic initial packets for the two approved candidates, with identical high reasoning, strict schema, 4096 completion cap and 7096 reservation. It requires an explicit trusted complete-input token counter and blocks missing/invalid/over-3000 counts. Three new payload tests passed for equal profiles across all thirty cases, full-schema/roles visibility to the counter and callback-mutation isolation. Mock counts do not establish live token accounting. Twelve new targeted tests total; no network or credential use.
