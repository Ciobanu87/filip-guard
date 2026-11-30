# Comparison broker preparation — offline implementation, not activation

Owner scope: finish the approved GPT-OSS 120B/20B preparation and existing AutoFix work, strict zero spend, maximum 182 real inference attempts, synthetic data only, development branch only. No new Oracle access, inference, model/tokenizer acquisition, main modification or production activation occurred in this stage. The previously approved catalogue GET was not repeated.

## Implemented and checked

- Reused advisor_groq's fixed public-IP-pinned HTTPS parser/transport with a separately bounded 60-second laboratory entry. The existing Qwen entry still permits at most twenty seconds and its factory still rejects both GPT-OSS IDs. Official organization/project permission-block codes are safely allowlisted without raw error text.
- Added ComparisonBroker to the existing laboratory budget.py. It checks a manifest-bound frozen source/evidence context, exact high-reasoning/strict-schema packet, whole-input token count, fresh model-specific account/quota evidence and a distinct owner/Oracle approval scope before reserving. Key retrieval happens after the committed reservation and another authorization check; authorization is checked again after the provider returns. Caller packet containers are detached before use.
- The private SQLite journal is still the authority: 182 total maximum, one calibration and up to three turns for each of thirty cases per model, 61-second shared pacing, full 7096-token reservations and a conservative 160000-token rolling allowance. New cases require room for all three possible turns; this is headroom, not charging unused calls. Later turns cannot pass the 240-second case request deadline, and remaining request time bounds the transport. A full-case controller must also account for its probe/verification time; this source stage does not claim a fully wired hosted InvestigationLoop controller.
- Added synthetic non-corpus calibration packets. Both models' known calibration receipts must be acknowledged before any corpus request can be sent. Calibration mismatch stops before corpus exposure. Live calibration remains unapproved and unexecuted.
- Known valid-usage but malformed/truncated model replies become sanitized scored failures, never candidates or successful repairs. They can be acknowledged so later cases remain testable. Unknown sends, invalid usage, counter drift, policy denial or revoked authorization keep a charged global hold; no automatic replay/refund/reset. Responses remain unacknowledged until the client confirms their exact digest, including across an actual separate-process reopen. Repeating the same valid ACK is idempotent and never repeats inference.
- Captures bounded input/output/total/reasoning usage and allowlisted numeric quota metadata from a completed model response. No daily-token remainder is fabricated. Provider prompt usage must match the admitted full-input count; drift holds rather than silently accepting a heuristic.
- InputTokenCounter counts actual token IDs from an explicitly verified encoder/complete provider renderer. An exact-packet count receipt can be carried from trusted CI through pinned SSH; AttestedInputTokenCounter verifies body/provenance binding on the authority host. This is an attested CI count, not an independent Oracle recount. The model cannot issue these receipts or select the trusted channel. This avoids installing a tokenizer on Oracle.
- Added a no-download loader for an already approved local OpenAI o200k_harmony rank table and an already installed tiktoken 0.14.0. It verifies the official table hash, refuses symlinks/corruption and never invokes get_encoding(), pip, HTTP or a cache download. Actual GPT-OSS tokenization is NOT positively validated because neither the package nor table is available under the current acquisition approvals. Fake encoder tests prove boundaries only. The complete Groq input renderer, including schema/roles/control tokens, is also unverified; a text encoder alone does not solve this.
- Prepared a digest-bound nine-module runtime source bundle that loads in a dedicated process without installing files/packages, calling a network or reading a key. Expected bundle commitment must come from the reviewed source/owner profile, never the model. No SSH inference dispatcher, workflow activation or Oracle journal provisioning is enabled. The protected key loader and privilege-drop pattern from the approved metadata operation may be reused only after separate Oracle approval.
- Joined broker-validated external requests to the existing maintenance_benchmark/common engine without changing default callers. The reviewed request must match the exact fixture target and original sources. Two real namespace tests exercise a maintainer-authored mock transport proposal: no write without explicit disposable approval; independent acceptance, encrypted backup readback, actual apply/follow-up and forced rollback restore the original. A foreign fixture request is refused before execution. This is not a new autonomous model repair or a new catalogue scenario.

## Verification and limits

