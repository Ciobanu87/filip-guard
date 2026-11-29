# Real local AI experiment — negative result retained

The approved CI experiment ran Ollama v0.40.19 and the official Qwen3:0.6b model on a standard public-repository CPU runner. Runtime archive SHA-256, official model identity and five complete model/config layers were verified. Actual inference ran with external networking disabled, cloud features off and only synthetic data.

## Observed result

Run 46247456643 / job 141297712073 generated three fresh source instances after acquisition, without prepared candidate solutions. Five inference reservations were retained. Two cases were held because a response failed the input/response contract; one requested reproduction twice then abstained. Zero candidates reached isolated candidate evaluation. Zero repairs were applied. The injected rollback case therefore did not exercise a model-generated repair. A separate new process could not repeat the exact request or spend another reservation.

The AI job correctly failed its success criterion. It must not be described as an autonomous repair success or added to the known 100-case coverage. Fresh instances do not prove novel fault classes or absence from training data. The sample is small; these results cannot establish a general model success rate or prove whether a different protocol would work.

Exact sanitized output, runtime/model digests, source hashes and integer generation seed are preserved in `reports/local_ai_2026_11_29.json`. Raw rejection categories and candidate response text were not retained in the measured run. The cause of those two protocol failures is therefore unresolved; do not claim they were certainly contradictory dispositions or certainly a model coding failure.

## Follow-up implementation, not revalidated inference

The local response decoder now encodes the existing mutually exclusive dispositions: a proposed patch requires hypotheses/patches with no requested probes; needs_probe has no patches; abstain has neither probes nor patches. Replacement code remains model-generated, without a fix table. The original validator still rejects unsafe, stale, contradictory and no-op output. Unknown outcomes are never retried.

Rejected responses now expose only allowlisted contract error codes. The completion metric now distinguishes an actual completed but rejected model response from no completed inference. No raw model error, source or credential is added to operator diagnostics. Focused local protocol/investigation tests passed; a mocked provider is not evidence of real model improvement.

No further model download or real inference was started after this completed experiment. The approved one-shot CI lab deleted its model/runtime and synthetic state. A new real experiment would require another admitted acquisition or separately approved retained model storage. No production, main or Oracle modification, paid service, external inference API, SMTP or B2 call occurred.

## Other maintenance work saved in parallel

DB-002 and DB-006 passed actual SQLite query/source repair with independent checks. OPS-005 passed a controlled synthetic worker configuration repair, separate process preflight, readiness-before-replacement and data-preserving rollback tests. Required CI run 46246988072 passed all seven jobs. Catalogue coverage is now 47/100, with 53 unexecuted; these are captured-candidate/controlled repairs, not fresh autonomous AI successes.
