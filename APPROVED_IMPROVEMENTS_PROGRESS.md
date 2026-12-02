# Approved AutoFix consolidations — execution checkpoint

The current COMPANY_MISSION.md, AI_MODEL_EVALUATION.md and ARCHITECTURE_PRINCIPLES.md at owner commit 7a983f9 were read before resumed development. This checkpoint covers only the ten approved consolidations and existing repair mission.

## Demonstrated repair coverage

83 distinct catalogue scenarios now have repair evidence: 40 function cases, ten browser cases, 14 actual WordPress core cases, two on-disk SQLite index cases, five controlled runtime configuration cases (OPS-001 through OPS-005) and twelve actual WooCommerce integration cases. There are 17 cases without a demonstrated repair. Two of those have diagnostic-only tests; no abstention is counted as a repair. Case IDs and exact CI evidence are recorded in `tests/maintenance_100/validated_coverage.json`. Earlier counts are included, not additional repairs.

The separate actual Qwen3:0.6b experiment produced zero validated autonomous repairs from three fresh instances; it does not increase catalogue coverage. Its negative result is retained in `REAL_AI_RESULT_2026_11_29.md` and the sanitized JSON report.

## Ten-consolidation status

| Approved consolidation | Implemented evidence and remaining limit |
|---|---|
| 1. Functional Playwright tests | Nine actual browser repairs, synthetic form/booking/order interactions and forced rollback in a network-disabled container. Full real-store/booking-provider workflows remain untested. |
| 2. Failure memory | Reviewed failed candidates retained only after verified rollback and fresh backup/current-state checks; recalled as warnings, never success. Unknown outcomes excluded. |
| 3. Recent-change correlation | Bounded admitted source comparison exposes changed paths/hashes and observed-path overlap. No automatic causal claim or live Git/log collector. |
| 4. Faithful lab | Exact measured runtime/component/configuration digest contract; mismatch/drift blocks local investigation. Actual WordPress code repairs additionally pass a separate same-core/same-runtime installation. Automatic complete customer-platform cloning is not implemented. |
| 5. Granular recovery | Resource CAS/rollback and SQLite settings recovery preserve synthetic new orders/reservations/payments. Broad schema/data migrations and full commerce transaction recovery remain unproven. |
| 6. Runtime environment repair | Approved JSON/SQLite settings repairs, cache TTL fixture and actual permission-only repair with content-preserving rollback. Controlled synthetic worker replacement is now tested with readiness before the old process stops and new transactions preserved. Loopback Python reverse-proxy routing is also validated with the existing JSON adapter; this does not establish nginx/Apache/systemd support. Live service/cron and arbitrary host repair remain unimplemented. |
| 7. Compatible technical memory | Reviewed provenance, compatibility/version tags, expiry and revocation also apply to failure memory. Recalled text grants no repair authority. |
| 8. AI manipulation protection | Existing strict response/path/hash/probe contracts and isolated execution retained; retrieved knowledge, memory and change evidence remain untrusted data. No claim of universal injection resistance. |
| 9. AI resource limits/reuse | Local loop uses retained shared ledger budget and bounded iterations/context, with knowledge/memory retrieval. No replacement budget or unapproved external provider. Repeated unchanged probe evidence now holds before another model call. No autonomous reuse success rate claimed. |
| 10. Idempotency | Existing durable repair claims/CAS and local inference duplicate reservations survive restart; uncertain identical inference is never automatically retried. No live multi-host deployment claim. |

## Autonomous investigation limit

The local-model path was actually exercised with the official verified runtime/model in a loopback-only CI network namespace. Five retained reservations across three fresh synthetic instances yielded two contract-rejected cases and one abstention, with no candidate evaluated or applied. No autonomous repair was demonstrated. Further protocol/schema/diagnostic improvements have local tests only and must not be claimed as a new successful model evaluation. See `REAL_AI_RESULT_2026_11_29.md`.

## Saved stages

- de25c76: admitted local investigation and retained shared budget.
- c55aef9: nine browser repair scenarios and network-disabled CI.
- a858d1c: reviewed failure memory.
- b8ec078: seven additional Python application repairs.
- 10122be: measured lab-profile gate and recent-change evidence.

Main and production were not modified. No paid service, external model/SMTP/B2 call, real-site repair, customer transaction or intelligent AutoFix self-repair was performed. Oracle installation remains unchanged. Cost-generating services were not enabled.

## Additional saved stages

- e7e3d13: opt-in local evaluation with held-out checks and approved disposable repair.
- 2de24aa: all eight Node scenarios and bounded async sandbox.
- 44a28d5: actual WordPress plugin fatal/REST authorization repairs and independent preflight.
- 0668989: real synthetic file-permission repair, conflict-preserving rollback and detached local-evaluation inputs.