Local targeted broker/transport/ledger/source-bundle/tokenizer-guard/benchmark tests: 77 passed. New real namespace/common-engine bridge tests: 2 passed; the existing CI supplies full source regression and namespace validation. Tests use dummy credentials and mocked transport/token encoders. No mock usage number is provider-consumption evidence. See the final CI checkpoint for exact totals rather than equating test count with repaired incidents.

Catalogue remains 53 previously verified maintainer-reviewed repairs and 47 unexecuted. New fresh real-model repairs: zero. Initial contest inference consumption: 0/182; the optional thirty stability calls remain unapproved. No side-by-side winner or production capacity is claimed.

## Account and acquisition blockers

The official account Console was opened read-only and still displays a sign-in screen. No login email, secret request, permission change, Save or API probe was silently performed. A signed-in account session is needed to inspect nonbilling/Free state, saved organization AND key-project permissions, current limits and usage/reset evidence. The previous catalogue HTTP 200 proves neither these permissions nor remaining quotas. The existing owner Cost screenshot says projected charges are not billed until upgrade; it is retained as evidence for its capture time, not converted into a live account attestation.

Official docs describe permission restrictions through Console controls and model-specific 403 errors. No documented public read-billing/read-effective-permissions endpoint was established; no undocumented Console endpoint/session extraction is used. No inference permission probe is allowed by this stage. The previous GET /models returned no quota headers and must not be repeated under its consumed approval.

A narrow new acquisition approval is needed for the tokenizer runtime/dependencies from official PyPI and the official OpenAI rank table, exclusively in disposable free CI, never Oracle and never model weights. Proposed release: tiktoken 0.14.0; exact platform wheel/dependency hashes must be pinned from official package metadata before installation. Rank table:
https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken
SHA256 446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d
The no-unapproved-download rule remains in force; nothing was downloaded or installed here. The package/table alone still do not establish Groq's exact prompt rendering; use an official provider contract or explicitly approved later calibration to verify it, and hold on mismatch. Do not invent an exact token count from UTF-8 bytes divided by four.

Remaining end-to-end work after these prerequisites: verified real tokenizer/full provider formatter, authenticated account evidence/admission refresh, the existing investigator's hosted loop/SSH dispatch wiring, and separately approved private Oracle journal/process setup and live two-call calibration. The low-level broker, bundle and common-engine bridge are implemented; the full real contest is NOT ready or authorized yet. Do not request a broad production/inference approval as if these prerequisites were complete.

## Primary sources inspected

- https://console.groq.com/docs/model-permissions — organization/project cascade and safe error codes.
- https://console.groq.com/docs/projects — project-specific keys/limits below organization ceilings.
- https://console.groq.com/docs/api-reference — GPT-OSS high reasoning and completion bounds.
- https://console.groq.com/docs/billing-faqs — paid upgrade behavior; never activate billing.
- https://github.com/openai/tiktoken/releases/tag/0.14.0 — inspected official release, not installed.
- https://github.com/openai/tiktoken/blob/0.14.0/tiktoken_ext/openai_public.py — official o200k configuration/table commitment, checked against the reviewed release.

All public reports omit credentials, private account/project identifiers and customer data. All Oracle jobs remain disabled.


## Validated source stage and failure-usage correction

Source 3d3de599a0ab3001cc1f0836ddef49359435f3a6 / CI 46311760439: all seven jobs succeeded. General tests 1204; isolated execution suite 34. Oracle workflow 46311760423 was skipped. No inference or Oracle access occurred. Local new bridge tests exercise the existing fixture once through the new broker path, not another fresh repair.

A subsequent correction retains bounded observed prompt/completion/total usage on held failures, including input-count drift or provider output over the request cap. The record remains failed, never complete, and cannot unlock a retry; diagnostics contain only numeric observations and allowlisted codes. This avoids losing evidence needed to diagnose a protocol/counting failure and avoids requiring a repeated real call just to recover those numbers. New tests verify retained counts and unchanged holds; subsequent source CI remains the authority for that correction.

The exact three-artifact acquisition proposal is deployment/TOKENIZER_PREPARATION_PROPOSAL.json, enabled=false and unapproved. It pins the CPython 3.11 Linux wheels for tiktoken 0.14.0 and regex 2026.11.25 plus the OpenAI rank table to official SHA256 metadata. Reuse existing requests, no upgrades or extra dependency downloads; no binaries/data uploaded to reports. Maximum aggregate artifact bound 16 MiB, not a measured download size. No acquisition workflow is enabled. Actual full-provider rendering remains unverified even after this potential acquisition.

