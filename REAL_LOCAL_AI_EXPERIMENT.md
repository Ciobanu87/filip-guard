# Owner-approved one-shot real local AI experiment

Approval: owner message of 2026-11-29 permits one official Ollama/Qwen3:0.6b acquisition exclusively in free CI, synthetic-only inference and no main/production/Oracle changes.

## Cost verified before execution

The repository is public (GitHub API verified). Official GitHub documentation confirms standard public-repository runner compute is free. The reviewed workflow uses only ubuntu-24.04, never a larger runner. No weights/container/model artifact upload or cache is configured. All large files remain ephemeral and are deleted. No subscription, API key, paid inference or external inference endpoint is used.

Sources checked 2026-11-29:
- https://docs.github.com/en/billing/concepts/product-billing/github-actions
- https://ollama.com/library/qwen3:0.6b
- https://api.github.com/repos/ollama/ollama/releases/tags/v0.40.19
- https://docs.ollama.com/faq

## Scope and controls

The new workflow is triggered only by the approved request file on development, requires a public repository and first run attempt, and is not scheduled or dispatched again automatically. Other later code commits do not trigger another model acquisition.

Before downloading it tests a private loopback-only network namespace, candidate namespace sandbox and 8 GB RAM / 4 CPU scope. The official runtime archive is pinned to v0.40.19 with the SHA-256 published in its release asset metadata. Only CPU runtime files are extracted. Model manifest identity is checked against the official library digest prefix; every complete local blob digest/size is verified and the full manifest digest reported.

Only acquisition has Internet access. Runtime/evaluator then share a loopback-only namespace, cloud disabled, one model/request at a time, no inherited provider credentials, 12-minute experiment deadline and at most eight retained local inference reservations. Existing candidate isolation and resource limits remain in force. The shared ledger is a new synthetic fixture created once, retained across attempts and a new-process duplicate check, then destroyed; production history is neither copied nor reset.

## Fresh cases, not prepared repairs

After acquisition, a fresh random seed creates three previously unused source instances and independent checks: credited totals, half-open interval boundaries and preserving falsey dictionary values. No candidate/replacement/repair recipe is present in the generator. The model receives source, a behavior contract and public reproduction only. Independent oracles remain in the trusted parent.

These are new synthetic instances of recognizable fault classes, not a claim that the abstract bugs never existed or were absent from model training. Each actual model response must pass the unchanged validation contract, isolated tests, explicit disposable repair approval, encrypted backup/readback, conditional application and independent follow-up. One case deliberately forces post-write failure to test recovery of the model-generated candidate. If the model fails, results remain failed/held; valid JSON alone is not a repair.

Only response identifiers are constrained in the decoding schema; replacement code is unconstrained model output and independently checked. Python argument mutation is now independently rejected by the parent verifier. Local focused tests, three actual sandbox/application integration checks, two actual fresh-case/mutation checks and syntax/workflow structure checks passed. Model responses in local integration tests are explicitly mocked and are not inference evidence.

Status at preparation: actual CI acquisition/inference pending. No inference result or repair quality is claimed before observed CI output. Results will include all failed/held cases and distinguish normal repairs, injected recovery and retained duplicate holds. The existing 44/100 catalogue count is not automatically increased by these separate AI experiment cases.

Installation event: initial run 46246111124 passed namespace/resource preflight but failed during acquisition before any inference. No valid model-ready result was recorded. The same approved acquisition is continued with phase/type/status-only diagnostics; this does not authorize a different model/provider or repeat any uncertain inference.

Root cause confirmed against official v0.40.19 cmd/cmd.go: RunServer calls initializeKeypair, which requires os.UserHomeDir. The restricted daemon environment omitted HOME. The fix preserves the existing HOME unchanged while still excluding credential variables. Both acquisition attempts verified the same pinned official archive; neither reached model pull or inference. A negative environment test now prevents recurrence.

Model verification compatibility: v0.40.19 supports manifest lists (official manifest/manifest.go and server/images.go). The verifier now accepts either the reviewed plain manifest or a unique variant whose digest matches that same reviewed identity; it verifies the full child digest and every config/weight blob. Wrong variants, nested lists, missing/duplicate matches and tampered layers remain blocked. Unit tests exercise plain/list success and integrity rejection. No inference was started in the rejected installation run.

The remaining identity mismatch was traced to the official v0.40 storage layout: manifests-v2/ollama.com contains the authoritative content-addressed manifest, while the legacy manifests path may be a reserialized downgrade anchor. The verifier now prefers the authoritative v2 path, restricts symlink resolution to the blob store and verifies the referenced full digest. A unit test proves precedence over a differently serialized legacy anchor and rejects reference escape. An official-registry metadata identity check now precedes all large downloads.
