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

## Observed second qualification hold and transport correction

Owner terminal output after the pinned fc33827 handoff reports 120B held with
`code=invalid_http`, `stage=connect`, controller_attempts_consumed=2 and zero
automatic retries. 20B was not reached. Preserve both charged attempts. The
separately authorized additional 120B qualification is consumed; this correction
authorizes no third 120B call, journal reconciliation or automatic restart.

An isolated `python -I` reproduction of the exact fc33827 source payload proves
a missing runtime dependency: `wordpress_secure_https.create_verified_connection`
lazily imports `wordpress_https_deadline`, which the memory-only module registry
omitted. It fails before network access in the reproduction. The Groq transport
maps that exception to `invalid_http` at `connect`, matching the observed signal.
The private persisted diagnostic does not retain the original Python exception,
so the reproduction establishes the source defect rather than an independently
recovered server traceback. Do not invent the cause of the first historical call.

The minimal fix includes the existing standalone deadline module in the frozen
source registry and updates its matching keyless loader registry. A new isolated
child-process test executes the actual DNS/deadline/TCP/TLS/HTTP path with mocked
low-level network primitives and a dummy key, from an empty working directory
under `-I`. It checks the default TLS context, pinned public destination, SNI,
handshake and socket close. No repository module may be supplied accidentally
by the test runner's working directory. Existing source-only load tests alone
did not exercise this lazy import and therefore missed the defect.

## Latest explicit approval: one new 120B slot after both charged failures

The owner explicitly approved one further 120B qualification after complete
offline package validation, followed by the unused first 20B qualification.
This supersedes only the statement above that a third 120B call is unapproved.
It does not authorize another retry or removal of either historical attempt.

The new `calibration-final-qualification` slot has its own exact owner scope.
An additive authorization binds both original failed request digests, the exact
retained second diagnostic (`invalid_http` at `connect`), the manifest and the
unchanged equal 89-call policy. Both Oracle failed rows and their unknown usage
remain unchanged. The existing Cloud Shell controller reconciles its earlier
reserved row to the retained authority failure and first appends its complete
old local row/hash to a reconciliation audit. It preserves original local
timestamps and request identity. No controller file may be recreated for this
stage. Any further uncertain/failed attempt still blocks all new sends.

Final allocation: 2 charged historical failures + 1 new 120B qualification +
1 first 20B qualification + 89 + 89 evaluation calls = 182 total. The same
30 scenarios, two-turn final case, order, scoring and token/time caps remain
frozen. There is no spare retry or optional stability authorization.

### Exact-runtime offline gate before execution

The same one-command Cloud Shell handoff first runs `offline-preflight` over
the original-key-pinned SSH connection. On the actual Oracle host it executes
the exact frozen `/usr/bin/python3 -I -B` launcher, drops to the real filipguard
identity and loads all ten source modules from the pinned in-memory bundle.
It does not open the Groq descriptor or the real comparison journal for this
operation. Real socket creation is forbidden; DNS/TCP/TLS primitives use mocks,
while the actual request formatting, public IP check, shared deadline, SNI,
handshake invocation, HTTP framing, strict JSON/schema, usage reconciliation,
ledger and response/ACK code operate on disposable private synthetic SQLite
journals and a dummy credential. Test patches are checked to be restored.
Only after success does real recovery authorization proceed. Each fresh actual
qualification interpreter also repeats this keyless gate before real history
access, reservation and key-content read. This is a new exact-interpreter
dependency check, not repetition of completed billing, monitoring or pilot work.

The result reports actual Python version, architecture and OpenSSL version.
The controller requires Linux/aarch64, zero real sockets/AI/key reads, no real
journal access and restored transport primitives. Offline mocks do not certify
real network reachability, peer certificates, Groq availability or account quota.
Those facts are not invented. A failed gate halts before a real Oracle reservation
or credential-content read. The separate persistent controller remains conservative
on any uncertain SSH dispatch and never automatically releases an intent.

Local validation also executes the unchanged frozen launcher in an empty
`-I -B` child and checks Python 3.9 syntax for every source module. Only local
account lookup/privilege transitions are instrumented in that child; exact
Oracle OS/ARM/user execution remains a required keyless gate in the owner handoff,
not a falsely claimed local reproduction of Oracle hardware.

After both valid qualification receipts, current external quota evidence is
still required before corpus exposure. The owner's conditional contest approval
persists. No new model call, Oracle preflight or successful qualification is
claimed merely from this implementation or CI validation.