Current reviewed nine-module source-bundle SHA256: d9e344a0c0dd67d9049308f93ad0e1f6a12ead3bf5f2a823664c65de54ad797f (source only; no credentials or evaluator).


## Subsequent owner authorization and execution gates

Owner approved the three pinned tokenization artifacts exclusively in free CI, and conditionally authorized the real comparison plus strictly necessary Oracle/key use only AFTER current Free plan, effective inference permissions, quota availability and all controls are confirmed. This supersedes the earlier separate-approval blocker, not those prerequisite gates. All validations/errors/retries share the same lifetime 182-attempt ceiling; optional thirty remain excluded. No models may be downloaded and no winner deployed.

The dedicated standard-ubuntu tokenizer job confirms public repository eligibility, obtains two pinned official PyPI wheels and the pinned OpenAI table, verifies every SHA-256 before installation, uses --no-deps/--no-index in a disposable target, and positively compares the custom encoder with the official pinned package constructor while denying sockets. Exact complete Groq prompt rendering is a separate unresolved question; an encoder test cannot establish it. The workflow will be disarmed after its result is preserved. No new product module or public deployment is introduced.

Cloud Console remains on an unauthenticated screen. A real current account session is needed to establish the conditional execution requirements. No Oracle connection or inference may be used to bypass those requirements.


## Approved tokenizer proof and iterative exchange integration

Source 36883fa18bd57367e1337435c7be24ca5c4162ce / tokenizer CI 46314710062 / job 141508851386 succeeded. All three artifacts matched their pinned official SHA-256 values before temporary --no-index/--no-deps installation. Total artifact bytes 5,633,274. Six positive compatibility vectors, a fixed known vector and the entire special-token vocabulary matched the official tiktoken 0.14.0 constructor with its rank loader replaced by the verified local table and sockets denied. No model weights, inference, Oracle access or binary artifact upload. Machine-readable proof: reports/tokenizer_validation_2026_11_29.json. The one-shot acquisition job is now explicitly false, and the acquisition proposal disabled; packages/table are not persisted in the repository or copied to Oracle. A later actual contest CI execution will need the same approved hash-pinned runtime material in its disposable job; this proof does not mean the ephemeral runtime remains installed.

The existing InvestigationLoop now accepts a trusted reviewed-response exchange without pretending it is a simulation provider or selecting an external model factory. It revalidates the exact response/request binding and applies the existing three-turn/two-probe/240-second comparison bounds, authorization checks, isolated candidate checks and independent hidden acceptance. It returns the exact reviewed request for later common-engine verification, while never certifying root cause or fresh inference by itself. The legacy simulation/local pathways retain their existing constraints.

ComparisonLoopExchange in the existing budget module builds the same fixed broker profile for each bounded evidence update. It binds one model/case, consumes sequential turns, requires the controller to durably retain a detached full receipt with the exact response commitment BEFORE broker ACK, and never releases an uncertain or unretained receipt. Offline tests exercise probe then candidate across the existing loop and broker with persistent receipts, foreign-case denial and receipt failure stopping further sends. These are mock-model controller contracts, not new repair successes. Persistent CI receipt storage, complete remote dispatch, account evidence refresh and full-provider formatter verification are still prerequisites to live execution; no live factory/workflow is enabled.

Current owner authorization for the contest is conditional, not absent: no additional owner permission is required once its stated prerequisites are actually met. The real current account/session and exact provider formatting remain unresolved. Never substitute a mock true gate, old screenshot or approximate token count. Main/production remain untouched and GPT-OSS contest consumption is 0/182.


## Independent technical continuation — durable authority dispatch

Owner confirmed configured 200000 TPD per model, alongside 30 RPM/1000 RPD/8000 TPM. This resolves the configured daily-limit evidence gap, not remaining allowance. Account checks must not stall independent engineering. No live Oracle/inference operation is enabled by publication.

ComparisonLedger exclusively creates response_store alongside charged attempts; commits sanitized full replies with integrity commitments before SSH return. Recovery/ACK need no key or inference. Wrong ACK, corrupt receipt, missing/older journal schema or changed count anchor hold without reset/migration. No real contest journal exists yet.

process_comparison_request implements five exact actions: initialize, status, execute, recover, ack. External manifest AND original-evidence commitments plus expected reserved-call count bind every operation. No arbitrary paths/shell/model commands or evaluator data. Token receipt is exact-packet bound; broker reserves before key content read, retains the response before stdout, and never replays unknown sends.

