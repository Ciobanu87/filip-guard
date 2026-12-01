# Consecutive execution, intent 8 and controlled recovery

## Observed evidence

GitHub run46596449627 completed with failure at2026-12-01T07:14:13Z.
20B's web-code-1 repair and receipt were independently persisted and acknowledged.
The controller held seven confirmed calls and an eighth local intent.
The pinned read-only Oracle inspection in run46597021631 began at07:16:39Z,
146seconds after completion, beyond the100second dispatch transport bound. It
confirmed seven authority calls and no reservation/receipt/diagnostic for
120B,web-code-1,turn1. No inference was made by the inspection. Existing provider
content, headers and account quota values were not exported.

The append-only resolution is retained in the public checkpoint and separate
JSON evidence file. It preserves the original upper bound8 and both saved repairs
(120B v1 first case,20B v2 web-code-1), with seven confirmed authority calls. No
Oracle call row was deleted, rewritten, refunded or reset. The original intent
hash had not been independently recorded; its reconstructed hash comes from the
saved peer's single-turn reviewed request and the unchanged frozen body builder.
This provenance limitation is explicit. The resolution is not an automatic retry.

## Reproduced defect and limits of historical attribution

The controller previously paced from its own reservation timestamp. Oracle made
its reservation later, after SSH delivery. With first-delivery latency4seconds
and the next1second, a locally valid61second gap becomes58seconds at Oracle.
A full real-dispatch-contract mock reproduction failed on the second model with
"Global pacing or clock regression hold", leaving eight local intents and seven
Oracle reservations. No second provider callback was reached.

The historical exception itself was irreversibly hidden by two layers: the root
launcher emitted only comparison-held, and the SSH wrapper discarded the bounded
remote failure in favour of a generic ConnectionError. Thus the proven pacing
bug reproduces the observed state exactly, but the erased historical exception
cannot honestly be asserted as independently recovered. A separate transient SSH
failure cannot be retrospectively ruled out from the retained evidence alone.
Neither observation implicates the JSON schema; it remains byte-for-byte unchanged.

## Applied correction

The next send is guarded until61seconds AFTER receipt of a verified authority ACK,
which necessarily follows authority reservation/send. Live execution uses a
monotonic clock and an initial monotonic wait on a new runner. Existing authority
pacing, deadline, quota and history checks stay intact. Variable delivery latency
or wall-clock jumps cannot shorten this guard. Revocation is rechecked while waiting.

Each new intent's packet/request hash,model,case,turn,authority count anchor and
local ordinal are independently committed BEFORE dispatch. Failure to persist
holds execution before any provider send. The record distinguishes confirmed
calls from the local upper bound. Receipt commitments still precede ACK.

Fixed pre-reservation root error enums now cross the SSH boundary; raw errors,
headers, provider text and quota values do not. Unknown/time-out SSH delivery
remains uncertain and never authorizes inference retry.

## Narrow recovery of the existing pair

Recovery requires the owner-approved resolution hash, checkpoint7/upper8/sequence1,
and a fresh authoritative snapshot with EXACTLY seven calls and the target slot
absent. It can adopt only the unchanged running web-code-1 lease whose completed
20B evidence matches the independent checkpoint. It appends a journal audit;
it never clears a lease/incident or changes any original call. A new disposable
mirror comes from that verified snapshot; it does not replace a retained ledger.
The next packet is bound to the reconstructed commitment. Only120B is pending;
20B is not called again. If a late sender wins the unique model/case/turn reservation,
the other sender is held BEFORE key-content read/inference. Any existing eighth
reservation requires recovery of its existing response instead of another send.
After this slot exists, the narrow seven-call recovery cannot be used again.

## Offline validation

Ten new regression tests passed: six consecutive evaluations/three pairs with
variable latency; lost response and lost ACK recovery without duplicate provider
callbacks; pre-delivery loss with unchanged held intent; controlled recovery of
only the absent second-model slot through a separate verified mirror; monotonic
wait despite a forward wall-clock jump; revocation before intent; safe transport
error enums; fail-closed reconciliation evidence; intent-commit outage before
provider dispatch; independent intent upper-bound accounting. Additional affected
unit tests passed. All providers/credentials in these tests are synthetic.
No qualification, live inference, schema change, production or main change is
part of offline validation. Existing182 maximum,free-only operation and incident
stop protections remain. The old first case stays separate from29 v2 pairs.

## Controlled live verification after CI

All seven CI jobs passed for fix1dc20722905e2c4cb78897fab2f552d768ae0f7f.
Run46602683476 confirmed the reconciliation without repeating an earlier call.
Oracle accepted call8 (120B web-code-1), which independently repaired the case;
together with the saved20B repair this completed the first matched v2 pair.
Call9 (120B database-1) also repaired its case. Call10 retained a20B response for
that case. The next20B turn,call11, was rejected by Groq with HTTP400,
json_validate_failed/invalid_request_error. This is a new provider-generation
incident, not an eight-local/seven-authority synchronization discrepancy.

The independent checkpoint now confirms11 calls and upper bound11, three v2
model-case evaluations, the unchanged historical first-case120B result, and one
complete v2 pair (both repaired). All four new intent commitments are retained.
Continuation remains stopped; no provider retry or further schema change is made.
Current provider-failure metadata is retained through the existing safe diagnostic
read. Complementary coverage cannot be inferred beyond the one completed pair.

A final offline regression preserves the typed, fixed-enum transport error through
the InvestigationLoop boundary instead of losing it when the loop returns a held
report. Eleven focused regression tests passed, including this boundary. This
follow-up does not activate inference and changes no schema or scoring criterion.