The concrete proposed real-AI experiment is in `LOCAL_AI_ZERO_BUDGET_VALIDATION.md`. It uses a standard public-repository CI runner and local CPU inference, with no external model API. Official runtime/model retrieval needs a narrowly scoped owner decision under the existing no-unapproved-external-calls restriction. That was the historical pre-experiment proposal; the later real acquisition/inference completed with the negative result recorded above. New acquisition/inference remains suspended.

## Latest saved work

- a42fe55: approved fresh-instance local model experiment and independent mutation checks.
- 3f01171 / 9226bf5 / 5097e34 / d66d3f4: installation diagnostics, required runtime environment and verified authoritative model-manifest compatibility. Setup failures preceded inference; verified acquisition eventually succeeded.
- d8bc1cb: two actual SQLite query repair cases and controlled worker configuration recovery.

The completed AI experiment's model and runtime were deleted from its ephemeral CI machine. No automatic acquisition/inference is enabled for later code commits. All remaining catalogue scenarios and the unfinished live-host/cron/complete-cloning parts of the ten consolidations remain open.

## Resumed approved work — owner documents at 7a983f9

Read COMPANY_MISSION.md, AI_MODEL_EVALUATION.md and ARCHITECTURE_PRINCIPLES.md in full. Commit 4669631 stops repeated identical probe results before further inference and consumes/disables the old acquisition authorization. Targeted 26 unit tests passed, with no inference.

PYAPP-001 now has actual namespace-isolated Python/SQLite repair evidence: a request-owned read transaction left open after an exception is closed by rollback. Public reproduction failed before repair; four independent checks and follow-up passed, including preserved reservation rows, successful and failed requests, and an empty database. Encrypted backup readback and forced source rollback passed. The candidate was authored and reviewed by the maintainer, not generated by a new model. Detailed local proof: reports/transaction_request_repair_2026_11_29.json. This does not demonstrate recovery of arbitrary write transactions or live application connection pools.

## Additional confirmed WordPress coverage

CI 46264034919 at dc6c002 passed all seven jobs. Its 33 actual WordPress tests validate WP-012 (incorrect blanket REST rule repaired while private route remains denied to anonymous clients) and WP-016 (repeated MySQL count reads reduced to one per request while preserving responses). Both use separate actual WordPress preflight, explicit disposable approval, encrypted backup readback, conditional application, post-checks, forced source rollback and no replay. A misleading candidate that only claims fewer queries is rejected by caller-owned query instrumentation before a plan exists. These are maintainer-reviewed code candidates, not fresh model repairs. Total distinct catalogue coverage: 50/100; 50 remain unexecuted.

The approved comparison now has an offline scorer and 17 unit tests, not a completed 30-case model competition. See tests/ai_model_evaluation/README.md. Model/account admission, full corpus and actual authorized inference remain open; no winner or production capacity is claimed.

Final source confirmation: code head 1c129b9 / CI 46264175975 passed every job, including the independent transaction oracle, query observer and spoof rejection. 1133 general tests, 32 isolated execution tests and 33 actual WordPress tests. Catalogue coverage remains 50/100; no autonomous model repair added. The mission remains unfinished; remaining work and exact inference authorization gates are recorded in RESUMPTION_CHECKPOINT_2026_11_29.md.

## Frozen comparison corpus and continued execution — 2026-11-29

Read the complete current owner mission, comparison protocol and architecture principles. Corpus v2 is frozen with six cases in each category, no reference patches in investigator context and a separate evaluator/diagnostic split. CI 46275171813 at 8316a6f confirms all 30 public and all 30 independent baseline failures, zero model calls. This is readiness evidence, not 30 new repairs or autonomous AI success. Existing defect lineages and function-level (not full WordPress/WooCommerce) scope are disclosed in AI_EVALUATION_RUN_PLAN.md.

Additional verified repairs: WP-002 optional retired helper in an actual child theme, WP-013 unsupported image metadata preserving a valid image, OPS-001 actual loopback Python reverse-proxy configuration. Explicit disposable approval, encrypted backup readback, independent preflight/postchecks and forced rollback passed. The proxy case preserves newer transactions arriving after config backup/write; this is resource-granular config recovery, not full database restoration. Total distinct catalogue repairs 53; 47 remain unexecuted. All candidates were maintainer-authored/reviewed, not generated by a newly run model.

Final CI 46275171813: every one of seven jobs succeeded; 1142 general tests, 32 isolated execution tests, 37 actual WordPress tests, plus all 30 comparison baseline cases. Existing unrelated fixture runs occur through the established CI regression workflow; no second documentation-only run is required.