prepare_comparison_dispatch compiles a memory-only reviewed-source launcher. Fixed journal /srv/filip-guard/state/ai-comparison-20261129.sqlite uses an existing private owner directory, explicit exclusive initialization. Status/recover/ack never open the key. Admitted execute opens only a validated fixed key descriptor as root; drops groups/GID/UID to filipguard; reads content through the broker only after reservation. Existing pinned public TLS transport runs non-root. No install, service, listener, system configuration or candidate execution on Oracle.

Existing SSH helper gained comparison-lab scope with separate owner/account flags, fixed development repo/ref, bounded stdin, host ED25519 pin, no retry, bounded timeout/output. Other scopes unchanged. No CLI/workflow invokes the dispatcher.

Affected offline suites: 67 passed, using dummy keys and mocked transport. New evidence: real private SQLite receipt recovery/ACK without re-inference, reservation before key read, context/history tampering, missing history, exclusive initialization, descriptor cleanup/privilege drop, gated SSH and response size. No Oracle/Groq connection, original secret read, install/model acquisition. Current source-only runtime SHA-256: a72fee893c70d4b4fd2ea6cb4117fcd7051c60780e99d73df929961fff1bd975. Wire-contract audit/controller persistence and full-provider input formatting still require completion before real readiness.


## Keyless persistent controller and full API wire-contract stage

Reused the existing ComparisonLedger for a separate private CI controller journal, never a SQLite file shared across servers. ComparisonController validates fresh admission/exact packet, commits local intent before SSH, verifies the bound remote response/usage/schema, commits its own sanitized receipt, sends a separate bound remote ACK and commits local ACK last. Lost execute delivery or ACK can only recover/ACK the already-retained response; repeated execute stays held. It never owns a key or direct provider transport. Recovery also handles a crash between local received state and receipt commit. Every stored receipt binds its known usage as well as response hash.

Controller pacing uses optional trusted bounded pauses, checks revocation between one-second waits, enforces shared 61-second starts and preserves the 240-second incident deadline. Counterbalanced execution order covers all thirty cases/categories and both models once, fifteen cases starting with each model. Keep a case's turns together: interleaving every turn between models could push turn three past its deadline. This is a prepared order, not executed inference.

Canonical comparison_body is shared by initial corpus, calibration and iterative requests. It serializes the whole documented Groq high-reasoning/hidden-reasoning/strict-schema/nonstreaming API contract without sending or pretending to count it. The independent format audit inspected sixty initial bodies (thirty cases x two models), matching all inputs except model, all nested required/closed-object constraints, fixed schema/profile and body commitments. It did not rerun baseline repairs or download anything. Safe report: reports/groq_api_format_audit_2026_11_30.json.

New offline tests cross the complete frozen payload through the actual fixed HTTP formatter/parser and broker with mocked TLS/socket responses. A synthetic 403 is sanitized, charged and cannot replay. Controller tests use two actual private SQLite journals and demonstrate loop -> controller -> authority -> mocked provider -> receipt -> independent loop acceptance, lost delivery/ACK recovery, tampered receipt rejection, balanced order and revocation while pacing. Mock proposals/tests do not earn model/repair credit. Affected offline suites: 126 tests passed. Source runtime SHA-256: 89ec3f8a206cd3ab79ef5c1734c0149a08ecea68a593375043ac0c59675586df.

Important unresolved boundary: the actual provider's full input-token serialization is not exposed by the reviewed public Groq API contract. OpenAI Harmony documentation explicitly distinguishes direct inference formatting from provider-managed formatting. Canonical HTTP JSON, a positively validated encoder or an OpenAI reference template alone do not prove Groq's injected roles/system/schema token count. No guessed formatter, byte heuristic or mock proof is promoted to a verified counter. The full-provider count gate remains held. A provider contract or a separately admissible controlled calibration after all approved conditions is still required; live compatibility cannot be certified by offline tests.

No workflow or CLI enables the prepared dispatcher/controller, no Oracle contact/inference/key read or new package/model acquisition occurred. Both account/effective-permission/remaining-quota evidence and full token rendering are still independent real-run gates. Existing common-engine application/approval/backup/independent verification/rollback bridge remains reused and unchanged. No new product module, main/production change or cost.
