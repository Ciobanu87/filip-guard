# Conditional AI approval and incident prioritization — 2026-11-29

Current owner mission, model protocol and architecture principles were read before this stage. No new product module or service was introduced.

## Real-model authority and present gates

Owner approval: at most 182 calls, GPT-OSS 120B and 20B, synthetic data, and only after Free plan, model permissions and available request/token quotas are confirmed. Optional 30 stability calls are not approved. No calls have been made against this new authority. Existing one-shot Qwen acquisition remains disabled; main, production and Oracle remain untouched.

The owner's Limits screenshot establishes configured ceilings for each candidate: 30 requests/minute, 1,000/day, 8,000 tokens/minute, 200,000/day. These are organization-level ceilings (the project-limits view was off). They do not prove effective project overrides or remaining allowance. It shows neither billing tier nor the allow/block selection nor present use/reset. The cloud Settings page currently shows a sign-in form. Therefore Free plan, model permission and remaining quota gates remain unconfirmed, and execution remains disabled. This is not an assertion that the user's own signed-in phone session is unauthenticated.

The thirty-case v2 corpus was already finalized and validated in CI 46275171813: every public and independent original-defect baseline is rejected. No repeat real inference or unnecessary local rerun was performed. Hosted investigator admission/schema/reasoning integration and deterministic input-token accounting remain technical gates before any actual competition. This stage's boolean proposal metadata is not a working live-provider admission mechanism. The 182 ceiling is persistent planning authority, not permission to bypass those gates or reach 212 calls.

## What existed

- Durable per-site schedules and findings, account/site authorization, bounded requests and recovery attempts, fenced expiring leases and persistent runs.
- A read-only worker with a per-process batch limit; no AI or AutoFix invocation.
- Durable Advisor call accounting/cooldowns and independently guarded repair execution.
- Independent operator incident latches/observers; these report failures and do not schedule customer repairs.

Previously `MonitoringService.claim` ordered due checks by next due time/site ID only. Its per-site lease prevented duplicate work on one site but did not impose a shared active-lease cap across different sites. A batch-size limit alone did not provide cross-worker scarcity handling.

## Targeted completion in the existing monitoring service

`MonitoringService.claim` now reserves at most one unexpired enabled monitoring lease across the shared database, inside the same immediate transaction as job selection. This is a conservative development/pilot default, not a proven infrastructure capacity for thousands of sites. Different database deployments do not share this cap.

Only already-due, enabled checks with no active lease are candidates. Order:
1. Checks at least one hour overdue, to prevent indefinite starvation.
2. Sites whose previous monitoring check failed or was incomplete (`last_error`). This is monitoring uncertainty, not proof of a business-critical outage.
3. Sites with an unresolved High finding from the existing read-only observation pipeline.
4. Other due checks; older due time and site ID break ties deterministically.

Priority is determined before the 100-row candidate window, preventing an urgent eligible site from disappearing behind ordinary candidates. Finding matching is scoped to customer AND site; resolved findings confer no priority. Malformed priority JSON does not break the entire selection query. Authorization is still rechecked before claiming; priority neither advances a future due time nor grants credentials, AI calls, approval or repair authority.

Capacity scarcity leaves waiting schedules intact with no new run/reservation. Active jobs are not preempted; cancellation/completion or lease expiry lets another claimant progress. Claims are atomically limited across workers and restart. Expired workers are fenced from publishing; the cap is on live database leases, NOT a hard OS CPU/RAM cap or a guarantee that an old in-flight network read has already stopped.

## Verification and limits

Targeted monitoring/UI/guard integration: 44 tests passed locally. The added cases exercise observed outage priority without AI/repair access, deferred-site preservation, cancellation/progress, aging, not-due work, tenant isolation, resolved findings, malformed payloads, eight concurrent workers across sites, shared state after restart, and urgent work outside the original first 100 ordinary candidates. Model corpus/budget/scoring contracts: 25 tests passed locally after recording conditional authority; no provider calls.

This implements scarcity-aware scheduling for read-only monitoring, not a complete global AI investigation/repair dispatcher. There is no demonstrated cross-marketplace checkout/payment impact ranking, resource preemption of writes, multi-host capacity control or simultaneous repair guarantee. Never attach credentialed repair or real inference to the deliberately read-only monitoring worker to hide that gap. The existing Advisor ledger and independently guarded repair engine are the appropriate components to reuse for later admitted investigation/execution integration; this review does not activate that integration.

No catalogue repair credit is added for scheduling tests; coverage remains 53 verified repairs and 47 unexecuted cases. No new dependency, paid service, model/tokenizer download, external AI/SMTP/B2 call or Oracle operation. CI regression validation is justified because a shared monitoring admission/scheduling path changed; subsequent documentation-only checkpoint can skip CI.

## Confirmed CI checkpoint

Code commit fa0b851e9674997fb53c78e4f0dc490e32f93d61, workflow 46278549913: all seven jobs succeeded; 1155 general tests passed. The thirty-case corpus remains unchanged and the established isolated execution/WordPress/browser/infrastructure checks also passed. No model calls, optional stability calls or downloads were performed. This scheduling validation does not add catalogue repair credit. Documentation-only evidence update skips unchanged CI.