The exact proposed call ceilings are 182 initially and 212 only if optional stability is separately authorized. No real AI calls approved or performed. Public Groq model support and reference quotas were verified, but actual account quotas/tier/privacy remain blocked by sign-in. Deterministic token accounting and hosted transport/admission integration remain gates before execution. No production readiness, model winner or completed ten-consolidation claim. See COMPARISON_PREPARATION_CHECKPOINT.md and AI_EVALUATION_RUN_PLAN.md.

## Conditional approval and monitoring scarcity handling

The owner approved at most 182 real GPT-OSS 120B/20B calls conditional on Free plan, model permissions and available quotas. The optional 30 calls remain unapproved. The provided screenshot confirms configured organization ceilings, not Free billing, effective project overrides or remaining allowance. No calls from this authority have been made; the account and technical admission gates remain closed.

Reused MonitoringService.claim to add shared atomic active-lease admission, prioritization of due error/incomplete checks and unresolved High findings, and one-hour aging to avoid indefinite deferral. Tenant binding, due times, lease fencing, request/recovery budgets and the read-only boundary are retained. Tests cover eight competing workers, separate sites, restart, a High candidate outside the first 100 ordinary rows, cancellation/progress, tenant scope, resolved findings, corrupt priority JSON and observation-derived priority without AI/repair calls. This is monitoring scheduling, not a completed AI/business-impact repair dispatcher or OS resource cap. No new product module.

Code fa0b851 / CI 46278549913: all seven jobs green, 1155 general tests. Local targeted monitoring/UI/guard integration: 44 tests; corpus/scoring/budget contracts: 25 tests. Corpus already finalized; catalogue stays 53 verified repairs and 47 unexecuted, with no autonomous repair claim added. Main, production, Oracle and existing inference reservations remain untouched. Detailed limits and pending evidence: INCIDENT_PRIORITIZATION_REVIEW.md.

## Resumed work — 2026-12-02

Current code `674cf7bcd3babfd7708b6378571003fe93cc560a`, [CI 46829681793](https://github.com/Ciobanu87/filip-guard/actions/runs/46829681793): all seven jobs success; 1420 general tests, 47 actual WordPress/MySQL tests. Three additional distinct repairs: WP-003 (plugin rewrite filter), WP-007 (cached contact-form nonce, including rejection of a validation-bypass candidate), WP-015 (SMTP port with a local synthetic protocol receiver). Each uses a separate same-version WordPress preflight, explicit disposable approval, verified encrypted source backup, conditional application, forced source rollback and replay protection. These are maintainer-authored source repairs, not new autonomous AI repairs or admission of these plugins to production.

The companion now fingerprints bounded raw target-post metadata before and after the content write/core hooks. Mutation or failed post-read leaves outcome_unknown and the existing durable resource hold; it never certifies content-only recovery of metadata effects. Real WordPress tests cover an unapproved metadata change, three bounded recursive hook invocations and a second workspace; the existing admin failure event is asserted. Read failure, oversized metadata and row overflow block before content SQL in the PHP harness. Other objects, terms and external side effects remain outside this check's scope.

The two current technical studies were consulted. Targeted local contract checks and nine selected real WordPress/MariaDB cases passed. Earlier CI failures are retained in the report; fresh PHP workers now load candidate source for preflight and independent post-write/rollback checks. Historical qualifications, Oracle installation and model decisions were not repeated or changed.

The project is unfinished: 44 catalogue scenarios, the full-application 100-customer capacity proof, isolated backup watchdog integration, private model-alert delivery and the fresh unknown-defect autonomous examination remain open. No new AI calls are authorized by this checkpoint. Exact IDs, evidence and limits: `reports/autofix-resumption-20261202.json` and `deployment/AUTOFIX_RESUMPTION_20261202.md`. No main/production/Oracle change, external SMTP/B2/AI call, paid service or self-repair of AutoFix.


## Native application capacity, isolated backup watchdog and further repairs — 2026-12-02

Saved technical commits: `53a13ca` (configured S3 process watchdog), `eca70bf` (fixed SQLite indexes), `4f3cbb3` (shared repair admission/session timestamp race), `a24b485` (four SQL source cases and canonical WordPress loop), `2e29a05` (fork fencing/native watchdog harness), `e6c7d6e` (WordPress autoload/cron/table lifecycle), `cee9e7e` (private proxy backup route).

The configured S3 path now admits UI threads through a fresh isolated child, private bounded byte protocol, OS alarm/parent watchdog, process-group kill/reap and parent-death signal. One worker per process; no SDK retry after uncertainty, no verified receipt without encrypted readback. MinIO TLS integration and independent recovery passed in CI 46832187770. Twelve real child-process tests also passed on the actual Oracle ARM machine. No B2 upload was made.

CI 46839671019 / job 143316897239 proved the frozen `2e29a05` source on the existing Always Free ARM host without starting application services. It created 100 real synthetic accounts/sessions/sites, executed 185 approved repair/reviewed-restore pairs, denied 185 cross-tenant reviews, verified 370 encrypted archives and ran 100 monitoring jobs with urgent-first scheduling. Application repair admission peaks at one across threads/processes sharing the local registry, and fork inheritance does not bypass it. The application profile took 131.1606 s, with 71968 KiB peak RSS and 11046912 bytes state. Oracle shape/free allocation and inactive guard units were checked; the private no-network temporary child ran as nobody and was removed. Evidence: `reports/oracle-application-capacity-20261202.json`.

This is the actual application controller with synthetic local WordPress/storage APIs, not real remote WordPress/Groq/B2, 100 simultaneous repairs, 100 Streamlit browser sessions, a multi-host lease, or a production SLA. Existing historical observer proof is not substituted for this new application proof. Real capacity/latency/retention limits remain explicit.

Actual WordPress/MySQL CI 46841568394 passed 55 tests, and main passed 1460 tests before subsequent configuration/proxy additions. New autoload/cron/table cases preserve newer option contents, an already published post and populated plugin tables through source-only rollback; no transaction history or legitimate publication is undone. Fresh PHP workers are started before original-source baseline and after each source replacement, preventing stale OPcache from making a candidate look successful. Source candidates are authored/reviewed fixtures, not a new autonomous model exam.

The actual native encrypted credential mount failed before Python with systemd exit 243 (credential setup). Its precise underlying OS cause was not inferred. The replacement uses the existing root monitor, host-encrypted bytes on disk and a bounded `systemd-creds decrypt` stdin/stdout pipe; no persistent plaintext, new service, weakened unit restriction or public listener. Native proof CI 46875461553 passed under the existing memory/network/systemd protection profile. The persistent private configuration and service unit remain unchanged until approved inputs are present. Both new AI Healthchecks URLs are absent in the existing action secrets and saved server configuration/draft (install attempt 46875799683 and private resume 46876151463). No synthetic AI-model pings or new e-mails are claimed. Existing host/incidents monitoring and earlier owner-confirmed DOWN/UP delivery are preserved.

One pinned, offline-validated Cloud Shell/SSH command for hidden encrypted entry is retained in `deployment/ENTER_AI_ALERT_CHECKS_CLOUD_SHELL.sh`. It uses the approved SSH host pin/key, immutable public source byte hashes, hidden server-side prompts and the existing native-proof receipt; no new qualification or plaintext source-config copy. No secret is placed in GitHub or public output. This is a genuine missing-input gate, not a request to recreate the monitoring configuration.

The final unknown-defect exam protocol is prepared in `deployment/FILIP_GUARD_FINAL_EXAM_PLAN.json`: independent defect creation after source freeze, at least three new defect lineages, no reference patches/hidden assertions given to the investigator, fresh request/response receipts, per-plan explicit disposable approval, encrypted backup, independent acceptance, preserved commerce data, crash/rollback evidence and no replay after uncertainty. It remains unexecuted because fresh AI calls are not authorized. GPT-OSS 120B remains primary and 20B reserve-only; the old contest is not reopened. No inference, SMTP/B2 call, production activation or main change occurred.


Service-worker evidence: `ddc95f0`, CI 46876941245 / browser job 143445487287. All ten browser cases and the new WEB-010 forced rollback passed in the unchanged network-disabled/nonroot/read-only/capability-free container. The fixed trusted worker alone uses an allowed-worker context; the existing document verifier still blocks workers. The old bundle is genuinely cached before repair, updated through the actual browser worker lifecycle, checked in an independent context, and conditionally restored after forced failure while preserving localStorage cart, IndexedDB order/newer reservation and an unrelated receipt cache. Waiting for completed activation before a second update is necessary; the preceding rollback-unverified attempt remains a failed historical proof, not an accepted repair.

The 32 remaining case IDs and exact missing capability/access gates are saved in `reports/remaining-catalogue-gates-20261202.json`. This includes three excluded WordPress profiles, fourteen WooCommerce cases, five host/security/provider cases and ten closed/other-platform cases. Current scope forbids adding live modules/adapters or weakening admission. Provider outages and plan restrictions cannot be turned into repairs by a merchant-side code edit. Completing them requires a separate scope/access decision or independent provider recovery evidence; no code-generated success is substituted.

Final source confirmation: `ddc95f0336e348888919a916340eb184bc444fd4`, CI 46876941245, **7/7 jobs success**. General suite: **1465 tests**, actual WordPress/MySQL: **55 tests**, isolated execution: **34 tests**, **40 function repairs**, **10 browser repairs** with actual WEB-010 forced rollback. Documentation/coverage manifests are saved after these results without rerunning the validated native profile or inference.


## Individual analysis of the original 32 — 2026-12-02

All original 32 IDs are retained and individually analysed in `reports/individual-32-analysis-20261202.json`. The original 100-case catalogue file is byte-identical to checkpoint b1edbf6. Fifteen additional representative lab repairs are now demonstrated; 17 still lack a demonstrated repair, with a specific cause/access/authority gate per row. The former blanket assumption that WooCommerce could not be exercised without new live infrastructure was too broad: its official pinned package runs on the existing isolated WordPress/MySQL runtime, without adding a product module or extending live admission.

Technical stages: `58eb6b1` demonstrates OPS-002 staged self-signed loopback TLS renewal-name repair and OPS-003 bounded derived-cache configuration with source-only rollback preserving newer transactions. `27d1f52` adds the pinned official WooCommerce 11.3.1 fixture and twelve source/integration repairs, each with a separate actual WordPress preflight, explicit disposable approval, encrypted source backup/readback, CAS and forced source rollback. Actual pending WooCommerce orders/new pending orders and totals are preserved. Real gateways, paid orders, full import/checkout workflows and arbitrary commercial migration are not certified. WooCommerce live-profile admission remains held by a negative integration test.

CI 46887566094 at `27d1f52`: all seven jobs success; 1472 general tests, 55 actual WordPress/MySQL tests and 27 actual WooCommerce tests (24 repair/rollback tests, two diagnostic-only tests, one unchanged-live-profile guard). Detailed proof: `reports/woocommerce-actual-repairs-20261202.json`. WOO-005 core stock reduction already avoids a duplicate reduction; this is not external fulfillment idempotency. WOO-008 core expired holds no longer count against stock; no fake cleanup repair is claimed. The missing actual provider/abandonment handler remains required for those two case lineages.

Supplemental `78064b5` adds WP-009: actual core block parser/serializer/renderer preserve quoted/backslash/Unicode metadata after replacing a stripping serializer. The two new tests passed locally on separate actual WordPress installations, including encrypted source backup/readback and forced source rollback; existing post content is unchanged. The core legitimately adds wp-block-paragraph on render, and the oracle checks that exact output rather than treating the class as corruption. This supplements the 55-case CI run, not falsely part of it; no editor-JavaScript or live Gutenberg content-write claim. The earlier full qualification was not repeated for these two new local tests. Evidence: `reports/wp009-core-serialization-local-20261202.json`.

Operator entry now stores each accepted Ping URL immediately in a host-encrypted bound pending record. A disconnected phone resumes with only the missing slot. Concurrent/private configuration drift, duplicates and mismatched native proof are held; no unsafe echo fallback is permitted. Twenty operator-entry tests and an offline execution of the pinned launcher/prompt wrapper passed. The root monitor source/native proof remain unchanged, and no new URL or alert delivery is invented. The one-command procedure is in `deployment/HEALTHCHECKS_AI_MINIMAL_SECURE_SETUP.md`; the two private URLs and later email delivery confirmation remain the indispensable inputs.

Budget zero, no new real AI/Groq/SMTP/B2 calls, no production activation, no main modifications, no model contest. The unknown-defect final exam is still prepared and unexecuted under the separate real-inference gate.


## Evidence reconciliation — 2026-12-02

Supersedes earlier 83/17 totals only: **85/100 representative lab repairs; 15 without verified repair**. Saved four-test proof at `5a4e688` matches the runner SHA-256 and records zero errors/failures. No historical repair suite was rerun. WP-010 uses a MySQL-backed persistent fixture namespace, not Redis/Memcached. WOO-008 uses a reviewed synthetic abandonment handler for already-decremented stock, not an external reservation/payment provider. Both have application and source rollback tests; neither expands live admission. See `reports/catalogue-reconciliation-20261202.json` and the manifest for exact limits.

The misleading `fresh_autonomous_inference_verified` flag is false. Historical local inference remains recorded separately, with zero verified autonomous repairs; the unknown-defect final exam remains unexecuted. Latest full CI remains 46887566094 at 27d1f52 (7/7); supplemental local results are not part of that CI. Private AI-alert inputs/delivery and all external/provider gates remain open. No new model calls, main/production changes or paid operations.
